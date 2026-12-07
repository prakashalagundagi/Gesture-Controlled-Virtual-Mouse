import os
import re
import time
import webbrowser
from datetime import datetime
from html import escape
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread
from urllib.parse import urlencode

import pyautogui
import pyttsx3
import speech_recognition as sr

import app
import Gesture_Controller


class Proton:
    def __init__(self):
        self.awake = True
        self.waiting_for_place = False
        self.stop_event = Event()
        self.inbox = Queue()
        self.speaking = Event()
        self.gesture_thread = None
        self.stop_gesture_requested = False

        self.root = Path("C:/")
        self.folder = self.root
        self.entries = None

        try:
            self.engine = pyttsx3.init()
        except Exception as error:
            print(f"Speech output unavailable: {error}")
            self.engine = None

    def reply(self, message):
        print(f"Proton: {message}")
        app.ChatBot.addAppMsg(escape(message))
        if self.engine is None:
            return

        self.speaking.set()
        try:
            self.engine.say(message)
            self.engine.runAndWait()
        except Exception as error:
            print(f"Speech output unavailable: {error}")
            self.engine = None
        finally:
            self.speaking.clear()

    def wish(self):
        hour = datetime.now().hour
        period = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
        self.reply(f"Good {period}! I am Proton. How may I help you?")

    def listen(self):
        recognizer = sr.Recognizer()
        recognizer.pause_threshold = 0.7
        recognizer.operation_timeout = 5
        service_down = False

        try:
            with sr.Microphone() as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.5)

                while not self.stop_event.is_set():
                    if self.speaking.is_set():
                        self.stop_event.wait(0.1)
                        continue

                    try:
                        audio = recognizer.listen(
                            source, timeout=0.7, phrase_time_limit=5
                        )
                        if self.speaking.is_set():
                            continue

                        text = recognizer.recognize_google(audio)
                        service_down = False
                        if text.strip():
                            self.inbox.put(("voice", text))

                    except (sr.WaitTimeoutError, sr.UnknownValueError):
                        continue
                    except sr.RequestError as error:
                        print(f"Voice recognition unavailable: {error}")
                        if not service_down:
                            self.inbox.put((
                                "notice",
                                "Voice recognition is unavailable. You can type a command.",
                            ))
                        service_down = True
                        self.stop_event.wait(2)

        except (OSError, AttributeError, ImportError) as error:
            print(f"Microphone unavailable: {error}")
            self.inbox.put((
                "notice",
                "Microphone unavailable. You can type commands in the chat.",
            ))

    def show_folder(self, folder):
        try:
            entries = sorted(folder.iterdir(), key=lambda item: item.name.casefold())
        except OSError as error:
            print(f"Cannot list {folder}: {error}")
            self.reply("I could not read that folder.")
            return

        # Keep the previous listing usable if opening a folder fails.
        self.folder = folder
        self.entries = entries
        self.reply(f"Showing {folder}")
        listing = "<br>".join(
            f"{number}. {escape(item.name)}"
            for number, item in enumerate(entries, start=1)
        )
        app.ChatBot.addAppMsg(listing or "This folder is empty.")

    def open_entry(self, number):
        if self.entries is None:
            self.reply("Use 'list files' first.")
            return
        if not 1 <= number <= len(self.entries):
            self.reply("Choose a number from the displayed list.")
            return

        item = self.entries[number - 1]
        try:
            if item.is_dir():
                self.show_folder(item)
            elif item.is_file():
                os.startfile(str(item))
                self.reply(f"Opened {item.name}.")
            else:
                self.reply("That item is no longer available.")
        except OSError as error:
            print(f"Cannot open {item}: {error}")
            self.reply("Windows could not open that item.")

    def launch_gestures(self):
        if self.gesture_thread and self.gesture_thread.is_alive():
            self.reply("Gesture recognition is already running.")
            return

        self.stop_gesture_requested = False

        def run():
            try:
                Gesture_Controller.GestureController().start()
            except Exception as error:
                print(f"Gesture controller: {error}")
                self.inbox.put((
                    "notice",
                    "Gesture recognition could not run. Check the camera and terminal.",
                ))

        self.gesture_thread = Thread(target=run, daemon=True)
        self.gesture_thread.start()
        self.reply("Starting gesture recognition.")

    def stop_gestures(self):
        self.stop_gesture_requested = True
        Gesture_Controller.GestureController.gc_mode = 0

    def open_web(self, base, params):
        try:
            opened = webbrowser.open(f"{base}?{urlencode(params)}")
        except (OSError, webbrowser.Error) as error:
            print(f"Browser error: {error}")
            opened = False
        self.reply("Opened in your browser." if opened else "Could not open the browser.")

    def respond(self, raw, source):
        if not isinstance(raw, str) or not raw.strip():
            return

        # Only spoken commands need the wake word. A location follow-up
        # accepts the place name from either the microphone or the chat.
        wake = re.match(r"^\s*(?:hey\s+)?proton\b[\s,:-]*", raw, re.I)
        if source == "voice" and not wake and not self.waiting_for_place:
            return

        text = (raw[wake.end():] if wake else raw).strip()
        command = " ".join(text.casefold().rstrip(".?!").split())
        app.eel.addUserMsg(escape(raw))

        if command in {"exit", "terminate", "quit"}:
            self.stop_event.set()
            self.stop_gestures()
            self.reply("Goodbye!")
            return

        if not self.awake:
            if command == "wake up":
                self.awake = True
                self.wish()
            return

        if command in {"bye", "goodbye", "go to sleep"}:
            self.waiting_for_place = False
            self.awake = False
            self.reply("Going to sleep. Say 'Proton, wake up' to resume.")
        elif self.waiting_for_place:
            self.waiting_for_place = False
            if command == "cancel" or not text:
                self.reply("Location search cancelled.")
            else:
                self.open_web(
                    "https://www.google.com/maps/search/", {"api": 1, "query": text}
                )
        elif command in {"", "hello", "hi", "wake up"}:
            self.wish()
        elif command in {"what is your name", "what's your name", "your name"}:
            self.reply("My name is Proton.")
        elif command in {"date", "today's date", "what is the date", "what is today's date"}:
            self.reply(datetime.now().strftime("%B %d, %Y"))
        elif command in {"time", "what time is it", "what is the time"}:
            self.reply(datetime.now().strftime("%I:%M %p").lstrip("0"))
        elif re.match(r"^search\b", command):
            query = re.sub(r"^search\b(?:\s+for\b)?", "", text, count=1, flags=re.I)
            query = query.strip()
            if query:
                self.open_web("https://www.google.com/search", {"q": query})
            else:
                self.reply("What should I search for? Try 'search for BMSCE'.")
        elif re.match(r"^location\b", command):
            place = re.sub(r"^location\b(?:\s+of\b)?", "", text, count=1, flags=re.I)
            place = place.strip()
            if place:
                self.open_web(
                    "https://www.google.com/maps/search/", {"api": 1, "query": place}
                )
            else:
                self.waiting_for_place = True
                self.reply("Which place are you looking for?")
        elif command in {"launch gesture recognition", "start gesture recognition"}:
            self.launch_gestures()
        elif command in {"stop gesture recognition", "top gesture recognition"}:
            if self.gesture_thread and self.gesture_thread.is_alive():
                self.stop_gestures()
                self.reply("Stopping gesture recognition.")
            else:
                self.reply("Gesture recognition is already stopped.")
        elif command in {"copy", "paste", "pest"}:
            copy = command == "copy"
            pyautogui.hotkey("ctrl", "c" if copy else "v")
            self.reply("Copied." if copy else "Pasted.")
        elif command in {"list", "list files", "list folders"}:
            self.show_folder(self.root)
        elif command == "back":
            if self.entries is None:
                self.reply("Use 'list files' first.")
            elif self.folder == self.root:
                self.reply("You are already at the root directory.")
            else:
                self.show_folder(self.folder.parent)
        elif re.fullmatch(r"open\s+\d+", command):
            self.open_entry(int(command.split()[-1]))
        elif command == "open" or command.startswith("open "):
            self.reply("Use the item number, for example 'open 2'.")
        else:
            self.reply("Try 'time', 'search for BMSCE', 'list files', or 'start gesture recognition'.")

    def run(self):
        ui_thread = Thread(target=app.ChatBot.start, daemon=True)
        ui_thread.start()

        while not app.ChatBot.started:
            if not ui_thread.is_alive():
                print("The chat window could not start. Check the app.py output.")
                return
            time.sleep(0.1)

        try:
            self.wish()
            Thread(target=self.listen, daemon=True).start()

            while not self.stop_event.is_set() and ui_thread.is_alive():
                # The camera worker may still be starting when Stop arrives.
                if self.stop_gesture_requested:
                    Gesture_Controller.GestureController.gc_mode = 0

                if app.ChatBot.isUserInput():
                    self.respond(app.ChatBot.popUserInput(), "typed")
                    continue

                try:
                    source, message = self.inbox.get(timeout=0.1)
                except Empty:
                    continue

                if source == "notice":
                    app.ChatBot.addAppMsg(escape(message))
                else:
                    self.respond(message, source)

        except (KeyboardInterrupt, pyautogui.FailSafeException):
            print("Proton stopped.")
        finally:
            self.stop_event.set()
            self.stop_gestures()
            if self.gesture_thread:
                self.gesture_thread.join(timeout=2)
            if ui_thread.is_alive():
                app.ChatBot.close()


if __name__ == "__main__":
    Proton().run()

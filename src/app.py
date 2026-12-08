"""Eel dashboard for the original GPL-3.0 Gesture-Controlled-Virtual-Mouse project."""
import math
import os
import threading
from collections import deque
from queue import Queue

import eel
from Gesture_Controller import DEFAULTS, GestureController

lock = threading.RLock()
shutdown = threading.Event()
settings = dict(DEFAULTS)
status = dict(state="stopped", tracking=False, gesture="Idle", error="", voice=False, voice_available=False)
controller = None
worker = None
messages = deque(maxlen=100)


def report(**data):
    with lock:
        status.update(data)


def message(text, sender="app"):
    with lock:
        messages.append({"text": str(text), "sender": sender})


@eel.expose
def start_controller():
    global controller, worker
    with lock:
        if worker is not None and worker.is_alive():
            return "Controller is already active."
        controller = GestureController(settings, report)
        status.update(state="starting", error="")
        worker = threading.Thread(target=controller.start, daemon=True)
        worker.start()
    return "Starting camera..."


@eel.expose
def stop_controller():
    with lock:
        if worker is not None and worker.is_alive():
            controller.stop()
            status["state"] = "stopping"
            return "Stopping controller..."
    return "Controller is stopped."


@eel.expose
def pause_controller():
    with lock:
        if worker is None or not worker.is_alive():
            return "Start the controller first."
        if controller.pause_event.is_set():
            controller.pause_event.clear()
            return "Resuming controller..."
        controller.pause_event.set()
    return "Pausing controller..."


@eel.expose
def update_settings(values):
    try:
        with lock:
            updated = dict(settings)
            for key, low, high in (("sensitivity", 0.5, 2.5), ("smoothing", 0.02, 0.4), ("cooldown", 0.2, 1.5)):
                value = float(values.get(key, updated[key]))
                if not math.isfinite(value) or not low <= value <= high:
                    raise ValueError("Invalid " + key)
                updated[key] = value
            updated["hand"] = values.get("hand", updated["hand"])
            if updated["hand"] not in ("Left", "Right"):
                raise ValueError("Choose Left or Right hand.")
            camera = float(values.get("camera", updated["camera"]))
            if not math.isfinite(camera) or not camera.is_integer() or not 0 <= camera <= 10:
                raise ValueError("Camera must be an integer from 0 to 10.")
            updated["camera"] = int(camera)
            settings.update(updated)
            if controller is not None:
                controller.configure(updated)
        return "Settings applied. Restart the controller if you changed the camera."
    except (TypeError, ValueError, AttributeError) as error:
        return "Settings error: " + str(error)


@eel.expose
def get_state():
    with lock:
        result = dict(status, settings=dict(settings), messages=list(messages))
        messages.clear()
        return result


@eel.expose
def set_voice(enabled):
    with lock:
        if enabled and not status["voice_available"]:
            return "Voice is unavailable. Check the speech-recognition dependencies."
    report(voice=bool(enabled))
    return "Voice enabled. Say Proton before a command." if enabled else "Voice disabled."


class ChatBot:
    started = False
    userinputQueue = Queue(maxsize=100)

    @staticmethod
    @eel.expose
    def getUserInput(text):
        text = str(text).strip()[:1000]
        if text and not ChatBot.userinputQueue.full():
            message(text, "user")
            ChatBot.userinputQueue.put_nowait(text)

    @staticmethod
    def isUserInput():
        return not ChatBot.userinputQueue.empty()

    @staticmethod
    def popUserInput():
        return ChatBot.userinputQueue.get_nowait()

    addUserMsg = staticmethod(lambda text: message(text, "user"))
    addAppMsg = staticmethod(message)

    @staticmethod
    def close():
        shutdown.set()
        stop_controller()
        ChatBot.started = False

    @staticmethod
    def close_callback(route, websockets):
        if not websockets:
            ChatBot.close()
            raise SystemExit

    @staticmethod
    def start():
        eel.init(os.path.join(os.path.dirname(os.path.abspath(__file__)), "web"))
        ChatBot.started = True
        try:
            eel.start("index.html", host="localhost", port=27005, mode="chrome",
                      size=(1100, 780), close_callback=ChatBot.close_callback)
        finally:
            ChatBot.close()
            if worker is not None:
                worker.join(timeout=3)

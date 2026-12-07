from pathlib import Path
from queue import Empty, Queue

import eel


class ChatBot:
    started = False
    userinputQueue = Queue()

    @staticmethod
    def isUserInput():
        return not ChatBot.userinputQueue.empty()

    @staticmethod
    def popUserInput():
        try:
            return ChatBot.userinputQueue.get_nowait()
        except Empty:
            return ""

    @staticmethod
    @eel.expose
    def getUserInput(msg):
        if isinstance(msg, str) and msg.strip():
            ChatBot.userinputQueue.put(msg.strip())

    @staticmethod
    def addUserMsg(msg):
        eel.addUserMsg(msg)

    @staticmethod
    def addAppMsg(msg):
        # Proton also sends formatted directory listings through this method.
        eel.addAppMsg(msg)

    @staticmethod
    def close():
        ChatBot.started = False

    @staticmethod
    def close_callback(route, websockets):
        if not websockets:
            ChatBot.close()

    @staticmethod
    def start():
        web_folder = Path(__file__).resolve().parent / "web"
        index_file = web_folder / "index.html"

        if not index_file.is_file():
            print(f"Cannot start Proton. Missing chat page: {index_file}")
            return

        try:
            eel.init(str(web_folder), allowed_extensions=[".js", ".html"])
            eel.start(
                "index.html",
                mode="chrome",
                host="localhost",
                port=27005,
                block=False,
                size=(420, 600),
                position=(10, 100),
                disable_cache=True,
                close_callback=ChatBot.close_callback,
            )

            ChatBot.started = True
            while ChatBot.started:
                eel.sleep(0.1)

        except Exception as error:
            print(f"Proton chat window error: {error}")
        finally:
            ChatBot.started = False

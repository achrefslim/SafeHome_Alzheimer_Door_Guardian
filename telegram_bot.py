"""
telegram_bot.py - notifications to the family + remote commands
================================================================
Sends text, photos and videos. Listens for commands from the family chat:
/status /photo /open /lock /stop /medtest /history /help

Everything runs in background threads so the camera never freezes.
"""

import threading
import time

COMMANDS = {"status", "photo", "open", "lock", "stop", "medtest", "history", "help"}


class TelegramBot:
    def __init__(self, token, chat_id):
        self.enabled = False
        if not (token and chat_id):
            print("[TELEGRAM] disabled (no token / chat id in config.py)")
            return
        try:
            import requests
            self.requests = requests
        except ImportError:
            print("[TELEGRAM] disabled: install python3-requests")
            return
        self.url = f"https://api.telegram.org/bot{token}"
        self.chat_id = str(chat_id)
        self.enabled = True
        print("[TELEGRAM] enabled")

    # ---------------- sending ----------------
    def _post(self, method, data, files=None, timeout=30):
        try:
            r = self.requests.post(f"{self.url}/{method}", data=data,
                                   files=files, timeout=timeout)
            if not r.ok:
                print(f"[TELEGRAM] {method} error:", r.text[:200])
        except Exception as e:
            print(f"[TELEGRAM] {method} error:", e)

    def _run(self, func, wait):
        if wait:
            func()
        else:
            threading.Thread(target=func, daemon=True).start()

    def send(self, text, wait=False):
        if not self.enabled:
            return
        self._run(lambda: self._post("sendMessage",
                                     {"chat_id": self.chat_id, "text": text}), wait)

    def send_photo(self, path, caption):
        if not self.enabled:
            return
        if not path:
            return self.send(caption)

        def f():
            with open(path, "rb") as photo:
                self._post("sendPhoto", {"chat_id": self.chat_id, "caption": caption},
                           files={"photo": photo})
        self._run(f, False)

    def send_video(self, path, caption):
        if not self.enabled:
            return

        def f():
            with open(path, "rb") as video:
                self._post("sendVideo", {"chat_id": self.chat_id, "caption": caption},
                           files={"video": video}, timeout=120)
        self._run(f, False)

    # ---------------- receiving commands ----------------
    def start_listening(self, command_queue):
        if not self.enabled:
            return

        def loop():
            offset = None
            # skip old messages, so an old "/open" is never executed at start-up
            try:
                r = self.requests.get(f"{self.url}/getUpdates",
                                      params={"offset": -1, "timeout": 0},
                                      timeout=15).json()
                if r.get("result"):
                    offset = r["result"][-1]["update_id"] + 1
            except Exception:
                pass

            while True:
                try:
                    r = self.requests.get(f"{self.url}/getUpdates",
                                          params={"timeout": 20, "offset": offset},
                                          timeout=30).json()
                    for u in r.get("result", []):
                        offset = u["update_id"] + 1
                        m = u.get("message") or {}
                        if str(m.get("chat", {}).get("id")) != self.chat_id:
                            continue        # only the family chat can control
                        text = (m.get("text") or "").strip()
                        if not text.startswith("/"):
                            continue
                        cmd = text.split()[0][1:].split("@")[0].lower()
                        if cmd in COMMANDS:
                            command_queue.put(cmd)
                except Exception:
                    time.sleep(5)

        threading.Thread(target=loop, daemon=True).start()

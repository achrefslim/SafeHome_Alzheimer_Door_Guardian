"""
STEP 5 - Telegram setup helper
===============================
1. On your phone, open Telegram, search @BotFather, send /newbot,
   choose a name -> BotFather gives you a TOKEN.
2. Paste the token in config.py  (TELEGRAM_TOKEN = "...")
3. Run this script, then send any message (e.g. "hello") to your bot.
   (For a family GROUP: add the bot to the group and send a message there.)
4. The script prints the CHAT ID -> paste it in config.py (TELEGRAM_CHAT_ID)
5. Run this script again: it sends a test message to confirm.
"""

import time

import requests

import config as C


def main():
    if not C.TELEGRAM_TOKEN:
        print("[ERROR] TELEGRAM_TOKEN is empty in config.py (see the steps at the top).")
        return
    url = f"https://api.telegram.org/bot{C.TELEGRAM_TOKEN}"

    me = requests.get(f"{url}/getMe", timeout=15).json()
    if not me.get("ok"):
        print("[ERROR] Invalid token:", me)
        return
    print(f"Bot OK: @{me['result']['username']}")

    if C.TELEGRAM_CHAT_ID:
        r = requests.post(f"{url}/sendMessage", timeout=15,
                          data={"chat_id": C.TELEGRAM_CHAT_ID,
                                "text": "✅ SafeHome Alzheimer: Telegram works!"}).json()
        print("Test message sent!" if r.get("ok") else f"[ERROR] {r}")
        return

    print("\nNow open the Telegram APP on your phone, open your bot, press START")
    print("and send \"hello\" there (NOT here in Thonny). Waiting 90 s...")
    seen = set()
    end = time.time() + 90
    offset = None
    while time.time() < end:
        try:
            r = requests.get(f"{url}/getUpdates", params={"timeout": 5, "offset": offset},
                             timeout=15).json()
        except requests.exceptions.RequestException as e:
            print("  (network hiccup, retrying...)", type(e).__name__)
            time.sleep(2)
            continue
        for u in r.get("result", []):
            offset = u["update_id"] + 1
            chat = (u.get("message") or u.get("my_chat_member") or {}).get("chat", {})
            cid = chat.get("id")
            if cid and cid not in seen:
                seen.add(cid)
                name = chat.get("title") or chat.get("first_name", "")
                print(f"  CHAT ID = {cid}   ({chat.get('type')}: {name})")
        if seen:
            break
    if seen:
        print("\nCopy the CHAT ID into config.py: TELEGRAM_CHAT_ID = \"...\"")
        print("Then run this script again to send a test message.")
    else:
        print("No message received. Did you send a message to the bot?")


if __name__ == "__main__":
    main()

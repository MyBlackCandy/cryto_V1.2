import os
import time
import json
import requests
from decimal import Decimal

CHECK_INTERVAL = 20
STATE_FILE = "state.json"
ADDRESS_FILE = "addresses.json"

BOT_TOKEN = os.getenv("BOT_TOKEN")
ETHERSCAN_API = os.getenv("ETHERSCAN_API")

# ================= LOAD / SAVE =================

def load_json(file, default):
    if os.path.exists(file):
        with open(file, "r") as f:
            return json.load(f)
    return default

def save_json(file, data):
    with open(file, "w") as f:
        json.dump(data, f, indent=2)

state = load_json(STATE_FILE, {})
addresses = load_json(ADDRESS_FILE, {})

# ================= TELEGRAM =================

def send_message(chat_id, text):
    try:
        requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            data={"chat_id": chat_id, "text": text},
            timeout=10
        )
    except Exception as e:
        print("Telegram error:", e)

def get_updates(offset=None):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
    params = {"timeout": 30}
    if offset:
        params["offset"] = offset
    r = requests.get(url, params=params, timeout=35).json()
    return r.get("result", [])

# ================= COMMAND HANDLER =================

def ensure_chat(chat_id):
    if chat_id not in addresses:
        addresses[chat_id] = {
            "tron": [],
            "eth": [],
            "btc": [],
            "sol": []
        }

def handle_commands():
    global addresses

    updates = get_updates()
    for update in updates:
        message = update.get("message")
        if not message:
            continue

        text = message.get("text", "")
        chat_id = str(message["chat"]["id"])

        ensure_chat(chat_id)

        parts = text.split()
        if not parts:
            continue

        # ADD
        if parts[0] == "/add" and len(parts) == 3:
            chain = parts[1].lower()
            addr = parts[2]

            if chain in addresses[chat_id]:
                if addr not in addresses[chat_id][chain]:
                    addresses[chat_id][chain].append(addr)
                    save_json(ADDRESS_FILE, addresses)
                    send_message(chat_id, f"✅ เพิ่ม {chain.upper()}:\n{addr}")
                else:
                    send_message(chat_id, "⚠️ มีที่อยู่นี้แล้ว")

        # REMOVE
        elif parts[0] == "/remove" and len(parts) == 3:
            chain = parts[1].lower()
            addr = parts[2]

            if chain in addresses[chat_id] and addr in addresses[chat_id][chain]:
                addresses[chat_id][chain].remove(addr)
                save_json(ADDRESS_FILE, addresses)
                send_message(chat_id, f"❌ ลบ {chain.upper()}:\n{addr}")

        # LIST
        elif parts[0] == "/list":
            msg = "📋 รายการที่ติดตาม\n\n"
            for chain, addrs in addresses[chat_id].items():
                msg += f"{chain.upper()}:\n"
                for a in addrs:
                    msg += f"- {a}\n"
                msg += "\n"
            send_message(chat_id, msg.strip())

# ================= PRICE =================

def get_price(symbol):
    if symbol == "tron":
        return Decimal(1)

    ids = {"btc": "bitcoin", "eth": "ethereum", "sol": "solana"}

    try:
        r = requests.get(
            "https://api.coingecko.com/api/v3/simple/price",
            params={"ids": ids[symbol], "vs_currencies": "usd"},
            timeout=10
        ).json()
        return Decimal(r[ids[symbol]]["usd"])
    except:
        return Decimal(0)

# ================= CHECKERS =================

def check_tron():
    for chat_id, chains in addresses.items():
        for addr in chains["tron"]:
            try:
                url = f"https://api.trongrid.io/v1/accounts/{addr}/transactions/trc20?limit=1"
                res = requests.get(url, timeout=10).json()
                tx = res.get("data", [None])[0]
                if not tx:
                    continue

                txid = tx["transaction_id"]
                key = f"{chat_id}_tron_{addr}"

                if state.get(key) == txid:
                    continue

                val = Decimal(tx["value"]) / Decimal(10 ** int(tx["token_info"]["decimals"]))
                usd = val * Decimal(1)

                msg = f"🟢 TRC20\n{val:.6f} USDT\n≈ ${usd:.2f}\n{txid}"

                send_message(chat_id, msg)
                state[key] = txid
                save_json(STATE_FILE, state)

            except:
                pass

def check_eth():
    for chat_id, chains in addresses.items():
        for addr in chains["eth"]:
            try:
                params = {
                    "module": "account",
                    "action": "txlist",
                    "address": addr,
                    "sort": "desc",
                    "apikey": ETHERSCAN_API
                }
                r = requests.get("https://api.etherscan.io/api", params=params, timeout=10).json()
                tx = r.get("result", [None])[0]
                if not tx:
                    continue

                txid = tx["hash"]
                key = f"{chat_id}_eth_{addr}"

                if state.get(key) == txid:
                    continue

                val = Decimal(tx["value"]) / Decimal(10 ** 18)
                usd = val * get_price("eth")

                msg = f"🔵 ETH\n{val:.6f} ETH\n≈ ${usd:.2f}\n{txid}"

                send_message(chat_id, msg)
                state[key] = txid
                save_json(STATE_FILE, state)

            except:
                pass

# ================= MAIN =================

def main():
    print("Bot started...")
    while True:
        handle_commands()
        check_tron()
        check_eth()
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()

# watchdog.py
import json
from datetime import datetime
import telebot
from config import TELEGRAM_TOKEN, CHANNEL_ID
from bot import DB_FILE

import logging
import threading
import time

logging.basicConfig(
    filename="watchdog.log",
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

bot = telebot.TeleBot(TELEGRAM_TOKEN)
file_lock = threading.Lock()

def load_payments():
    with file_lock:
        try:
            with open(DB_FILE, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            return {}

def save_payments(data):
    with file_lock:
        with open(DB_FILE, 'w') as f:
            json.dump(data, f, indent=2)

def check_and_cleanup():
    payments = load_payments()
    now = datetime.now()
    updated = False

    for label, payment in payments.items():
        if not payment.get("user_id") or not payment.get("expires_at"):
            logging.warning(f"⚠️ Запись {label} пропущена: отсутствует user_id или expires_at")
            continue
        if payment.get("status") != "paid":
            continue
        expires_at = payment.get("expires_at")
        if not expires_at:
            continue
        try:
            try:
                expires = datetime.fromisoformat(expires_at)
            except Exception:
                expires = datetime.fromtimestamp(float(expires_at))
        except Exception as e:
            logging.error(f"Ошибка чтения даты: {e}")
            continue

        if now > expires:
            user_id = payment["user_id"]
            try:
                bot.ban_chat_member(CHANNEL_ID, user_id, until_date=now.timestamp() + 60)
                bot.unban_chat_member(CHANNEL_ID, user_id)
                logging.info(f"❌ Подписка №{label} (user_id: {user_id}) истекла — пользователь удалён")
            except Exception as e:
                msg = str(e)
                if "not enough rights" in msg:
                    logging.error(f"⚠️ Нет прав для удаления {user_id}: {e}")
                else:
                    logging.warning(f"⚠️ Не удалось удалить {user_id}: {e}")

            payment["status"] = "expired"
            updated = True

    if updated:
        save_payments(payments)

if __name__ == '__main__':
    logging.info("🔍 Запуск планировщика...")
    check_and_cleanup()
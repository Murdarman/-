# webhook_handler.py
from flask import Flask, request, abort
import hmac
import json
import telebot
import logging
from datetime import datetime, timedelta
import time
import re
from config import TELEGRAM_TOKEN, CHANNEL_ID, DA_MIN_AMOUNT, DA_WEBHOOK_SECRET, ADMIN_USERNAMES, INVITE_LINK_EXPIRATION
from bot import DB_FILE, TARIFFS, register_bot_handlers

logging.basicConfig(
    filename="webhook.log",
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

bot = telebot.TeleBot(TELEGRAM_TOKEN)
register_bot_handlers(bot)
app = Flask(__name__)

def load_payments():
    try:
        with open(DB_FILE, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

def save_payments(data):
    with open(DB_FILE, 'w') as f:
        json.dump(data, f, indent=2)

def verify_webhook(req):
    secret = req.headers.get("X-Webhook-Secret")
    return hmac.compare_digest(secret or "", DA_WEBHOOK_SECRET or "")

# --- Telegram webhook ---
@app.route('/telegram_webhook', methods=['POST'])
def telegram_webhook():
    json_str = request.get_data().decode('utf-8')
    update = telebot.types.Update.de_json(json_str)
    bot.process_new_updates([update])
    return '', 200

# --- Donation Alerts webhook ---
@app.route("/donationalerts_webhook", methods=['POST'])
def donationalerts_webhook():
    if not verify_webhook(request):
        abort(403)

    data = request.json
    if not data:
        logging.warning("❗ Нет JSON-данных в запросе")
        return "No JSON data", 400

    comment = data.get('comment', '')
    amount = float(data.get('amount', 0))
    if amount < DA_MIN_AMOUNT:
        logging.warning(f"❗ Сумма {amount} меньше минимальной ({DA_MIN_AMOUNT})")
        return "", 200

    match = re.search(r'@(\w+)', comment)
    if not match:
        logging.warning("⚠️ В комментарии не найден Telegram username")
        return "", 200

    username = match.group(1).lower()
    payments = load_payments()

    payment = None
    label_key = None
    for label, pay in payments.items():
        if pay.get('username', '').lower() == username and pay.get('status') == 'waiting':
            payment = pay
            label_key = label
            break

    if not payment:
        logging.warning(f"⚠️ Пользователь с username @{username} не найден в базе или уже оплачен")
        return "", 200

    user_id = payment['user_id']
    tariff_key = payment['tariff']
    if tariff_key not in TARIFFS:
        logging.error(f"❗ Неизвестный тариф: {tariff_key}")
        return "", 200

    payment['status'] = 'paid'
    payment['paid_at'] = datetime.now().isoformat()
    tariff_days = TARIFFS[tariff_key]['days']
    payment['expires_at'] = (datetime.now() + timedelta(days=tariff_days)).isoformat()
    save_payments(payments)

    try:
        expire_date = int(time.time()) + INVITE_LINK_EXPIRATION
        invite_link = bot.create_chat_invite_link(CHANNEL_ID, member_limit=1, expire_date=expire_date)
        bot.send_message(user_id, f"Ваша ссылка для вступления в канал: {invite_link.invite_link}")
        logging.info(f"✅ Отправлена одноразовая инвайт-ссылка пользователю {user_id}")
        logging.info(f"✅ Оплата подтверждена: @{username} (user_id: {user_id}, label: {label_key})")
    except Exception as e:
        logging.warning(f"⚠️ Ошибка при создании или отправке инвайт-ссылки: {e}")

    try:
        admin_msg = f"💰 Новый платёж от @{username} на сумму {amount} ₽"
        for admin_username in ADMIN_USERNAMES:
            admin_user_id = None
            for pay in payments.values():
                if pay.get('username', '').lower() == admin_username.lower():
                    admin_user_id = pay.get('user_id')
                    break
            if admin_user_id:
                try:
                    bot.send_message(admin_user_id, admin_msg)
                except Exception as e:
                    logging.warning(f"⚠️ Не удалось отправить сообщение админу {admin_username}: {e}")
            else:
                logging.warning(f"⚠️ Не найден user_id для админа @{admin_username}")
    except Exception as e:
        logging.warning(f"⚠️ Ошибка при отправке сообщения админу: {e}")

    return "OK", 200

if __name__ == "__main__":
    app.run(host='0.0.0.0', port=5000)
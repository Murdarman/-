from flask import Flask, request, abort
import telebot
import json
import os
import re
import time

import config

app = Flask(__name__)
bot = telebot.TeleBot(config.TELEGRAM_TOKEN)

DB_FILE = 'payments.json'

def load_payments():
    try:
        with open(DB_FILE, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

@app.route('/webhook/' + config.DA_WEBHOOK_SECRET, methods=['POST'])
def donation_alert():
    if not request.is_json:
        print("Запрос не JSON")
        return "Bad Request", 400

    data = request.get_json()
    amount = float(data.get('amount', 0))
    comment = data.get('comment', '')

    if amount < config.DA_MIN_AMOUNT:
        print(f"Сумма {amount} меньше минимальной {config.DA_MIN_AMOUNT}")
        return "Ignored", 200

    match = re.search(r'@(\w+)', comment)
    if not match:
        print("В комментарии не найден @username")
        return "Ignored", 200

    username = match.group(1)

    payments = load_payments()

    user_id = None
    user_key = None
    for key, payment in payments.items():
        if payment.get('username', '').lstrip('@').lower() == username.lower():
            user_id = payment.get('user_id')
            user_key = key
            break

    if not user_id:
        print(f"Пользователь с username @{username} не найден в базе")
        return "Ignored", 200

    try:
        expire_date = int(time.time()) + config.INVITE_LINK_EXPIRATION
        invite_link = bot.create_chat_invite_link(chat_id=config.CHANNEL_ID, member_limit=1, expire_date=expire_date)
        invite_url = invite_link.invite_link
        bot.send_message(user_id, f"Вам предоставлена одноразовая приглашение в канал: {invite_url}")
        print(f"Одноразовая инвайт-ссылка отправлена пользователю @{username} ({user_id})")

        for admin_username in config.ADMIN_USERNAMES:
            admin_id = None
            for payment in payments.values():
                if payment.get('username', '').lstrip('@').lower() == admin_username.lstrip('@').lower():
                    admin_id = payment.get('user_id')
                    break
            if admin_id:
                admin_msg = f"Новый платёж от @{username} на сумму {amount} ₽"
                bot.send_message(admin_id, admin_msg)

        if user_key:
            payments[user_key]['status'] = "paid"
            with open(DB_FILE, 'w') as f:
                json.dump(payments, f, ensure_ascii=False, indent=4)

        return "OK", 200
    except Exception as e:
        print("Ошибка Telegram API:", e)
        return "Error", 500

@app.route('/')
def index():
    return "Bot is running!"

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
import telebot
from telebot import types
import uuid
import json
from datetime import datetime
from config import TELEGRAM_TOKEN, TARIFFS, DA_LOGIN

DB_FILE = 'payments.json'

def load_payments():
    try:
        with open(DB_FILE, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

def save_payments(data):
    with open(DB_FILE, 'w') as f:
        json.dump(data, f, indent=2)

def save_payment(user_id, username, tariff_key, label):
    data = load_payments()
    data[label] = {
        'user_id': user_id,
        'username': username,
        'tariff': tariff_key,
        'status': 'waiting',
        'created_at': datetime.now().isoformat()
    }
    save_payments(data)

def register_bot_handlers(bot):
    @bot.message_handler(commands=['start'])
    def start(message):
        print(f"[START] {message.from_user.id} @{message.from_user.username}")
        user_id = message.from_user.id
        username = message.from_user.username or "NoUsername"
        payments = load_payments()

        if not any(p['user_id'] == user_id for p in payments.values()):
            new_label = f"{user_id}_{uuid.uuid4().hex[:8]}"
            data = payments
            data[new_label] = {
                'user_id': user_id,
                'username': username,
                'tariff': None,
                'status': 'none',
                'created_at': datetime.now().isoformat()
            }
            save_payments(data)

        markup = types.InlineKeyboardMarkup(row_width=1)
        for key, info in TARIFFS.items():
            btn = types.InlineKeyboardButton(
                text=f"{info['label']} — {info['price']}₽",
                callback_data=f'buy_{key}'
            )
            markup.add(btn)
        bot.send_message(
            message.chat.id,
            f"Привет, @{username}!\nВыберите тариф для подписки на месяц:",
            reply_markup=markup
        )

    @bot.callback_query_handler(func=lambda call: call.data.startswith('buy_'))
    def handle_buy(call):
        tariff_key = call.data.split('_', 1)[1]
        user_id = call.from_user.id
        username = call.from_user.username or "NoUsername"
        if not call.from_user.username:
            bot.send_message(call.message.chat.id, "❗ У вас не установлен username.\nПожалуйста, установите его в Telegram и повторите попытку.")
            return
        print(f"[BUY] {user_id} @{username} выбрал тариф: {tariff_key}")

        if tariff_key not in TARIFFS:
            bot.answer_callback_query(call.id, "Неверный тариф")
            return

        tariff = TARIFFS[tariff_key]
        label = f"{user_id}_{uuid.uuid4().hex[:8]}"
        save_payment(user_id, username, tariff_key, label)

        donation_url = f"https://www.donationalerts.com/r/{DA_LOGIN}?amount={tariff['price']}&comment=@{username}"

        bot.send_message(
            call.message.chat.id,
            f"💵 *Подписка:* _{tariff['label']}_ — {tariff['price']}₽\n\n"
            f"🔗 [Перейти к оплате]({donation_url})\n\n"
            f"❗ В комментарии обязательно укажите ваш Telegram @username\n"
            f"После оплаты доступ будет выдан автоматически.",
            parse_mode='Markdown',
            disable_web_page_preview=True
        )
    print("🤖 Bot handlers registered")
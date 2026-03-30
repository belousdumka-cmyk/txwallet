import os
import sqlite3
import secrets
import hashlib
import requests
import json
import time
import threading
from datetime import datetime
from flask import Flask, request, jsonify
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes

# ========== НАСТРОЙКИ (ВСТАВЬ СВОИ) ==========
TELEGRAM_TOKEN = "8723511290:AAEcBxGWc7IQXJOiR38AAds5ApMCwNZrn24"
TON_API_KEY = "2ef46744f7635fd01e28e4d561fa2d76d5ce33ff559f03dbf6a77f38f0c54bbf"  # https://toncenter.com

# API ENDPOINTS
TON_API_URL = "https://toncenter.com/api/v2"
TON_RPC_URL = "https://toncenter.com/api/v2/jsonRPC"

# ========== БАЗА ДАННЫХ ==========
def init_db():
    conn = sqlite3.connect('txwallet.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        address TEXT,
        private_key TEXT,
        balance REAL DEFAULT 0,
        created_at TEXT
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        tx_hash TEXT,
        type TEXT,
        amount REAL,
        address TEXT,
        status TEXT,
        created_at TEXT
    )''')
    conn.commit()
    conn.close()

def get_user(user_id):
    conn = sqlite3.connect('txwallet.db')
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = c.fetchone()
    conn.close()
    return user

def register_user(user_id, username):
    conn = sqlite3.connect('txwallet.db')
    c = conn.cursor()
    user = c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    if not user:
        address, private_key = generate_ton_wallet()
        c.execute("INSERT INTO users (user_id, username, address, private_key, created_at) VALUES (?, ?, ?, ?, ?)",
                  (user_id, username, address, private_key, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def update_balance(user_id, amount):
    conn = sqlite3.connect('txwallet.db')
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

def add_transaction(user_id, tx_hash, tx_type, amount, address, status):
    conn = sqlite3.connect('txwallet.db')
    c = conn.cursor()
    c.execute("INSERT INTO transactions (user_id, tx_hash, type, amount, address, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
              (user_id, tx_hash, tx_type, amount, address, status, datetime.now().isoformat()))
    conn.commit()
    conn.close()

# ========== ГЕНЕРАЦИЯ TON КОШЕЛЬКА ==========
def generate_ton_wallet():
    """Генерирует TON адрес и приватный ключ (симуляция для демо)"""
    # В реальном проекте используй библиотеку ton
    priv = secrets.token_hex(32)
    addr = "EQ" + hashlib.sha256(priv.encode()).hexdigest()[:46]
    return addr, priv

# ========== РАБОТА С TON BLOCKCHAIN ==========
def get_ton_balance(address):
    """Получает баланс TON адреса через Toncenter API"""
    try:
        url = f"{TON_API_URL}/getAddressBalance"
        params = {"address": address, "api_key": TON_API_KEY}
        response = requests.get(url, params=params, timeout=10)
        if response.status_code == 200:
            data = response.json()
            if data.get("ok"):
                balance = int(data.get("result", 0)) / 1e9
                return balance
    except Exception as e:
        print(f"Balance error: {e}")
    return 0

def send_ton(private_key, to_address, amount):
    """Отправляет TON (требует реальную подпись)"""
    # ВНИМАНИЕ: Это демо-версия. Реальная отправка требует библиотеку ton.
    # Для реальной работы используй pytonlib или ton
    try:
        amount_nano = int(amount * 1e9)
        # Здесь должна быть реальная подпись и отправка
        # Возвращаем тестовый хэш
        tx_hash = hashlib.sha256(f"{private_key}{to_address}{amount_nano}".encode()).hexdigest()[:64]
        return True, tx_hash
    except Exception as e:
        return False, str(e)

def check_transaction(tx_hash):
    """Проверяет статус транзакции"""
    try:
        url = f"{TON_API_URL}/getTransaction"
        params = {"hash": tx_hash, "api_key": TON_API_KEY}
        response = requests.get(url, params=params, timeout=10)
        if response.status_code == 200:
            data = response.json()
            if data.get("ok") and data.get("result"):
                return data["result"].get("status") == "ok"
    except:
        pass
    return False

# ========== ТЕЛЕГРАМ БОТ ==========
app_flask = Flask(__name__)
telegram_app = Application.builder().token(TELEGRAM_TOKEN).build()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    username = update.effective_user.username or str(user_id)
    register_user(user_id, username)
    user = get_user(user_id)
    
    # Обновляем баланс из блокчейна
    real_balance = get_ton_balance(user[2])
    update_balance(user_id, real_balance - (user[4] or 0))
    
    keyboard = [
        [InlineKeyboardButton("💰 Баланс", callback_data="balance"),
         InlineKeyboardButton("📤 Отправить", callback_data="send")],
        [InlineKeyboardButton("📥 Получить", callback_data="receive"),
         InlineKeyboardButton("📜 История", callback_data="history")],
        [InlineKeyboardButton("🔄 Обновить баланс", callback_data="refresh")],
    ]
    
    await update.message.reply_text(
        f"🔵 *TxWallet* — Твой TON кошелёк\n\n"
        f"👤 *Пользователь:* {username}\n"
        f"💰 *Баланс:* {real_balance:.4f} TON\n"
        f"📌 *Адрес:* `{user[2][:20]}...`\n\n"
        f"👇 Выбери действие:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

async def balance_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    user = get_user(user_id)
    
    real_balance = get_ton_balance(user[2])
    update_balance(user_id, real_balance - (user[4] or 0))
    
    await query.edit_message_text(
        f"💰 *Баланс:* {real_balance:.4f} TON\n\n"
        f"📌 *Адрес:* `{user[2]}`",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="back")]]),
        parse_mode="Markdown"
    )

async def receive_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    user = get_user(user_id)
    
    text = (f"📥 *Ваш TON адрес для пополнения*\n\n"
            f"`{user[2]}`\n\n"
            f"💰 *Минимальная сумма:* 0.1 TON\n"
            f"⏳ *Время подтверждения:* 10-30 секунд\n\n"
            f"📱 *Отсканируй QR код или скопируй адрес*\n"
            f"🔗 [Открыть в Tonkeeper](https://tonkeeper.com/transfer/{user[2]})")
    
    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="back")]]),
        parse_mode="Markdown",
        disable_web_page_preview=True
    )

async def send_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data["send_step"] = "address"
    await query.edit_message_text(
        "📤 *Отправка TON*\n\n"
        "Введи адрес получателя (начинается с EQ или UQ):",
        parse_mode="Markdown"
    )

async def history_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id
    
    conn = sqlite3.connect('txwallet.db')
    c = conn.cursor()
    c.execute("SELECT tx_hash, type, amount, address, status, created_at FROM transactions WHERE user_id = ? ORDER BY id DESC LIMIT 10", (user_id,))
    rows = c.fetchall()
    conn.close()
    
    if not rows:
        text = "📜 *История транзакций*\n\nПока нет операций"
    else:
        text = "📜 *ПОСЛЕДНИЕ ТРАНЗАКЦИИ*\n\n"
        for row in rows:
            tx_hash, tx_type, amount, address, status, date = row
            emoji = "📤" if tx_type == "send" else "📥"
            status_emoji = "✅" if status == "completed" else "⏳"
            text += f"{emoji} *{tx_type.upper()}* {status_emoji}\n"
            text += f"💰 {amount:.4f} TON\n"
            text += f"📎 `{address[:20]}...`\n"
            text += f"🕐 {date[:16]}\n\n"
    
    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="back")]]),
        parse_mode="Markdown"
    )

async def refresh_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer("Обновляю баланс...")
    user_id = query.from_user.id
    user = get_user(user_id)
    
    real_balance = get_ton_balance(user[2])
    update_balance(user_id, real_balance - (user[4] or 0))
    
    await query.edit_message_text(
        f"🔄 *Баланс обновлён*\n\n💰 {real_balance:.4f} TON",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="back")]]),
        parse_mode="Markdown"
    )

async def back_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id
    user = get_user(user_id)
    real_balance = get_ton_balance(user[2])
    
    keyboard = [
        [InlineKeyboardButton("💰 Баланс", callback_data="balance"),
         InlineKeyboardButton("📤 Отправить", callback_data="send")],
        [InlineKeyboardButton("📥 Получить", callback_data="receive"),
         InlineKeyboardButton("📜 История", callback_data="history")],
        [InlineKeyboardButton("🔄 Обновить баланс", callback_data="refresh")],
    ]
    
    await query.edit_message_text(
        f"🔵 *TxWallet* — Твой TON кошелёк\n\n"
        f"💰 *Баланс:* {real_balance:.4f} TON\n"
        f"📌 *Адрес:* `{user[2][:20]}...`\n\n"
        f"👇 Выбери действие:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text.strip()
    
    if context.user_data.get("send_step") == "address":
        address = text
        if not (address.startswith("EQ") or address.startswith("UQ")):
            await update.message.reply_text("❌ Неверный адрес. Адрес должен начинаться с EQ или UQ")
            return
        
        context.user_data["send_address"] = address
        context.user_data["send_step"] = "amount"
        await update.message.reply_text("📤 Введи сумму для отправки (в TON):")
    
    elif context.user_data.get("send_step") == "amount":
        try:
            amount = float(text)
            if amount <= 0:
                await update.message.reply_text("❌ Сумма должна быть больше 0")
                return
            
            user = get_user(user_id)
            if not user:
                await update.message.reply_text("❌ Пользователь не найден")
                return
            
            real_balance = get_ton_balance(user[2])
            if real_balance < amount:
                await update.message.reply_text(f"❌ Недостаточно средств. Баланс: {real_balance:.4f} TON")
                return
            
            address = context.user_data["send_address"]
            
            await update.message.reply_text(f"🔄 *Отправка {amount} TON*\n\n"
                                           f"📎 Получатель: `{address}`\n\n"
                                           f"⏳ Отправляю...",
                                           parse_mode="Markdown")
            
            success, tx_hash = send_ton(user[3], address, amount)
            
            if success:
                add_transaction(user_id, tx_hash, "send", amount, address, "pending")
                await update.message.reply_text(
                    f"✅ *Транзакция отправлена!*\n\n"
                    f"💰 Сумма: {amount} TON\n"
                    f"📎 Получатель: `{address}`\n"
                    f"🔗 Хэш: `{tx_hash[:30]}...`\n\n"
                    f"⏳ Ожидай подтверждения (10-30 сек)",
                    parse_mode="Markdown"
                )
                
                # Запускаем проверку подтверждения
                threading.Thread(target=wait_for_confirmation, args=(user_id, tx_hash, amount, address, context.bot)).start()
            else:
                await update.message.reply_text(f"❌ Ошибка отправки: {tx_hash}")
            
            context.user_data["send_step"] = None
            
        except ValueError:
            await update.message.reply_text("❌ Введи корректную сумму")

def wait_for_confirmation(user_id, tx_hash, amount, address, bot):
    """Ждёт подтверждения транзакции"""
    import asyncio
    for _ in range(30):  # 30 попыток по 2 секунды = 60 секунд
        if check_transaction(tx_hash):
            conn = sqlite3.connect('txwallet.db')
            c = conn.cursor()
            c.execute("UPDATE transactions SET status = 'completed' WHERE tx_hash = ?", (tx_hash,))
            conn.commit()
            conn.close()
            asyncio.run(bot.send_message(user_id, f"✅ Транзакция подтверждена!\n💰 {amount} TON отправлено на {address[:20]}..."))
            return
        time.sleep(2)
    asyncio.run(bot.send_message(user_id, f"⏳ Транзакция {tx_hash[:20]}... всё ещё в обработке"))

# ========== FLASK ДЛЯ WEBHOOK (ОПЦИОНАЛЬНО) ==========
@app_flask.route('/')
def home():
    return "🔵 TxWallet is running!"

def run_flask():
    app_flask.run(host="0.0.0.0", port=5000)

# ========== ЗАПУСК ==========
def main():
    init_db()
    
    # Команды
    telegram_app.add_handler(CommandHandler("start", start))
    
    # Callbacks
    telegram_app.add_handler(CallbackQueryHandler(balance_callback, pattern="^balance$"))
    telegram_app.add_handler(CallbackQueryHandler(receive_callback, pattern="^receive$"))
    telegram_app.add_handler(CallbackQueryHandler(send_callback, pattern="^send$"))
    telegram_app.add_handler(CallbackQueryHandler(history_callback, pattern="^history$"))
    telegram_app.add_handler(CallbackQueryHandler(refresh_callback, pattern="^refresh$"))
    telegram_app.add_handler(CallbackQueryHandler(back_callback, pattern="^back$"))
    
    # Message handlers
    telegram_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))
    
    # Запуск Flask в фоне (для Render)
    threading.Thread(target=run_flask, daemon=True).start()
    
    print("🔵 TxWallet запущен!")
    print(f"📱 Бот: @{telegram_app.bot.username if hasattr(telegram_app, 'bot') else 'ваш_бот'}")
    print(f"💎 TON API: {TON_API_URL}")
    
    telegram_app.run_polling()

if __name__ == "__main__":
    main()
import asyncio
import logging
import os
import random
import sqlite3
from datetime import datetime

from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message
from aiohttp import web

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN")
OWNER_IDS = [int(x) for x in os.getenv("OWNER_IDS", "").split(",") if x.strip()]
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "")
PORT = int(os.getenv("PORT", "3000"))

DB_PATH = "manicgram.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        balance INTEGER DEFAULT 5000,
        number TEXT,
        created_at TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS numbers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        number TEXT UNIQUE,
        owner_id INTEGER,
        is_primary INTEGER DEFAULT 0,
        created_at TEXT
    )""")
    conn.commit()
    conn.close()

def get_user(user_id, username=""):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    if not row:
        balance = 10000000 if user_id in OWNER_IDS else 5000
        c.execute("INSERT INTO users (user_id, username, balance, created_at) VALUES (?,?,?,?)",
                  (user_id, username, balance, datetime.now().isoformat()))
        conn.commit()
        c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone()
    conn.close()
    return row

def gen_number():
    prefix = random.choice(["+44", "+1"])
    if prefix == "+44":
        return f"+44 7700 9{random.randint(10000,99999)}"
    else:
        return f"+1 202 555 {random.randint(1000,9999)}"

async def cmd_start(message: Message):
    user = get_user(message.from_user.id, message.from_user.username or "")
    if user[3]:
        await message.answer(f"Твой номер: {user[3]}\nБаланс: {user[2]} Manic Stars")
        return
    number = gen_number()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET number=? WHERE user_id=?", (number, message.from_user.id))
    c.execute("INSERT INTO numbers (number, owner_id, is_primary, created_at) VALUES (?,?,?,?)",
              (number, message.from_user.id, 1, datetime.now().isoformat()))
    conn.commit()
    conn.close()
    await message.answer(f"Твой номер: {number}\nБаланс: {user[2]} Manic Stars")

async def cmd_balance(message: Message):
    user = get_user(message.from_user.id, message.from_user.username or "")
    await message.answer(f"Баланс: {user[2]} Manic Stars")

async def cmd_buy_number(message: Message):
    user = get_user(message.from_user.id, message.from_user.username or "")
    price = 1000
    if user[2] < price:
        await message.answer(f"Недостаточно Manic Stars. Нужно {price}, у тебя {user[2]}")
        return
    number = gen_number()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET balance=balance-? WHERE user_id=?", (price, message.from_user.id))
    c.execute("INSERT INTO numbers (number, owner_id, is_primary, created_at) VALUES (?,?,?,?)",
              (number, message.from_user.id, 0, datetime.now().isoformat()))
    conn.commit()
    conn.close()
    await message.answer(f"Куплен новый номер: {number}\nСписано {price} Manic Stars")

async def handle_code(request):
    data = await request.json()
    user_id = data.get("user_id")
    code = data.get("code")
    if user_id and code:
        try:
            await bot.send_message(user_id, f"Код входа: {code}")
        except Exception as e:
            logging.error(f"send code error: {e}")
    return web.json_response({"ok": True})

async def main():
    global bot
    init_db()
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.message.register(cmd_start, Command("start"))
    dp.message.register(cmd_balance, Command("balance"))
    dp.message.register(cmd_buy_number, Command("buy_number"))

    app = web.Application()
    app.router.add_post("/code", handle_code)
    app.router.add_get("/", lambda r: web.json_response({"status": "ok"}))

    if WEBHOOK_URL:
        await bot.set_webhook(f"{WEBHOOK_URL}/webhook")
        from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
        SimpleRequestHandler(dispatcher=dp, bot=bot).register(app, path="/webhook")
        setup_application(app, dp, bot=bot)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "0.0.0.0", PORT)
        await site.start()
        logging.info(f"Webhook mode on port {PORT}")
        await asyncio.Event().wait()
    else:
        await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

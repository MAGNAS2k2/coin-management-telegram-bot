from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)
import sqlite3
from datetime import datetime

# ================= CONFIG =================

TOKEN = "8485551365:AAEc6LGEkY2DiCxPaLWCDsPfdsFgqI5AjNQ"

# Your Telegram numeric user ID
ADMIN_IDS = {1534297687}

DB_NAME = "coin_bot.db"

# ========================================

conn = sqlite3.connect(DB_NAME, check_same_thread=False)
cur = conn.cursor()

# -------- DATABASE SETUP -----------------

cur.execute("""
CREATE TABLE IF NOT EXISTS transactions (
    chat_id INTEGER,
    user_id INTEGER,
    type TEXT,      -- 'coin' or 'payment'
    amount INTEGER,
    sign TEXT,      -- '+' or '-'
    date TEXT
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS settings (
    chat_id INTEGER,
    key TEXT,
    value INTEGER,
    PRIMARY KEY (chat_id, key)
)
""")

conn.commit()

# -------- HELPERS ------------------------

def get_coin_rate(chat_id):
    cur.execute(
        "SELECT value FROM settings WHERE chat_id=? AND key='coin_rate'",
        (chat_id,)
    )
    row = cur.fetchone()
    if row:
        return row[0]

    # default rate if not set
    cur.execute(
        "INSERT INTO settings VALUES (?, 'coin_rate', 110)",
        (chat_id,)
    )
    conn.commit()
    return 110


def build_summary(chat_id):
    cur.execute(
        "SELECT type, amount, sign, date FROM transactions WHERE chat_id=?",
        (chat_id,)
    )
    rows = cur.fetchall()

    coin_lines = []
    pay_lines = []

    total_coins = 0
    total_paid = 0
    rate = get_coin_rate(chat_id)

    for t, amt, sign, d in rows:
        if t == "coin":
            delta = amt if sign == "+" else -amt
            total_coins += delta
            coin_lines.append(
                f"{d}  {sign}{amt} coins = ₹{delta * rate}"
            )
        else:
            delta = amt if sign == "+" else -amt
            total_paid += delta
            pay_lines.append(
                f"{d}  {sign}₹{amt}"
            )

    total_value = total_coins * rate
    pending = total_value - total_paid

    return (
        "📒 Coin & Payment Ledger\n\n"
        "🪙 Coin Records\n"
        + ("\n".join(coin_lines) if coin_lines else "No records")
        + "\n\n💰 Payment Records\n"
        + ("\n".join(pay_lines) if pay_lines else "No records")
        + "\n\n──────────────\n"
        f"Coin rate: ₹{rate}\n\n"
        f"Total coins: {total_coins}\n"
        f"Total value: ₹{total_value}\n\n"
        f"Paid: ₹{total_paid}\n"
        f"Pending: ₹{pending}"
    )

# -------- COMMANDS -----------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Coin Management Bot\n\n"
        "Admin:\n"
        " +100c / -50c\n"
        " /setrate 115\n\n"
        "Seller:\n"
        " +7500 / -7500\n\n"
        "/summary → View ledger"
    )

async def summary(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.message.chat_id
    await update.message.reply_text(build_summary(chat_id))

async def setrate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    chat_id = update.message.chat_id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Only admin can change coin rate.")
        return

    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: /setrate 115")
        return

    rate = int(context.args[0])

    cur.execute(
        "INSERT OR REPLACE INTO settings VALUES (?, 'coin_rate', ?)",
        (chat_id, rate)
    )
    conn.commit()

    await update.message.reply_text(
        f"✅ Coin rate updated to ₹{rate}\n\n" + build_summary(chat_id)
    )

# -------- MESSAGE HANDLER -----------------

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    user_id = update.message.from_user.id
    chat_id = update.message.chat_id
    now = datetime.now().strftime("%d-%m %H:%M")

    # ----- COIN UPDATE (ADMIN ONLY) -----
    if text.endswith("c"):
        if user_id not in ADMIN_IDS:
            await update.message.reply_text("❌ Only admin can update coins.")
            return

        sign = "+" if text.startswith("+") else "-"
        coins = int(text[1:-1])

        cur.execute(
            "INSERT INTO transactions VALUES (?, ?, 'coin', ?, ?, ?)",
            (chat_id, user_id, coins, sign, now)
        )
        conn.commit()

        await update.message.reply_text(
            f"🪙 Coin updated: {sign}{coins} coins\n\n"
            + build_summary(chat_id)
        )

    # ----- PAYMENT UPDATE (SELLER) -----
    elif text.startswith("+") or text.startswith("-"):
        sign = "+" if text.startswith("+") else "-"
        amount = int(text[1:])

        cur.execute(
            "INSERT INTO transactions VALUES (?, ?, 'payment', ?, ?, ?)",
            (chat_id, user_id, amount, sign, now)
        )
        conn.commit()

        await update.message.reply_text(
            f"💰 Payment updated: {sign}₹{amount}\n\n"
            + build_summary(chat_id)
        )

# -------- BOT START ----------------------

app = ApplicationBuilder().token(TOKEN).build()

app.add_handler(CommandHandler("start", start))
app.add_handler(CommandHandler("summary", summary))
app.add_handler(CommandHandler("setrate", setrate))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

app.run_polling()

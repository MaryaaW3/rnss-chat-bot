import os
import sqlite3
import random
import logging
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice
from telegram.ext import (
    ApplicationBuilder, CommandHandler, MessageHandler,
    CallbackQueryHandler, ConversationHandler, PreCheckoutQueryHandler,
    filters, ContextTypes
)

TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))
DB_PATH = "bot_data.db"

FREE_LIMIT = 20
VIP_PRICE = 100

logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)

(ASK_NAME, ASK_AGE, ASK_GENDER, ASK_PROVINCE, ASK_CITY, ASK_PHOTO, ASK_BIO) = range(7)
waiting = {}
partner = {}
temp_data = {}

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            name TEXT,
            age INTEGER,
            gender TEXT,
            province TEXT,
            city TEXT,
            bio TEXT,
            photo_id TEXT,
            connections INTEGER DEFAULT 0,
            vip_until TEXT,
            created_at TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS blocks (
            user_id INTEGER,
            blocked_id INTEGER
        )
    """)
    conn.commit()
    conn.close()

def db_get(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT name, age, gender, province, city, bio, photo_id, connections, vip_until FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row

def db_save_profile(user_id, username, name, age, gender, province, city, bio, photo_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        INSERT INTO users (user_id, username, name, age, gender, province, city, bio, photo_id, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            username=excluded.username,
            name=excluded.name,
            age=excluded.age,
            gender=excluded.gender,
            province=excluded.province,
            city=excluded.city,
            bio=excluded.bio,
            photo_id=excluded.photo_id
    """, (user_id, username, name, age, gender, province, city, bio, photo_id, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def db_increment_connections(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET connections = connections + 1 WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()

def db_set_vip(user_id, until):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET vip_until=? WHERE user_id=?", (until, user_id))
    conn.commit()
    conn.close()

def db_is_vip(user_id):
    row = db_get(user_id)
    if not row or not row[8]:
        return False
    try:
        return datetime.fromisoformat(row[8]) > datetime.now()
    except:
        return False

def db_can_connect(user_id):
    if db_is_vip(user_id):
        return True
    row = db_get(user_id)
    if not row:
        return False
    return (row[7] or 0) < FREE_LIMIT

def db_add_block(user_id, blocked_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO blocks (user_id, blocked_id) VALUES (?, ?)", (user_id, blocked_id))
    conn.commit()
    conn.close()

def db_is_blocked(user_id, other_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT 1 FROM blocks WHERE user_id=? AND blocked_id=?", (user_id, other_id))
    row = c.fetchone()
    conn.close()
    return bool(row)

def main_menu():
    keyboard = [
        [InlineKeyboardButton("🔍 جستجوی پارتنر", callback_data="menu_search")],
        [InlineKeyboardButton("👤 پروفایل من", callback_data="menu_profile")],
        [InlineKeyboardButton("⭐ خرید VIP", callback_data="menu_vip")],
        [InlineKeyboardButton("ℹ️ راهنما", callback_data="menu_help")],
    ]
    return InlineKeyboardMarkup(keyboard)

def gender_menu():
    keyboard = [
        [InlineKeyboardButton("👦 پسر", callback_data="gender_male")],
        [InlineKeyboardButton("👧 دختر", callback_data="gender_female")],
    ]
    return InlineKeyboardMarkup(keyboard)

def chat_menu():
    keyboard = [
        [InlineKeyboardButton("❌ قطع چت", callback_data="chat_stop")],
        [InlineKeyboardButton("🚫 گزارش", callback_data="chat_report")],
    ]
    return InlineKeyboardMarkup(keyboard)

def format_profile(user_id):
    row = db_get(user_id)
    if not row:
        return "پروفایلی ثبت نشده."
    name, age, gender, province, city, bio, photo_id, connections, vip_until = row
    gender_text = {"male": "👦 پسر", "female": "👧 دختر"}.get(gender, "نامشخص")
    vip_text = "✅ فعال" if db_is_vip(user_id) else f"❌ غیرفعال ({connections}/{FREE_LIMIT})"
    return (
        f"👤 **پروفایل**\n\n"
        f"📛 اسم: {name or 'ثبت نشده'}\n"
        f"🎂 سن: {age or 'ثبت نشده'}\n"
        f"🚻 جنسیت: {gender_text}\n"
        f"🏙️ استان: {province or 'ثبت نشده'}\n"
        f"🌆 شهر: {city or 'ثبت نشده'}\n"
        f"📝 بیو: {bio or 'ثبت نشده'}\n"
        f"⭐ VIP: {vip_text}\n"
    )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    row = db_get(user.id)
    if not row or not row[0]:
        await update.message.reply_text(
            "👋 سلام! به ربات چت ناشناس خوش اومدی!\n\n"
            "برای شروع، اول پروفایلت رو کامل کن.\nاسمت رو بفرست:"
        )
        return ASK_NAME
    await update.message.reply_text(
        f"👋 سلام {row[0]}! به ربات چت ناشناس خوش اومدی!\n\nاز منوی زیر استفاده کن:",
        reply_markup=main_menu()
    )

async def ask_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.message.text.strip()
    if len(name) > 30:
        await update.message.reply_text("اسم خیلی طولانیه! کوتاه‌تر بفرست:")
        return ASK_NAME
    temp_data[update.effective_user.id] = {"name": name}
    await update.message.reply_text("🎂 سنت رو بفرست (۱۰ تا ۹۹):")
    return ASK_AGE

async def ask_age(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        age = int(update.message.text.strip())
        if age < 10 or age > 99:
            raise ValueError
    except ValueError:
        await update.message.reply_text("لطفاً یه عدد معتبر بین ۱۰ تا ۹۹ بفرست:")
        return ASK_AGE
    temp_data[update.effective_user.id]["age"] = age
    await update.message.reply_text("🚻 جنسیتت رو انتخاب کن:", reply_markup=gender_menu())
    return ASK_GENDER

async def ask_gender(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    gender = query.data.replace("gender_", "")
    temp_data[uid]["gender"] = gender
    await query.edit_message_text("🏙️ استان خود را بفرست:")
    return ASK_PROVINCE

async def ask_province(update: Update, context: ContextTypes.DEFAULT_TYPE):
    province = update.message.text.strip()
    uid = update.effective_user.id
    temp_data[uid]["province"] = province
    await update.message.reply_text("🌆 شهرت رو بفرست:")
    return ASK_CITY

async def ask_city(update: Update, context: ContextTypes.DEFAULT_TYPE):
    city = update.message.text.strip()
    uid = update.effective_user.id
    temp_data[uid]["city"] = city
    await update.message.reply_text("🖼️ حالا یه عکس پروفایل بفرست (یا /skip):")
    return ASK_PHOTO

async def ask_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    data = temp_data.get(uid, {})
    data["photo_id"] = update.message.photo[-1].file_id if update.message.photo else None
    await update.message.reply_text("📝 یه بیو کوتاه درباره خودت بنویس (یا /skip):")
    return ASK_BIO

async def skip_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    temp_data[uid]["photo_id"] = None
    await update.message.reply_text("📝 یه بیو کوتاه درباره خودت بنویس (یا /skip):")
    return ASK_BIO

async def ask_bio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    data = temp_data.get(uid, {})
    bio = update.message.text.strip() if update.message.text and not update.message.text.startswith("/") else None
    user = update.effective_user
    db_save_profile(uid, user.username, data.get("name"), data.get("age"), data.get("gender"), data.get("province"), data.get("city"), bio, data.get("photo_id"))
    temp_data.pop(uid, None)
    await update.message.reply_text("✅ پروفایلت ثبت شد! از منو استفاده کن:", reply_markup=main_menu())
    return ConversationHandler.END

async def skip_bio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    return await ask_bio(update, context)

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    temp_data.pop(update.effective_user.id, None)
    await update.message.reply_text("لغو شد. برای شروع دوباره /start رو بزن.")
    return ConversationHandler.END

async def search_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    row = db_get(uid)
    if not row or not row[0]:
        await update.effective_message.reply_text("⚠️ اول پروفایلت رو کامل کن! /start رو بزن.")
        return
    if not db_can_connect(uid):
        await update.effective_message.reply_text(
            f"⚠️ محدودیت اتصال رایگان ({FREE_LIMIT}) تموم شده!\nبرای ادامه VIP بخر:",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⭐ خرید VIP", callback_data="menu_vip")]])
        )
        return
    if uid in partner:
        await update.effective_message.reply_text("❌ الان توی چتی! اول /stop بزن.")
        return
    if uid in waiting:
        await update.effective_message.reply_text("⏳ در صف انتظاری، صبر کن...")
        return
    candidates = [u for u in waiting if u != uid and not db_is_blocked(uid, u) and not db_is_blocked(u, uid)]
    if candidates:
        p = random.choice(candidates)
        waiting.pop(p, None)
        partner[uid] = p
        partner[p] = uid
        db_increment_connections(uid)
        db_increment_connections(p)
        await context.bot.send_message(p, "🎉 پارتنر پیدا شد! شروع کن به چت.", reply_markup=chat_menu())
        await context.bot.send_message(uid, "🎉 پارتنر پیدا شد! شروع کن به چت.", reply_markup=chat_menu())
    else:
        waiting[uid] = True
        await update.effective_message.reply_text("⏳ در صف انتظار... به محض پیدا شدن پارتنر بهت خبر می‌دم.")

async def stop_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid in waiting:
        waiting.pop(uid, None)
        await update.effective_message.reply_text("از صف خارج شدی.")
    elif uid in partner:
        p = partner.pop(uid)
        partner.pop(p, None)
        await context.bot.send_message(p, "❌ طرف مقابل چت رو قطع کرد.")
        await update.effective_message.reply_text("❌ چت قطع شد.")
    else:
        await update.effective_message.reply_text("الان توی چتی نیستی.")

async def report_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in partner:
        await update.effective_message.reply_text("الان توی چتی که گزارش بدی.")
        return
    p = partner[uid]
    db_add_block(uid, p)
    partner.pop(uid, None)
    partner.pop(p, None)
    await update.effective_message.reply_text("🚫 کاربر گزارش و بلاک شد. چت قطع شد.")
    if ADMIN_ID:
        await context.bot.send_message(ADMIN_ID, f"گزارش جدید: {uid} کاربر {p} رو گزارش کرد.")

async def buy_vip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        f"⭐ **خرید VIP**\n\n"
        f"با خرید VIP، محدودیت {FREE_LIMIT} اتصال رایگان برداشته می‌شه!\n\n"
        f"قیمت: {VIP_PRICE} Stars\nمدت: ۳۰ روز",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton(f"⭐ پرداخت {VIP_PRICE} Stars", callback_data="pay_vip")],
            [InlineKeyboardButton("🔙 بازگشت", callback_data="menu_back")],
        ]),
        parse_mode="Markdown"
    )

async def pay_vip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    await context.bot.send_invoice(
        chat_id=uid,
        title="VIP اشتراک ۳۰ روزه",
        description="دسترسی نامحدود به چت ناشناس برای ۳۰ روز",
        payload=f"vip_{uid}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice("VIP 30 روز", VIP_PRICE)],
    )

async def precheckout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.pre_checkout_query
    if query.invoice_payload.startswith("vip_"):
        await query.answer(ok=True)
    else:
        await query.answer(ok=False, error_message="خطا در پرداخت")

async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    until = (datetime.now().replace(microsecond=0) + timedelta(days=30)).isoformat()
    db_set_vip(uid, until)
    await update.message.reply_text(
        "🎉 **VIP شما فعال شد!**\n\nاز این به بعد می‌تونی نامحدود چت کنی.",
        reply_markup=main_menu(),
        parse_mode="Markdown"
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    data = query.data
    if data == "menu_search":
        await search_user(update, context)
    elif data == "menu_profile":
        await query.edit_message_text(format_profile(uid), parse_mode="Markdown", reply_markup=main_menu())
    elif data == "menu_vip":
        await buy_vip(update, context)
    elif data == "menu_help":
        await query.edit_message_text(
            "ℹ️ **راهنما**\n\n"
            "🔍 جستجوی پارتنر - پیدا کردن پارتنر تصادفی\n"
            "👤 پروفایل من - دیدن پروفایل\n"
            "⭐ خرید VIP - برداشتن محدودیت\n"
            "❌ قطع چت - پایان چت فعلی\n"
            "🚫 گزارش - گزارش کاربر فعلی",
            parse_mode="Markdown", reply_markup=main_menu()
        )
    elif data == "menu_back":
        await query.edit_message_text("منوی اصلی:", reply_markup=main_menu())
    elif data == "chat_stop":
        await stop_chat(update, context)
    elif data == "chat_report":
        await report_user(update, context)
    elif data == "pay_vip":
        await pay_vip(update, context)

async def relay(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid in partner:
        p = partner[uid]
        try:
            if update.message.photo:
                await context.bot.send_photo(p, update.message.photo[-1].file_id, caption="🖼️ عکس از پارتنرت")
            elif update.message.text:
                await context.bot.send_message(p, f"💬 {update.message.text}")
            else:
                await update.message.forward(p)
        except Exception:
            await update.message.reply_text("⚠️ پیام نرسید. طرف مقابل ربات رو بلاک کرده.")
    elif uid not in waiting:
        await update.message.reply_text("برای شروع چت /search رو بزن.")

def main():
    init_db()
    app = ApplicationBuilder().token(TOKEN).build()
    conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            ASK_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_name)],
            ASK_AGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_age)],
            ASK_GENDER: [CallbackQueryHandler(ask_gender, pattern="^gender_")],
            ASK_PROVINCE: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_province)],
            ASK_CITY: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_city)],
            ASK_PHOTO: [MessageHandler(filters.PHOTO, ask_photo), CommandHandler("skip", skip_photo)],
            ASK_BIO: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_bio), CommandHandler("skip", skip_bio)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    app.add_handler(conv)
    app.add_handler(CommandHandler("search", search_user))
    app.add_handler(CommandHandler("stop", stop_chat))
    app.add_handler(CommandHandler("report", report_user))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(PreCheckoutQueryHandler(precheckout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, relay))
    app.run_polling()

if __name__ == "__main__":
    main()

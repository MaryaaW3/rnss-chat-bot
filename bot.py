import os
import sqlite3
import random
import re
import logging
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from telegram.ext import (
    ApplicationBuilder, CommandHandler, MessageHandler,
    CallbackQueryHandler, ConversationHandler, PreCheckoutQueryHandler,
    filters, ContextTypes
)

TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))
DB_PATH = "bot_data.db"

FREE_RANDOM_LIMIT = 999
VIP_AUTO_CHATS = 50
VIP_DURATION_DAYS = 180
STAR_PLANS = {"1m": (2, 30), "3m": (6, 90), "6m": (12, 180), "12m": (20, 365)}
DIRECT_FREE_LIMIT = 10
POINTS_PER_LIKE = 5

logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)

(ASK_NAME, ASK_AGE, ASK_HEIGHT, ASK_PROVINCE, ASK_CITY, ASK_LOCATION, ASK_PHOTO, ASK_BIO) = range(8)

waiting_random = {}
waiting_selective = {}
partner = {}
temp_data = {}
pending_direct = {}
viewing_profile = {}

BAD_WORDS = ["سکس","جنده","کس","کیر","کون","لخت","شهوت","گایید","sex","porn","nude","naked","fuck","shit","bitch","ass","dick","سکسی","فحش","کثافت","عوضی","حرومزاده","لاشی","جاکش","کسخل","گه","شاش","مادرت","خواهرت","ناموست","ننت","مادر","خواهر"]
BAD_POLITICAL = ["سیاسی","انتخابات","رئیس جمهور","دولت","کابینه","مجلس","تحریم","انقلاب","شورش","ترور"]
BAD_PATTERNS = [r"http[s]?://", r"t\.me/", r"@\w+", r"\b\d{16}\b", r"\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b", r"\b09\d{9}\b", r"\b\d{10,}\b"]

def is_bad_text(text):
    if not text:
        return False
    t = text.lower()
    for w in BAD_WORDS + BAD_POLITICAL:
        if w in t:
            return True
    for p in BAD_PATTERNS:
        if re.search(p, t):
            return True
    return False

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY, username TEXT, name TEXT, age INTEGER, height INTEGER,
        gender TEXT, province TEXT, city TEXT, location TEXT, bio TEXT, photo_id TEXT,
        random_connections INTEGER DEFAULT 0, selective_connections INTEGER DEFAULT 0,
        chats_success INTEGER DEFAULT 0, reports INTEGER DEFAULT 0,
        vip_until TEXT, vip_auto INTEGER DEFAULT 0, stars INTEGER DEFAULT 0,
        points INTEGER DEFAULT 0, created_at TEXT)""")
    c.execute("CREATE TABLE IF NOT EXISTS blocks (user_id INTEGER, blocked_id INTEGER)")
    c.execute("CREATE TABLE IF NOT EXISTS contacts (user_id INTEGER, contact_id INTEGER)")
    c.execute("CREATE TABLE IF NOT EXISTS direct_msgs (user_id INTEGER, target_id INTEGER, msg TEXT, created_at TEXT)")
    conn.commit()
    conn.close()

def db_get(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""SELECT name, age, height, gender, province, city, location, bio, photo_id,
                 random_connections, selective_connections, chats_success, reports,
                 vip_until, vip_auto, stars, points FROM users WHERE user_id=?""", (user_id,))
    row = c.fetchone()
    conn.close()
    return row

def db_save_profile(user_id, username, name, age, height, gender, province, city, location, bio, photo_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""INSERT INTO users (user_id, username, name, age, height, gender, province, city, location, bio, photo_id, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, name=excluded.name, age=excluded.age,
        height=excluded.height, gender=excluded.gender, province=excluded.province, city=excluded.city,
        location=excluded.location, bio=excluded.bio, photo_id=excluded.photo_id""",
        (user_id, username, name, age, height, gender, province, city, location, bio, photo_id, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def db_update_field(user_id, field, value):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(f"UPDATE users SET {field}=? WHERE user_id=?", (value, user_id))
    conn.commit()
    conn.close()

def db_increment(user_id, field):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(f"UPDATE users SET {field} = {field} + 1 WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()

def db_add_points(user_id, points):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET points = points + ? WHERE user_id=?", (points, user_id))
    conn.commit()
    conn.close()

def db_add_stars(user_id, stars):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET stars = stars + ? WHERE user_id=?", (stars, user_id))
    conn.commit()
    conn.close()

def db_get_stars(user_id):
    row = db_get(user_id)
    return row[15] if row else 0

def db_set_vip(user_id, until, auto=0):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET vip_until=?, vip_auto=? WHERE user_id=?", (until, auto, user_id))
    conn.commit()
    conn.close()

def db_is_vip(user_id):
    row = db_get(user_id)
    if not row or not row[13]:
        return False
    try:
        return datetime.fromisoformat(row[13]) > datetime.now()
    except:
        return False

def db_get_vip_until(user_id):
    row = db_get(user_id)
    return row[13] if row else None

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

def db_add_contact(user_id, contact_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO contacts (user_id, contact_id) VALUES (?, ?)", (user_id, contact_id))
    conn.commit()
    conn.close()

def db_get_contacts(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT contact_id FROM contacts WHERE user_id=?", (user_id,))
    rows = c.fetchall()
    conn.close()
    return [r[0] for r in rows]

def db_check_vip_auto(user_id):
    row = db_get(user_id)
    if not row:
        return False
    chats = row[11] or 0
    reports = row[12] or 0
    if chats >= VIP_AUTO_CHATS and reports == 0 and not db_is_vip(user_id):
        until = (datetime.now() + timedelta(days=VIP_DURATION_DAYS)).isoformat()
        db_set_vip(user_id, until, auto=1)
        return True
    return False

def main_reply_kb():
    return ReplyKeyboardMarkup([
        [KeyboardButton("🎲 جستجوی شانسی"), KeyboardButton("🔍 جستجو")],
        [KeyboardButton("👤 پروفایل من"), KeyboardButton("⭐ خرید استارز")],
        [KeyboardButton("📜 راهنما"), KeyboardButton("🚀 استارت")],
    ], resize_keyboard=True)

def profile_view_kb(target_id):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💬 دایرکت", callback_data=f"dm_{target_id}"), InlineKeyboardButton("❤️ لایک", callback_data=f"like_{target_id}")],
        [InlineKeyboardButton("💾 ذخیره", callback_data=f"save_{target_id}"), InlineKeyboardButton("🚫 گزارش", callback_data=f"report_{target_id}")],
        [InlineKeyboardButton("⛔ بلاک", callback_data=f"block_{target_id}")],
    ])

def stars_plans_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("۱ ماهه - ۲ ستاره", callback_data="plan_1m")],
        [InlineKeyboardButton("۳ ماهه - ۶ ستاره", callback_data="plan_3m")],
        [InlineKeyboardButton("۶ ماهه - ۱۲ ستاره", callback_data="plan_6m")],
        [InlineKeyboardButton("۱ ساله - ۲۰ ستاره", callback_data="plan_12m")],
    ])

def chat_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("❌ پایان چت", callback_data="chat_stop")],
        [InlineKeyboardButton("🚫 گزارش", callback_data="chat_report")],
        [InlineKeyboardButton("👍 لایک", callback_data="chat_like")],
        [InlineKeyboardButton("👤 پروفایل طرف", callback_data="chat_profile")],
    ])

def format_profile(user_id):
    row = db_get(user_id)
    if not row:
        return "پروفایلی ثبت نشده."
    name, age, height, gender, province, city, location, bio, photo_id, rand_c, sel_c, chats, reports, vip_until, vip_auto, stars, points = row
    gender_text = {"male": "👦 پسر", "female": "👧 دختر"}.get(gender, "نامشخص")
    vip_text = "⭐ VIP" if db_is_vip(user_id) else ""
    return (
        f"👤 **پروفایل {vip_text}**\n\n"
        f"📛 اسم: {name or 'ثبت نشده'}\n"
        f"🎂 سن: {age or 'ثبت نشده'}\n"
        f"📏 قد: {height or 'ثبت نشده'}\n"
        f"🚻 جنسیت: {gender_text}\n"
        f"🏙️ استان: {province or 'ثبت نشده'}\n"
        f"🌆 شهر: {city or 'ثبت نشده'}\n"
        f"📍 لوکیشن: {location or 'ثبت نشده'}\n"
        f"📝 بیو: {bio or 'ثبت نشده'}\n"
        f"🏆 امتیاز: {points or 0}\n"
        f"💬 چت موفق: {chats or 0}\n"
        f"🚫 گزارش: {reports or 0}"
    )

async def send_profile(chat_id, user_id, context, show_actions=False):
    row = db_get(user_id)
    text = format_profile(user_id)
    photo_id = row[8] if row else None
    kb = profile_view_kb(user_id) if show_actions and user_id != chat_id else None
    if photo_id:
        await context.bot.send_photo(chat_id=chat_id, photo=photo_id, caption=text, parse_mode="Markdown", reply_markup=kb)
    else:
        await context.bot.send_message(chat_id=chat_id, text=text, parse_mode="Markdown", reply_markup=kb)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    row = db_get(user.id)
    await update.message.reply_text(
        "👋 **سلام! به ربات چت ناشناس خوش اومدی!**\n\n"
        "از منوی پایین استفاده کن:",
        reply_markup=main_reply_kb(), parse_mode="Markdown"
    )
    if not row or not row[0]:
        await update.message.reply_text("⚠️ اول پروفایلت رو کامل کن.\nاسمت رو بفرست:")
        return ASK_NAME
    return ConversationHandler.END

async def ask_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.message.text.strip()
    if len(name) > 30 or is_bad_text(name):
        await update.message.reply_text("اسم نامعتبره! دوباره بفرست:")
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
        await update.message.reply_text("عدد معتبر بین ۱۰ تا ۹۹ بفرست:")
        return ASK_AGE
    temp_data[update.effective_user.id]["age"] = age
    await update.message.reply_text("📏 قدت رو بفرست (سانتی‌متر):")
    return ASK_HEIGHT

async def ask_height(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        height = int(update.message.text.strip())
        if height < 100 or height > 250:
            raise ValueError
    except ValueError:
        await update.message.reply_text("قد معتبر بفرست (۱۰۰ تا ۲۵۰):")
        return ASK_HEIGHT
    temp_data[update.effective_user.id]["height"] = height
    await update.message.reply_text("🚻 جنسیتت رو انتخاب کن:", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("👦 پسر", callback_data="gender_male"), InlineKeyboardButton("👧 دختر", callback_data="gender_female")]]))
    return ASK_PROVINCE

async def ask_province(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.callback_query:
        q = update.callback_query
        await q.answer()
        temp_data[q.from_user.id]["gender"] = q.data.replace("gender_", "")
        await q.edit_message_text("🏙️ استان خود را بفرست:")
        return ASK_PROVINCE
    province = update.message.text.strip()
    if is_bad_text(province):
        await update.message.reply_text("متن نامعتبره! دوباره بفرست:")
        return ASK_PROVINCE
    temp_data[update.effective_user.id]["province"] = province
    await update.message.reply_text("🌆 شهرت رو بفرست:")
    return ASK_CITY

async def ask_city(update: Update, context: ContextTypes.DEFAULT_TYPE):
    city = update.message.text.strip()
    if is_bad_text(city):
        await update.message.reply_text("متن نامعتبره! دوباره بفرست:")
        return ASK_CITY
    temp_data[update.effective_user.id]["city"] = city
    await update.message.reply_text("📍 لوکیشن فعلیت رو بفرست (دکمه 📎 → Location) یا /skip:")
    return ASK_LOCATION

async def ask_location(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if update.message.location:
        loc = f"{update.message.location.latitude},{update.message.location.longitude}"
    else:
        loc = update.message.text.strip() if update.message.text and not update.message.text.startswith("/") else None
    temp_data[uid]["location"] = loc
    await update.message.reply_text("🖼️ عکس پروفایل بفرست (یا /skip):")
    return ASK_PHOTO

async def skip_location(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    temp_data[uid]["location"] = None
    await update.message.reply_text("🖼️ عکس پروفایل بفرست (یا /skip):")
    return ASK_PHOTO

async def ask_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    data = temp_data.get(uid, {})
    data["photo_id"] = update.message.photo[-1].file_id if update.message.photo else None
    await update.message.reply_text("📝 بیو کوتاه بنویس (یا /skip):")
    return ASK_BIO

async def skip_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    temp_data[uid]["photo_id"] = None
    await update.message.reply_text("📝 بیو کوتاه بنویس (یا /skip):")
    return ASK_BIO

async def ask_bio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    data = temp_data.get(uid, {})
    bio = update.message.text.strip() if update.message.text and not update.message.text.startswith("/") else None
    if bio and is_bad_text(bio):
        await update.message.reply_text("متن نامعتبره! دوباره بفرست:")
        return ASK_BIO
    user = update.effective_user
    db_save_profile(uid, user.username, data.get("name"), data.get("age"), data.get("height"),
                    data.get("gender"), data.get("province"), data.get("city"), data.get("location"),
                    bio, data.get("photo_id"))
    temp_data.pop(uid, None)
    await update.message.reply_text("✅ پروفایلت ثبت شد! از منوی پایین استفاده کن:", reply_markup=main_reply_kb())
    return ConversationHandler.END

async def skip_bio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    return await ask_bio(update, context)

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    temp_data.pop(update.effective_user.id, None)
    await update.message.reply_text("لغو شد.", reply_markup=main_reply_kb())
    return ConversationHandler.END

async def profile_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_profile(update.effective_chat.id, update.effective_user.id, context)

async def random_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    row = db_get(uid)
    if not row or not row[0]:
        await update.message.reply_text("⚠️ اول پروفایلت رو کامل کن! /start")
        return
    if uid in partner:
        await update.message.reply_text("❌ الان توی چتی! اول پایان چت.")
        return
    candidates = [u for u in waiting_random if u != uid and not db_is_blocked(uid, u) and not db_is_blocked(u, uid)]
    if candidates:
        p = random.choice(candidates)
        waiting_random.pop(p, None)
        partner[uid] = p
        partner[p] = uid
        db_increment(uid, "random_connections")
        db_increment(p, "random_connections")
        await context.bot.send_message(p, "🎉 پارتنر پیدا شد! شروع کن به چت.", reply_markup=chat_kb())
        await context.bot.send_message(uid, "🎉 پارتنر پیدا شد! شروع کن به چت.", reply_markup=chat_kb())
        await send_profile(uid, p, context, show_actions=True)
        await send_profile(p, uid, context, show_actions=True)
    else:
        waiting_random[uid] = True
        await update.message.reply_text("⏳ در صف انتظار شانسی...")

async def selective_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    row = db_get(uid)
    if not row or not row[0]:
        await update.message.reply_text("⚠️ اول پروفایلت رو کامل کن! /start")
        return
    if not db_is_vip(uid):
        await update.message.reply_text(
            "⚠️ جستجوی انتخابی فقط برای VIP‌هاست!\n"
            "با خرید استارز VIP بگیر یا از جستجوی شانسی استفاده کن.",
            reply_markup=stars_plans_kb()
        )
        return
    contacts = db_get_contacts(uid)
    if not contacts:
        await update.message.reply_text("📭 هنوز مخاطبی ذخیره نکردی. اول از پروفایل‌ها کسی رو ذخیره کن.")
        return
    buttons = []
    for c in contacts[:10]:
        crow = db_get(c)
        cname = crow[0] if crow else f"کاربر {c}"
        buttons.append([InlineKeyboardButton(f"👤 {cname}", callback_data=f"view_{c}")])
    buttons.append([InlineKeyboardButton("🔙 بازگشت", callback_data="menu_back")])
    await update.message.reply_text("🔍 یکی از مخاطبین رو انتخاب کن:", reply_markup=InlineKeyboardMarkup(buttons))

async def direct_msg_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    target = int(query.data.replace("dm_", ""))
    if not db_is_vip(uid):
        await query.edit_message_text("⚠️ دایرکت فقط برای VIP‌هاست! با خرید استارز VIP بگیر.", reply_markup=stars_plans_kb())
        return
    pending_direct[uid] = target
    await query.edit_message_text("💬 پیامت رو بنویس تا برای طرف بفرستم:")

async def view_profile_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    target = int(query.data.replace("view_", ""))
    await send_profile(uid, target, context, show_actions=True)

async def like_profile_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    target = int(query.data.replace("like_", ""))
    db_add_points(target, POINTS_PER_LIKE)
    await query.answer(f"❤️ لایک ثبت شد! {POINTS_PER_LIKE} امتیاز به {target} داده شد.")

async def save_contact_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    target = int(query.data.replace("save_", ""))
    db_add_contact(uid, target)
    await query.answer("💾 در مخاطبین ذخیره شد.")

async def report_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    target = int(query.data.replace("report_", ""))
    db_increment(target, "reports")
    await query.answer("🚫 گزارش ثبت شد.")
    if ADMIN_ID:
        await context.bot.send_message(ADMIN_ID, f"گزارش: {uid} کاربر {target} رو گزارش کرد.")

async def block_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    target = int(query.data.replace("block_", ""))
    db_add_block(uid, target)
    await query.answer("⛔ کاربر بلاک شد.")

async def stop_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid in waiting_random:
        waiting_random.pop(uid, None)
        await update.message.reply_text("از صف خارج شدی.", reply_markup=main_reply_kb())
    elif uid in partner:
        p = partner.pop(uid)
        partner.pop(p, None)
        db_increment(uid, "chats_success")
        db_increment(p, "chats_success")
        vip_up = db_check_vip_auto(uid)
        await context.bot.send_message(p, "❌ طرف مقابل چت رو قطع کرد.", reply_markup=main_reply_kb())
        msg = "❌ چت قطع شد."
        if vip_up:
            msg += "\n🎉 تبریک! VIP رایگان ۶ ماهه فعال شد!"
        await update.message.reply_text(msg, reply_markup=main_reply_kb())
    else:
        await update.message.reply_text("الان توی چتی نیستی.", reply_markup=main_reply_kb())

async def chat_report(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    if uid not in partner:
        return
    p = partner[uid]
    db_add_block(uid, p)
    db_increment(p, "reports")
    partner.pop(uid, None)
    partner.pop(p, None)
    await query.edit_message_text("🚫 کاربر گزارش و بلاک شد.")
    if ADMIN_ID:
        await context.bot.send_message(ADMIN_ID, f"گزارش چت: {uid} کاربر {p} رو گزارش کرد.")

async def chat_like(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    if uid not in partner:
        return
    db_add_points(uid, POINTS_PER_LIKE)
    await query.answer(f"👍 لایک ثبت شد! {POINTS_PER_LIKE} امتیاز گرفتی.")

async def chat_profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    if uid not in partner:
        return
    p = partner[uid]
    await send_profile(uid, p, context, show_actions=True)

async def buy_stars(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "⭐ **خرید استارز (VIP)**\n\n"
        "با خرید VIP می‌تونی جستجوی انتخابی و دایرکت داشته باشی:\n"
        "• ۱ ماهه: ۲ ستاره\n• ۳ ماهه: ۶ ستاره\n• ۶ ماهه: ۱۲ ستاره\n• ۱ ساله: ۲۰ ستاره\n\n"
        "یکی رو انتخاب کن:",
        reply_markup=stars_plans_kb(), parse_mode="Markdown"
    )

async def plan_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    plan = query.data.replace("plan_", "")
    stars, days = STAR_PLANS[plan]
    await context.bot.send_invoice(
        chat_id=uid,
        title=f"VIP {plan}",
        description=f"اشتراک VIP برای {days} روز",
        payload=f"vip_{plan}_{uid}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(f"VIP {plan}", stars)],
    )

async def precheckout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.pre_checkout_query
    if q.invoice_payload.startswith("vip_"):
        await q.answer(ok=True)
    else:
        await q.answer(ok=False, error_message="خطا")

async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    payload = update.message.successful_payment.invoice_payload
    parts = payload.split("_")
    plan = parts[1]
    stars, days = STAR_PLANS[plan]
    until = (datetime.now() + timedelta(days=days)).isoformat()
    db_set_vip(uid, until)
    db_add_stars(uid, stars)
    await update.message.reply_text(
        f"🎉 **VIP {plan} فعال شد!**\nمدت: {days} روز",
        reply_markup=main_reply_kb(), parse_mode="Markdown"
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📜 **راهنما و قوانین**\n\n"
        "1️⃣ این ربات صرفاً جهت آشنایی و چت ناشناس ساخته شده است.\n"
        "2️⃣ رعایت ادب و موازین اخلاقی الزامی است.\n"
        "3️⃣ رعایت ادب و اخلاق یک امتیاز مثبت دارد.\n"
        "4️⃣ هر ۱۰۰ امتیاز شما را جزو افراد VIP می‌کند و دیگر نیازی به خرید ستاره ندارید.\n"
        "5️⃣ افرادی که بالای ۵۰ چت موفق داشته باشند و هیچ گزارشی از آن‌ها ثبت نشده باشد، به مدت ۶ ماه VIP رایگان می‌گیرند.\n"
        "6️⃣ ارسال محتوای مستهجن، سیاسی، لینک، آیدی، شماره کارت و شماره تماس ممنوع است.\n\n"
        "⭐ **VIP:**\n• دسترسی به جستجوی انتخابی\n• دسترسی به دایرکت\n• ۱ ماهه: ۲ ستاره\n• ۳ ماهه: ۶ ستاره\n• ۶ ماهه: ۱۲ ستاره\n• ۱ ساله: ۲۰ ستاره",
        reply_markup=main_reply_kb(), parse_mode="Markdown"
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    if data == "chat_stop":
        await stop_chat(update, context)
    elif data == "chat_report":
        await chat_report(update, context)
    elif data == "chat_like":
        await chat_like(update, context)
    elif data == "chat_profile":
        await chat_profile(update, context)
    elif data.startswith("dm_"):
        await direct_msg_start(update, context)
    elif data.startswith("view_"):
        await view_profile_cb(update, context)
    elif data.startswith("like_"):
        await like_profile_cb(update, context)
    elif data.startswith("save_"):
        await save_contact_cb(update, context)
    elif data.startswith("report_"):
        await report_cb(update, context)
    elif data.startswith("block_"):
        await block_cb(update, context)
    elif data.startswith("plan_"):
        await plan_selected(update, context)
    elif data == "menu_back":
        await query.edit_message_text("منوی اصلی:", reply_markup=main_reply_kb())

async def relay(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid in pending_direct:
        target = pending_direct.pop(uid)
        text = update.message.text or ""
        if is_bad_text(text):
            await update.message.reply_text("⚠️ پیام نامناسب!")
            return
        try:
            await context.bot.send_message(target, f"💬 **دایرکت از طرف یک کاربر:**\n\n{text}")
            await update.message.reply_text("✅ پیامت ارسال شد.")
        except Exception:
            await update.message.reply_text("⚠️ ارسال نشد.")
        return
    if uid in partner:
        p = partner[uid]
        caption = update.message.caption or update.message.text or ""
        if caption and is_bad_text(caption):
            await update.message.reply_text("⚠️ پیام نامناسب!")
            return
        try:
            if update.message.photo:
                await context.bot.send_photo(p, update.message.photo[-1].file_id, caption=update.message.caption or "🖼️ عکس")
            elif update.message.voice:
                await context.bot.send_voice(p, update.message.voice.file_id, caption="🎤 ویس")
            elif update.message.video_note:
                await context.bot.send_video_note(p, update.message.video_note.file_id)
            elif update.message.sticker:
                await context.bot.send_sticker(p, update.message.sticker.file_id)
            elif update.message.text:
                await context.bot.send_message(p, f"💬 {update.message.text}")
        except Exception:
            await update.message.reply_text("⚠️ پیام نرسید.")
    else:
        await update.message.reply_text("از منوی پایین استفاده کن.", reply_markup=main_reply_kb())

def main():
    init_db()
    app = ApplicationBuilder().token(TOKEN).build()
    conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            ASK_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_name)],
            ASK_AGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_age)],
            ASK_HEIGHT: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_height)],
            ASK_PROVINCE: [CallbackQueryHandler(ask_province, pattern="^gender_")],
            ASK_CITY: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_city)],
            ASK_LOCATION: [MessageHandler(filters.LOCATION | filters.TEXT, ask_location), CommandHandler("skip", skip_location)],
            ASK_PHOTO: [MessageHandler(filters.PHOTO, ask_photo), CommandHandler("skip", skip_photo)],
            ASK_BIO: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_bio), CommandHandler("skip", skip_bio)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    app.add_handler(conv)
    app.add_handler(CommandHandler("search", random_search))
    app.add_handler(CommandHandler("stop", stop_chat))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("profile", profile_cmd))
    app.add_handler(MessageHandler(filters.Regex("^🎲 جستجوی شانسی$"), random_search))
    app.add_handler(MessageHandler(filters.Regex("^🔍 جستجو$"), selective_search))
    app.add_handler(MessageHandler(filters.Regex("^👤 پروفایل من$"), profile_cmd))
    app.add_handler(MessageHandler(filters.Regex("^⭐ خرید استارز$"), buy_stars))
    app.add_handler(MessageHandler(filters.Regex("^📜 راهنما$"), help_cmd))
    app.add_handler(MessageHandler(filters.Regex("^🚀 استارت$"), start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(PreCheckoutQueryHandler(precheckout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, relay))
    app.run_polling()

if __name__ == "__main__":
    main()

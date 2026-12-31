import os
import sqlite3
import random
import re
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

# ====== تنظیمات ======
RANDOM_FREE_LIMIT = 999  # اتصال شانسی رایگان
SELECTIVE_FREE_LIMIT = 30  # اتصال انتخابی رایگان
SELECTIVE_PRICE = 5  # ستاره برای هر اتصال انتخابی بعد از ۳۰
VIP_FREE_LIMIT = 50  # VIP: ۵۰ اتصال رایگان
VIP_COIN_PRICE = 2  # VIP: هر ۲۰ اتصال = ۲ سکه
VIP_COIN_BATCH = 20  # تعداد اتصال برای هر بسته VIP
POINTS_PER_VIP = 100  # هر ۱۰۰ امتیاز = VIP رایگان

logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)

(ASK_NAME, ASK_AGE, ASK_GENDER, ASK_PROVINCE, ASK_CITY, ASK_PHOTO, ASK_BIO, ASK_INTERESTS) = range(8)

waiting_random = {}   # user_id -> True (در صف اتصال شانسی)
waiting_selective = {}  # user_id -> True (در صف اتصال انتخابی)
partner = {}          # user_id -> partner_id
temp_data = {}
vip_pending = set()

# ====== فیلتر کلمات مستهجن ======
BAD_WORDS = [
    "سکس", "جنده", "کس", "کیر", "کون", "لخت", "شهوت", "گایید", "لعنت", "خفه شو",
    "sex", "porn", "nude", "naked", "fuck", "shit", "bitch", "ass", "dick",
    "سکسی", "بی ادب", "فحش", "کثافت", "عوضی", "حرومزاده", "ناموس",
    "لاشی", "جاکش", "کسخل", "کثافت", "عن", "گه", "شاش", "ممه",
]

BAD_PATTERNS = [
    r"http[s]?://\S+",  # لینک‌ها
    r"t\.me/\S+",  # لینک تلگرام
]

def is_bad_text(text):
    if not text:
        return False
    text_lower = text.lower()
    for word in BAD_WORDS:
        if word in text_lower:
            return True
    for pattern in BAD_PATTERNS:
        if re.search(pattern, text_lower):
            return True
    return False

# ====== دیتابیس ======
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
            location TEXT,
            bio TEXT,
            photo_id TEXT,
            interests TEXT,
            random_connections INTEGER DEFAULT 0,
            selective_connections INTEGER DEFAULT 0,
            vip_until TEXT,
            points INTEGER DEFAULT 0,
            vip_credits INTEGER DEFAULT 0,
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
    c.execute("""SELECT name, age, gender, province, city, location, bio, photo_id, interests,
                 random_connections, selective_connections, vip_until, points, vip_credits
                 FROM users WHERE user_id=?""", (user_id,))
    row = c.fetchone()
    conn.close()
    return row

def db_save_profile(user_id, username, name, age, gender, province, city, location, bio, photo_id, interests):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        INSERT INTO users (user_id, username, name, age, gender, province, city, location, bio, photo_id, interests, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            username=excluded.username, name=excluded.name, age=excluded.age,
            gender=excluded.gender, province=excluded.province, city=excluded.city,
            location=excluded.location, bio=excluded.bio, photo_id=excluded.photo_id,
            interests=excluded.interests
    """, (user_id, username, name, age, gender, province, city, location, bio, photo_id, interests, datetime.now().isoformat()))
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

def db_get_points(user_id):
    row = db_get(user_id)
    return row[12] if row else 0

def db_set_vip(user_id, until):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET vip_until=? WHERE user_id=?", (until, user_id))
    conn.commit()
    conn.close()

def db_is_vip(user_id):
    row = db_get(user_id)
    if not row or not row[11]:
        return False
    try:
        return datetime.fromisoformat(row[11]) > datetime.now()
    except:
        return False

def db_add_vip_credits(user_id, credits):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET vip_credits = vip_credits + ? WHERE user_id=?", (credits, user_id))
    conn.commit()
    conn.close()

def db_get_vip_credits(user_id):
    row = db_get(user_id)
    return row[13] if row else 0

def db_can_selective(user_id):
    if db_is_vip(user_id):
        return True
    row = db_get(user_id)
    if not row:
        return False
    return (row[10] or 0) < SELECTIVE_FREE_LIMIT or db_get_points(user_id) >= SELECTIVE_PRICE

def db_can_random(user_id):
    if db_is_vip(user_id):
        return True
    return True  # شانسی همیشه رایگان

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

def db_check_vip_upgrade(user_id):
    """اگر کاربر ۱۰۰ امتیاز داره، VIP رایگان فعال کن"""
    points = db_get_points(user_id)
    if points >= POINTS_PER_VIP and not db_is_vip(user_id):
        until = (datetime.now() + timedelta(days=30)).isoformat()
        db_set_vip(user_id, until)
        db_add_points(user_id, -POINTS_PER_VIP)
        return True
    return False

# ====== کیبوردها ======
def dashboard_menu():
    keyboard = [
        [InlineKeyboardButton("📜 راهنما و قوانین", callback_data="menu_help")],
        [InlineKeyboardButton("🎲 اتصال شانسی (رایگان)", callback_data="random_search")],
        [InlineKeyboardButton("🎯 اتصال انتخابی (۳۰ رایگان)", callback_data="selective_search")],
        [InlineKeyboardButton("👤 پروفایل من", callback_data="menu_profile")],
        [InlineKeyboardButton("⭐ VIP", callback_data="menu_vip")],
    ]
    return InlineKeyboardMarkup(keyboard)

def profile_menu():
    keyboard = [
        [InlineKeyboardButton("✏️ تغییر اسم", callback_data="edit_name")],
        [InlineKeyboardButton("🎂 تغییر سن", callback_data="edit_age")],
        [InlineKeyboardButton("🚻 تغییر جنسیت", callback_data="edit_gender")],
        [InlineKeyboardButton("🏙️ تغییر استان", callback_data="edit_province")],
        [InlineKeyboardButton("🌆 تغییر شهر", callback_data="edit_city")],
        [InlineKeyboardButton("📍 تغییر لوکیشن", callback_data="edit_location")],
        [InlineKeyboardButton("📝 تغییر بیو", callback_data="edit_bio")],
        [InlineKeyboardButton("💡 تغییر علایق", callback_data="edit_interests")],
        [InlineKeyboardButton("🖼️ تغییر عکس", callback_data="edit_photo")],
        [InlineKeyboardButton("🔙 بازگشت به داشبورد", callback_data="menu_back")],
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
        [InlineKeyboardButton("👍 لایک", callback_data="chat_like")],
    ]
    return InlineKeyboardMarkup(keyboard)

def vip_menu():
    keyboard = [
        [InlineKeyboardButton(f"⭐ خرید ۲ سکه ({VIP_COIN_PRICE} Stars)", callback_data="buy_coins")],
        [InlineKeyboardButton("🔙 بازگشت", callback_data="menu_back")],
    ]
    return InlineKeyboardMarkup(keyboard)

# ====== نمایش پروفایل ======
def profile_text(user_id):
    row = db_get(user_id)
    if not row:
        return "پروفایلی ثبت نشده."
    name, age, gender, province, city, location, bio, photo_id, interests, rand_c, sel_c, vip_until, points, vip_credits = row
    gender_text = {"male": "👦 پسر", "female": "👧 دختر"}.get(gender, "نامشخص")
    vip_text = "✅ فعال" if db_is_vip(user_id) else "❌ غیرفعال"
    return (
        f"👤 **پروفایل شما**\n\n"
        f"📛 اسم: {name or 'ثبت نشده'}\n"
        f"🎂 سن: {age or 'ثبت نشده'}\n"
        f"🚻 جنسیت: {gender_text}\n"
        f"🏙️ استان: {province or 'ثبت نشده'}\n"
        f"🌆 شهر: {city or 'ثبت نشده'}\n"
        f"📍 لوکیشن: {location or 'ثبت نشده'}\n"
        f"📝 بیو: {bio or 'ثبت نشده'}\n"
        f"💡 علایق: {interests or 'ثبت نشده'}\n"
        f"⭐ VIP: {vip_text}\n"
        f"🏆 امتیاز: {points}\n"
        f"🪙 سکه VIP: {vip_credits}\n"
        f"🎲 اتصال شانسی: {rand_c}\n"
        f"🎯 اتصال انتخابی: {sel_c}/{SELECTIVE_FREE_LIMIT}\n"
    )

async def show_profile_message(update, user_id, context):
    row = db_get(user_id)
    text = profile_text(user_id)
    photo_id = row[7] if row else None
    if photo_id:
        await update.effective_message.reply_photo(photo=photo_id, caption=text, parse_mode="Markdown", reply_markup=profile_menu())
    else:
        await update.effective_message.reply_text(text, parse_mode="Markdown", reply_markup=profile_menu())

# ====== شروع و داشبورد ======
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    row = db_get(user.id)
    welcome = (
        "👋 **سلام! به ربات چت ناشناس خوش اومدی!**\n\n"
        "🎯 اینجا می‌تونی با افراد جدید آشنا بشی و چت کنی.\n"
        "🎲 اتصال شانسی: رایگان\n"
        "🎯 اتصال انتخابی: ۳۰ اتصال اول رایگان، بعد ۵ ستاره\n"
        "⭐ VIP: ۵۰ اتصال رایگان + ۲ سکه هر ۲۰ اتصال\n"
        "🏆 هر ۱۰۰ امتیاز = VIP رایگان!\n\n"
        "👇 از داشبورد زیر انتخاب کن:"
    )
    await update.message.reply_text(welcome, reply_markup=dashboard_menu(), parse_mode="Markdown")
    if not row or not row[0]:
        await update.message.reply_text(
            "⚠️ برای استفاده از ربات، اول پروفایلت رو کامل کن.\nاسمت رو بفرست:"
        )
        return ASK_NAME
    return ConversationHandler.END

async def menu_back(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        "🏠 **داشبورد اصلی**\n\nاز منوی زیر انتخاب کن:",
        reply_markup=dashboard_menu(),
        parse_mode="Markdown"
    )

# ====== گفتگوی تکمیل پروفایل ======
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
        await update.message.reply_text("لطفاً عدد معتبر بین ۱۰ تا ۹۹ بفرست:")
        return ASK_AGE
    temp_data[update.effective_user.id]["age"] = age
    await update.message.reply_text("🚻 جنسیتت رو انتخاب کن:", reply_markup=gender_menu())
    return ASK_GENDER

async def ask_gender(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    temp_data[uid]["gender"] = query.data.replace("gender_", "")
    await query.edit_message_text("🏙️ استان خود را بفرست:")
    return ASK_PROVINCE

async def ask_province(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
    await update.message.reply_text("📍 لوکیشن یا آدرس کوتاه (یا /skip):")
    return ASK_PHOTO  # موقتاً تا لوکیشن رو از متن بگیریم

async def ask_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    data = temp_data.get(uid, {})
    if update.message.photo:
        data["photo_id"] = update.message.photo[-1].file_id
    else:
        data["location"] = update.message.text.strip() if update.message.text else None
        data["photo_id"] = None
    await update.message.reply_text("🖼️ حالا یه عکس پروفایل بفرست (یا /skip):")
    return ASK_BIO

async def ask_bio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    data = temp_data.get(uid, {})
    bio = update.message.text.strip() if update.message.text and not update.message.text.startswith("/") else None
    if bio and is_bad_text(bio):
        await update.message.reply_text("متن نامعتبره! دوباره بفرست:")
        return ASK_BIO
    data["bio"] = bio
    await update.message.reply_text("💡 علایقت رو بنویس (با کاما جدا کن، یا /skip):")
    return ASK_INTERESTS

async def ask_interests(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    data = temp_data.get(uid, {})
    interests = update.message.text.strip() if update.message.text and not update.message.text.startswith("/") else None
    if interests and is_bad_text(interests):
        await update.message.reply_text("متن نامعتبره! دوباره بفرست:")
        return ASK_INTERESTS
    data["interests"] = interests
    user = update.effective_user
    db_save_profile(uid, user.username, data.get("name"), data.get("age"), data.get("gender"),
                    data.get("province"), data.get("city"), data.get("location"), data.get("bio"),
                    data.get("photo_id"), interests)
    temp_data.pop(uid, None)
    await update.message.reply_text("✅ پروفایلت ثبت شد! از داشبورد استفاده کن:", reply_markup=dashboard_menu())
    return ConversationHandler.END

async def skip_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    temp_data[uid]["photo_id"] = None
    await update.message.reply_text("📝 یه بیو کوتاه بنویس (یا /skip):")
    return ASK_BIO

async def skip_bio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    temp_data[uid]["bio"] = None
    await update.message.reply_text("💡 علایقت رو بنویس (یا /skip):")
    return ASK_INTERESTS

async def skip_interests(update: Update, context: ContextTypes.DEFAULT_TYPE):
    return await ask_interests(update, context)

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    temp_data.pop(update.effective_user.id, None)
    await update.message.reply_text("لغو شد.", reply_markup=dashboard_menu())
    return ConversationHandler.END

# ====== جستجو ======
async def random_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    row = db_get(uid)
    if not row or not row[0]:
        await update.effective_message.reply_text("⚠️ اول پروفایلت رو کامل کن! /start رو بزن.")
        return
    if uid in partner:
        await update.effective_message.reply_text("❌ الان توی چتی! اول /stop بزن.")
        return
    if uid in waiting_random or uid in waiting_selective:
        await update.effective_message.reply_text("⏳ در صف انتظاری...")
        return
    candidates = [u for u in waiting_random if u != uid and not db_is_blocked(uid, u) and not db_is_blocked(u, uid)]
    if candidates:
        p = random.choice(candidates)
        waiting_random.pop(p, None)
        partner[uid] = p
        partner[p] = uid
        db_increment(uid, "random_connections")
        db_increment(p, "random_connections")
        await context.bot.send_message(p, "🎉 پارتنر پیدا شد! شروع کن به چت.", reply_markup=chat_menu())
        await context.bot.send_message(uid, "🎉 پارتنر پیدا شد! شروع کن به چت.", reply_markup=chat_menu())
    else:
        waiting_random[uid] = True
        await update.effective_message.reply_text("⏳ در صف اتصال شانسی... به محض پیدا شدن پارتنر خبرت می‌کنم.")

async def selective_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    row = db_get(uid)
    if not row or not row[0]:
        await update.effective_message.reply_text("⚠️ اول پروفایلت رو کامل کن! /start رو بزن.")
        return
    if uid in partner:
        await update.effective_message.reply_text("❌ الان توی چتی! اول /stop بزن.")
        return
    if uid in waiting_random or uid in waiting_selective:
        await update.effective_message.reply_text("⏳ در صف انتظاری...")
        return

    can_selective = db_can_selective(uid)
    if not can_selective:
        await update.effective_message.reply_text(
            f"⚠️ محدودیت اتصال انتخابی ({SELECTIVE_FREE_LIMIT}) تموم شده!\n"
            f"برای ادامه باید {SELECTIVE_PRICE} ستاره پرداخت کنی یا VIP بخری:",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton(f"⭐ پرداخت {SELECTIVE_PRICE} ستاره", callback_data="pay_selective")],
                [InlineKeyboardButton("⭐ خرید VIP", callback_data="menu_vip")],
            ])
        )
        return

    candidates = [u for u in waiting_selective if u != uid and not db_is_blocked(uid, u) and not db_is_blocked(u, uid)]
    if candidates:
        # نمایش لیست کاندیدها
        buttons = []
        for c in candidates[:10]:
            crow = db_get(c)
            cname = crow[0] if crow else f"کاربر {c}"
            cage = crow[1] if crow else "?"
            ccity = crow[4] if crow else "?"
            buttons.append([InlineKeyboardButton(f"{cname} ({cage} ساله، {ccity})", callback_data=f"pick_{c}")])
        buttons.append([InlineKeyboardButton("🔙 بازگشت", callback_data="menu_back")])
        await update.effective_message.reply_text(
            "🎯 یکی از کاربران زیر رو انتخاب کن:",
            reply_markup=InlineKeyboardMarkup(buttons)
        )
    else:
        waiting_selective[uid] = True
        await update.effective_message.reply_text("⏳ در صف اتصال انتخابی... به محض پیدا شدن کاندید خبرت می‌کنم.")

async def pick_partner(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    target = int(query.data.replace("pick_", ""))
    if target in waiting_selective and uid not in partner and target not in partner:
        waiting_selective.pop(target, None)
        partner[uid] = target
        partner[target] = uid
        db_increment(uid, "selective_connections")
        db_increment(target, "selective_connections")
        if not db_is_vip(uid) and db_get_points(uid) < SELECTIVE_PRICE:
            db_add_points(uid, -SELECTIVE_PRICE)
        await query.edit_message_text("🎉 پارتنر انتخاب شد! شروع کن به چت.", reply_markup=chat_menu())
        await context.bot.send_message(target, f"🎉 {uid} تو رو انتخاب کرد! شروع کن به چت.", reply_markup=chat_menu())
    else:
        await query.edit_message_text("❌ کاربر دیگه در دسترس نیست.")

async def stop_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid in waiting_random:
        waiting_random.pop(uid, None)
        await update.effective_message.reply_text("از صف خارج شدی.", reply_markup=dashboard_menu())
    elif uid in waiting_selective:
        waiting_selective.pop(uid, None)
        await update.effective_message.reply_text("از صف خارج شدی.", reply_markup=dashboard_menu())
    elif uid in partner:
        p = partner.pop(uid)
        partner.pop(p, None)
        await context.bot.send_message(p, "❌ طرف مقابل چت رو قطع کرد.", reply_markup=dashboard_menu())
        await update.effective_message.reply_text("❌ چت قطع شد.", reply_markup=dashboard_menu())
    else:
        await update.effective_message.reply_text("الان توی چتی نیستی.", reply_markup=dashboard_menu())

async def report_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in partner:
        await update.effective_message.reply_text("الان توی چتی که گزارش بدی.")
        return
    p = partner[uid]
    db_add_block(uid, p)
    partner.pop(uid, None)
    partner.pop(p, None)
    await update.effective_message.reply_text("🚫 کاربر گزارش و بلاک شد. چت قطع شد.", reply_markup=dashboard_menu())
    if ADMIN_ID:
        await context.bot.send_message(ADMIN_ID, f"گزارش جدید: {uid} کاربر {p} رو گزارش کرد.")

async def like_partner(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in partner:
        return
    db_add_points(uid, 5)
    upgraded = db_check_vip_upgrade(uid)
    msg = "👍 لایک ثبت شد! ۵ امتیاز گرفتی."
    if upgraded:
        msg += "\n🎉 تبریک! با ۱۰۰ امتیاز، VIP رایگان فعال شد!"
    await update.effective_message.reply_text(msg)

# ====== VIP ======
async def buy_vip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    await query.edit_message_text(
        f"⭐ **VIP**\n\n"
        f"مزایای VIP:\n"
        f"• {VIP_FREE_LIMIT} اتصال رایگان\n"
        f"• بعد از آن هر {VIP_COIN_BATCH} اتصال = {VIP_COIN_PRICE} سکه\n"
        f"• دسترسی نامحدود به اتصال انتخابی\n\n"
        f"قیمت هر بسته سکه: {VIP_COIN_PRICE} Stars",
        reply_markup=vip_menu(),
        parse_mode="Markdown"
    )

async def buy_coins(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    await context.bot.send_invoice(
        chat_id=uid,
        title=f"{VIP_COIN_PRICE} سکه VIP",
        description=f"با خرید این بسته، {VIP_COIN_BATCH} اتصال VIP اضافه می‌شه",
        payload=f"coins_{uid}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(f"{VIP_COIN_PRICE} سکه", VIP_COIN_PRICE)],
    )

async def pay_selective(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    await context.bot.send_invoice(
        chat_id=uid,
        title=f"اتصال انتخابی",
        description=f"پرداخت {SELECTIVE_PRICE} ستاره برای یک اتصال انتخابی",
        payload=f"selective_{uid}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice("اتصال انتخابی", SELECTIVE_PRICE)],
    )

async def precheckout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.pre_checkout_query
    payload = query.invoice_payload
    if payload.startswith("coins_") or payload.startswith("selective_"):
        await query.answer(ok=True)
    else:
        await query.answer(ok=False, error_message="خطا در پرداخت")

async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    payload = update.message.successful_payment.invoice_payload
    if payload.startswith("coins_"):
        db_add_vip_credits(uid, VIP_COIN_BATCH)
        await update.message.reply_text(
            f"🎉 **{VIP_COIN_BATCH} اتصال VIP اضافه شد!**",
            reply_markup=dashboard_menu(), parse_mode="Markdown"
        )
    elif payload.startswith("selective_"):
        db_increment(uid, "selective_connections")
        await update.message.reply_text(
            "🎉 **اتصال انتخابی فعال شد!**",
            reply_markup=dashboard_menu(), parse_mode="Markdown"
        )

# ====== هندلر دکمه‌ها ======
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    data = query.data

    if data == "menu_help":
        await query.edit_message_text(
            "📜 **راهنما و قوانین**\n\n"
            "1️⃣ این ربات صرفاً جهت آشنایی و چت ناشناس ساخته شده است.\n"
            "2️⃣ رعایت ادب و موازین اخلاقی الزامی است.\n"
            "3️⃣ رعایت ادب و اخلاق یک امتیاز مثبت دارد.\n"
            "4️⃣ هر ۱۰۰ امتیاز شما را جزو افراد VIP می‌کند و دیگر نیازی به خرید ستاره ندارید.\n"
            "5️⃣ ارسال محتوای مستهجن یا غیراخلاقی باعث مسدود شدن حساب می‌شود.\n\n"
            "🏆 **سیستم امتیاز:**\n"
            "• هر لایک به پارتنر: ۵ امتیاز\n"
            "• هر ۱۰۰ امتیاز: VIP رایگان\n\n"
            "⭐ **VIP:**\n"
            f"• {VIP_FREE_LIMIT} اتصال رایگان\n"
            f"• بعد از آن هر {VIP_COIN_BATCH} اتصال = {VIP_COIN_PRICE} سکه",
            reply_markup=dashboard_menu(), parse_mode="Markdown"
        )
    elif data == "menu_profile":
        await show_profile_message(query, uid, context)
    elif data == "menu_vip":
        await buy_vip(update, context

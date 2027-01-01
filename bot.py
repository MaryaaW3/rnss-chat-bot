import os
import sqlite3
import random
import re
import logging
from datetime import datetime, timedelta
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice,
    ReplyKeyboardMarkup, KeyboardButton
)
from telegram.ext import (
    ApplicationBuilder, CommandHandler, MessageHandler,
    CallbackQueryHandler, ConversationHandler, PreCheckoutQueryHandler,
    filters, ContextTypes
)

TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))
DB_PATH = "bot_data.db"

DEFAULT_MALE_URL = "https://cdn-icons-png.flaticon.com/512/4140/4140048.png"
DEFAULT_FEMALE_URL = "https://cdn-icons-png.flaticon.com/512/4140/4140047.png"

VIP_AUTO_CHATS = 50
VIP_DURATION_DAYS = 180
STAR_PLANS = {"1m": (2, 30), "3m": (6, 90), "6m": (12, 180), "12m": (20, 365)}
POINTS_PER_LIKE = 5
COINS_PER_INVITE = 5
COINS_PER_10_CHATS = 1

logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)

(ASK_NAME, ASK_AGE, ASK_HEIGHT, ASK_GENDER, ASK_CITY, ASK_PHOTO, ASK_BIO) = range(7)

waiting_random = {}
partner = {}
temp_data = {}
pending_direct = {}
editing = {}
game_active = {}

BAD_WORDS = ["سکس","جنده","کس","کیر","کون","لخت","شهوت","گایید","sex","porn","nude","naked","fuck","shit","bitch","ass","dick","سکسی","فحش","کثافت","عوضی","حرومزاده","لاشی","جاکش","کسخل","گه","شاش","مادرت","خواهرت","ناموست","ننت"]
BAD_POLITICAL = ["سیاسی","انتخابات","رئیس جمهور","دولت","کابینه","مجلس","تحریم","انقلاب","شورش","ترور"]
BAD_PATTERNS = [r"http[s]?://", r"t\.me/", r"@\w+", r"\b\d{16}\b", r"\b09\d{9}\b", r"\b\d{10,}\b"]

TRUTH_QUESTIONS = ["آخرین بار از چه چیزی خیلی خندیدی؟","بزرگ‌ترین آرزوی زندگیت چیه؟","بهترین خاطره دوران کودکی‌ت چیه؟","اگه یه توانایی خارق‌العاده داشتی چی انتخاب می‌کردی؟","بدترین غذایی که خوردی چی بوده؟","چه چیزی بیشتر از همه خوشحالت می‌کنه؟","آخرین فیلمی که دیدی چی بود؟","دوست داری کجا سفر کنی؟","چه کتابی خوندی که دوستش داشتی؟","بهترین دوستت رو چطور توصیف می‌کنی؟","اگه یه روز کامل وقت آزاد داشتی چیکار می‌کردی؟","چه مهارتی داری که کمتر کسی می‌دونه؟","آخرین بار چه کاری کردی که به خودت افتخار کردی؟","چه چیزی یاد گرفتی که زندگیت رو عوض کرد؟","دوست داری در آینده چه شغلی داشته باشی؟","چه حیوانی رو بیشتر دوست داری؟","آخرین بار کی به کسی کمک کردی؟","چه چیزی همیشه دوست داشتی امتحان کنی؟","بهترین هدیه‌ای که گرفتی چی بود؟","چه آهنگی همیشه حالت رو خوب می‌کنه؟","اگه یه قانون جدید بذاری چی می‌ذاری؟","دوست داری چه زبان جدیدی یاد بگیری؟","چه فصلی رو بیشتر دوست داری؟","آخرین چیزی که خوردی خوشمزه بود؟","مهم‌ترین ویژگی یه دوست خوب چیه؟","چه چیزی باعث می‌شه از کسی خوشت بیاد؟","دوست داری چه غذایی رو یاد بگیری؟","آخرین بار کی رفتی طبیعت؟","چه ورزشی دوست داری؟","اگه نامرئی می‌شدی چیکار می‌کردی؟","چه سریالی چند بار دیدی؟","دوست داری کدوم شهر دنیا رو ببینی؟","چه چیزی بهت انرژی می‌ده؟","آخرین بار کی از ته دل خندیدی؟","چه عادتی داری که می‌خوای ترکش کنی؟","بهترین نصیحتی که شنیدی چی بود؟","اگه زمان متوقف می‌شد چه لحظه‌ای؟","چه چیزی دوستش داری ولی کمتر بهش می‌رسی؟","دوست داری چه هنری یاد بگیری؟","آخرین چیزی که خریدی خوشحالت کرد؟","چه چیزی صبح‌ها بهت انرژی می‌ده؟","اگه یه آرزو داشتی چی بود؟","دوست داری چه اختراعی وجود داشت؟","بهترین خاطره مدرسه‌ت چی بود؟","چه چیزی درباره خودت دوست داری بقیه بدونن؟","با کدوم شخصیت داستانی دوست می‌شدی؟","آخرین بار چی جدید یاد گرفتی؟","چه چیزی تو رو می‌خندونه؟","دوست داری چه غذایی با دوستات بخوری؟","اگه یه روز بدون گوشی بودی چیکار می‌کردی؟"]

DARE_TASKS = ["یه شعر کوتاه درباره دوستی بگو.","بهترین ایموجی که حالت رو نشون می‌ده بفرست.","اسم ۵ تا از بهترین دوستات رو بگو.","یه جمله انگیزشی بگو.","صدای یه حیوان رو تقلید کن و ویس بفرست.","یه آهنگ بخون و ویس بفرست.","سه چیز که امروز بابتشون شکرگزاری بگو.","یه خاطره خنده‌دار از مدرسه تعریف کن.","بهترین صفت یه دوست خوب رو بگو.","یه جمله قشنگ درباره زندگی بنویس.","یه هدف کوچیک برای امروزت بگو.","آخرین چیزی که خوردی رو توصیف کن.","یه رنگ که دوست داری رو بگو.","یه آرزوی قشنگ برای دوستت بکن.","یه کتاب یا فیلم پیشنهاد بده.","یه چیز که دوست داری یاد بگیری رو بگو.","یه جمله که همیشه به خودت می‌گی رو بگو.","یه عکس از پنجره‌ت بفرست.","سه صفت خوب خودت رو بگو.","یه چیزی که باعث افتخارت شده رو بگو.","یه شعر کوتاه از حافظ بخون.","یه جک کوتاه تعریف کن.","یه چیزی که این هفته یاد گرفتی رو بگو.","یه آهنگ که دوست داری رو اسم ببر.","یه هدیه که دوست داری به کسی بدی رو بگو.","یه خاطره قشنگ از سفرت تعریف کن.","یه حیوان که شبیه خودت می‌دونی رو بگو.","یه چیز که دوست داری تجربه کنی رو بگو.","یه خوراکی که عاشقشی رو بگو.","یه کتاب که خوندی و دوستش داشتی رو معرفی کن.","یه خاطره از دوست قدیمی تعریف کن.","یه جمله قشنگ که از کسی یاد گرفتی رو بگو.","یه آهنگ که حالت رو خوب می‌کنه رو بگو.","یه چیزی که دوست داری تغییرش بدی رو بگو.","یه چیز که باعث خنده‌ات می‌شه رو بگو.","یه جمله که دوست داری بشنوی رو بگو.","یه چیزی که بهت انگیزه می‌ده رو بگو.","یه خاطره از اولین روز مدرسه‌ت تعریف کن.","یه چیزی که ازش خوشت میاد رو بگو.","یه آرزوی قشنگ برای خودت بکن.","یه چیزی که باعث می‌شه بخندی رو بگو.","یه جمله که به خودت می‌گی رو بگو.","یه چیزی که دوست داری یاد بگیری رو بگو.","یه آهنگ که این روزها گوش می‌دی رو بگو.","یه فیلم که دوست داری رو معرفی کن.","یه چیزی که امروز یاد گرفتی رو بگو.","یه دوست که خیلی دوستش داری رو اسم ببر.","یه چیزی که بهت آرامش می‌ده رو بگو.","یه چالش کوچیک برای امروزت بگو.","یه جمله قشنگ برای دوستت بنویس."]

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
        gender TEXT, city TEXT, location TEXT, bio TEXT, photo_id TEXT,
        random_connections INTEGER DEFAULT 0, selective_connections INTEGER DEFAULT 0,
        chats_success INTEGER DEFAULT 0, reports INTEGER DEFAULT 0,
        vip_until TEXT, vip_auto INTEGER DEFAULT 0, stars INTEGER DEFAULT 0,
        points INTEGER DEFAULT 0, likes INTEGER DEFAULT 0, coins INTEGER DEFAULT 0,
        invited_by INTEGER DEFAULT 0, created_at TEXT, personal_id TEXT)""")
    c.execute("CREATE TABLE IF NOT EXISTS blocks (user_id INTEGER, blocked_id INTEGER)")
    c.execute("CREATE TABLE IF NOT EXISTS contacts (user_id INTEGER, contact_id INTEGER)")
    conn.commit()
    conn.close()

def db_generate_personal_id(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT personal_id FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    if row and row[0]:
        conn.close()
        return row[0]
    pid = f"user_{random.randint(100000, 999999)}"
    c.execute("UPDATE users SET personal_id=? WHERE user_id=?", (pid, user_id))
    conn.commit()
    conn.close()
    return pid

def db_get(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""SELECT name, age, height, gender, city, location, bio, photo_id,
                 random_connections, selective_connections, chats_success, reports,
                 vip_until, vip_auto, stars, points, likes, coins, invited_by, personal_id
                 FROM users WHERE user_id=?""", (user_id,))
    row = c.fetchone()
    conn.close()
    return row

def db_save_profile(user_id, username, name, age, height, gender, city, location, bio, photo_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""INSERT INTO users (user_id, username, name, age, height, gender, city, location, bio, photo_id, created_at, personal_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, name=excluded.name, age=excluded.age,
        height=excluded.height, gender=excluded.gender, city=excluded.city,
        location=excluded.location, bio=excluded.bio, photo_id=excluded.photo_id""",
        (user_id, username, name, age, height, gender, city, location, bio, photo_id, datetime.now().isoformat(), f"user_{random.randint(100000, 999999)}"))
    conn.commit()
    conn.close()

def db_update_field(user_id, field, value):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(f"UPDATE users SET {field}=? WHERE user_id=?", (value, user_id))
    conn.commit()
    conn.close()

def db_increment(user_id, field, amount=1):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(f"UPDATE users SET {field} = {field} + ? WHERE user_id=?", (amount, user_id))
    conn.commit()
    conn.close()

def db_add_points(user_id, points):
    db_increment(user_id, "points", points)

def db_add_coins(user_id, coins):
    db_increment(user_id, "coins", coins)

def db_is_vip(user_id):
    row = db_get(user_id)
    if not row or not row[12]:
        return False
    try:
        return datetime.fromisoformat(row[12]) > datetime.now()
    except:
        return False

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

def db_get_users_by_gender(gender):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT user_id, name, age, city, personal_id FROM users WHERE gender=? AND name IS NOT NULL AND name != '' LIMIT 50", (gender,))
    rows = c.fetchall()
    conn.close()
    return rows

def db_check_vip_auto(user_id):
    row = db_get(user_id)
    if not row:
        return False
    chats = row[10] or 0
    reports = row[11] or 0
    if chats >= VIP_AUTO_CHATS and reports == 0 and not db_is_vip(user_id):
        until = (datetime.now() + timedelta(days=VIP_DURATION_DAYS)).isoformat()
        db_update_field(user_id, "vip_until", until)
        db_update_field(user_id, "vip_auto", 1)
        return True
    return False

def main_reply_kb():
    return ReplyKeyboardMarkup([
        [KeyboardButton("🟢 وصل شدن به ناشناس"), KeyboardButton("🔍 جستجوی کاربران")],
        [KeyboardButton("👧 لیست دختران"), KeyboardButton("👦 لیست پسران")],
        [KeyboardButton("👤 پروفایل من"), KeyboardButton("🪙 خرید استارز")],
        [KeyboardButton("📜 راهنما"), KeyboardButton("🚀 استارت")],
        [KeyboardButton("📍 ارسال موقعیت", request_location=True)],
    ], resize_keyboard=True)

def profile_self_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📝 تکمیل / ویرایش پروفایل", callback_data="complete_profile")],
        [InlineKeyboardButton("👥 مخاطبین من", callback_data="my_contacts")],
        [InlineKeyboardButton("✏️ تغییر اسم", callback_data="edit_name"), InlineKeyboardButton("🎂 تغییر سن", callback_data="edit_age")],
        [InlineKeyboardButton("📏 تغییر قد", callback_data="edit_height"), InlineKeyboardButton("🚻 تغییر جنسیت", callback_data="edit_gender")],
        [InlineKeyboardButton("🌆 تغییر شهر", callback_data="edit_city"), InlineKeyboardButton("🖼️ تغییر عکس", callback_data="edit_photo")],
        [InlineKeyboardButton("📝 تغییر بیو", callback_data="edit_bio"), InlineKeyboardButton("🪙 سکه‌ها", callback_data="my_coins")],
        [InlineKeyboardButton("🔙 بازگشت", callback_data="menu_back")],
    ])

def profile_view_kb(target_id):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💬 درخواست چت", callback_data=f"chatreq_{target_id}")],
        [InlineKeyboardButton("💬 دایرکت", callback_data=f"dm_{target_id}"), InlineKeyboardButton("❤️ لایک", callback_data=f"like_{target_id}")],
        [InlineKeyboardButton("💾 ذخیره", callback_data=f"save_{target_id}"), InlineKeyboardButton("🚫 گزارش", callback_data=f"report_{target_id}")],
        [InlineKeyboardButton("⛔ بلاک", callback_data=f"block_{target_id}")],
        [InlineKeyboardButton("🔙 بازگشت", callback_data="menu_back")],
    ])

def chat_request_kb(requester_id):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ تایید و شروع چت", callback_data=f"chataccept_{requester_id}")],
        [InlineKeyboardButton("❌ رد درخواست", callback_data=f"chatreject_{requester_id}")],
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
        [InlineKeyboardButton("🎮 درخواست بازی جرأت یا حقیقت", callback_data="game_request")],
        [InlineKeyboardButton("❌ پایان چت", callback_data="chat_stop"), InlineKeyboardButton("🚫 گزارش", callback_data="chat_report")],
        [InlineKeyboardButton("👍 لایک", callback_data="chat_like"), InlineKeyboardButton("👤 پروفایل طرف", callback_data="chat_profile")],
    ])

def game_request_kb(requester_id):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ تایید بازی", callback_data=f"game_accept_{requester_id}")],
        [InlineKeyboardButton("❌ رد درخواست", callback_data=f"game_reject_{requester_id}")],
    ])

def game_play_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💬 حقیقت", callback_data="game_truth"), InlineKeyboardButton("🔥 جرأت", callback_data="game_dare")],
        [InlineKeyboardButton("📤 ارسال پرسش به طرف", callback_data="game_send_q")],
        [InlineKeyboardButton("⏹️ توقف بازی", callback_data="game_stop")],
    ])

def game_answer_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ تایید جواب", callback_data="game_accept_ans")],
        [InlineKeyboardButton("❌ رد جواب", callback_data="game_reject_ans")],
        [InlineKeyboardButton("📤 پرسش بعدی", callback_data="game_next")],
        [InlineKeyboardButton("⏹️ توقف بازی", callback_data="game_stop")],
    ])

def gender_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("👦 پسر", callback_data="gender_male"), InlineKeyboardButton("👧 دختر", callback_data="gender_female")],
    ])

def dm_reply_kb(from_id):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💬 ارسال پاسخ", callback_data=f"dmreply_{from_id}")],
        [InlineKeyboardButton("👁️ مشاهده پیام", callback_data=f"dmview_{from_id}")],
    ])

def format_profile(user_id, is_self=False):
    row = db_get(user_id)
    if not row:
        return "👤 **پروفایل**\n\nهنوز هیچ اطلاعاتی ثبت نشده."
    name, age, height, gender, city, location, bio, photo_id, rand_c, sel_c, chats, reports, vip_until, vip_auto, stars, points, likes, coins, invited_by, personal_id = row
    gender_text = {"male": "👦 پسر", "female": "👧 دختر"}.get(gender, "نامشخص")
    vip_text = "⭐ VIP" if db_is_vip(user_id) else ""
    if is_self:
        location_text = "ثبت شده ✅" if location else "ثبت نشده ❌"
    else:
        location_text = "مخفی 🔒 (فقط شهر قابل مشاهده است)" if location else "ثبت نشده"
    return (
        f"👤 **پروفایل {vip_text}**\n\n"
        f"🆔 آیدی: {personal_id or 'ثبت نشده'}\n"
        f"📛 اسم: {name or 'ثبت نشده'}\n🎂 سن: {age or 'ثبت نشده'}\n"
        f"📏 قد: {height or 'ثبت نشده'}\n🚻 جنسیت: {gender_text}\n"
        f"🌆 شهر: {city or 'ثبت نشده'}\n"
        f"📍 لوکیشن: {location_text}\n📝 بیو: {bio or 'ثبت نشده'}\n"
        f"❤️ لایک‌ها: {likes or 0}\n🏆 امتیاز: {points or 0}\n"
        f"🪙 سکه: {coins or 0}\n💬 چت موفق: {chats or 0}\n🚫 گزارش: {reports or 0}"
    )

async def send_profile(chat_id, user_id, context, show_actions=False, is_self=False):
    row = db_get(user_id)
    text = format_profile(user_id, is_self=is_self)
    photo_id = row[7] if row else None
    gender = row[3] if row else None
    if is_self:
        kb = profile_self_kb()
    elif show_actions:
        kb = profile_view_kb(user_id)
    else:
        kb = None
    if photo_id:
        await context.bot.send_photo(chat_id=chat_id, photo=photo_id, caption=text, parse_mode="Markdown", reply_markup=kb, protect_content=True)
    else:
        if gender == "male":
            url = DEFAULT_MALE_URL
        elif gender == "female":
            url = DEFAULT_FEMALE_URL
        else:
            url = None
        if url:
            await context.bot.send_photo(chat_id=chat_id, photo=url, caption=text, parse_mode="Markdown", reply_markup=kb, protect_content=True)
        else:
            await context.bot.send_message(chat_id=chat_id, text=text, parse_mode="Markdown", reply_markup=kb)

async def start(update, context):
    user = update.effective_user
    row = db_get(user.id)
    if not row:
        db_save_profile(user.id, user.username, None, None, None, None, None, None, None, None)
        row = db_get(user.id)
    db_generate_personal_id(user.id)
    if not row or not row[0]:
        await update.message.reply_text(
            "👋 **سلام! به ربات چت ناشناس خوش اومدی!**\n\n"
            "برای شروع، اول پروفایلت رو کامل کن.\n\n"
            "📝 اسمت رو بفرست:",
            reply_markup=main_reply_kb(), parse_mode="Markdown"
        )
        return ASK_NAME
    await update.message.reply_text(
        f"👋 **سلام {row[0]}! خوش برگشتی!**\n\nاز منوی پایین استفاده کن:",
        reply_markup=main_reply_kb(), parse_mode="Markdown"
    )
    return ConversationHandler.END

async def ask_name(update, context):
    name = update.message.text.strip()
    if len(name) > 30 or is_bad_text(name):
        await update.message.reply_text("اسم نامعتبره! دوباره بفرست:")
        return ASK_NAME
    uid = update.effective_user.id
    temp_data.setdefault(uid, {})["name"] = name
    await update.message.reply_text("🎂 سنت رو بفرست (۱۰ تا ۹۹):")
    return ASK_AGE

async def ask_age(update, context):
    try:
        age = int(update.message.text.strip())
        if age < 10 or age > 99:
            raise ValueError
    except ValueError:
        await update.message.reply_text("عدد معتبر بین ۱۰ تا ۹۹ بفرست:")
        return ASK_AGE
    uid = update.effective_user.id
    temp_data.setdefault(uid, {})["age"] = age
    await update.message.reply_text("📏 قدت رو بفرست (سانتی‌متر):")
    return ASK_HEIGHT

async def ask_height(update, context):
    try:
        height = int(update.message.text.strip())
        if height < 100 or height > 250:
            raise ValueError
    except ValueError:
        await update.message.reply_text("قد معتبر بفرست (۱۰۰ تا ۲۵۰):")
        return ASK_HEIGHT
    uid = update.effective_user.id
    temp_data.setdefault(uid, {})["height"] = height
    await update.message.reply_text("🚻 جنسیتت رو انتخاب کن:", reply_markup=gender_kb())
    return ASK_GENDER

async def ask_gender(update, context):
    q = update.callback_query
    await q.answer()
    uid = q.from_user.id
    temp_data.setdefault(uid, {})["gender"] = q.data.replace("gender_", "")
    await q.edit_message_text("🌆 شهرت رو بفرست:")
    return ASK_CITY

async def ask_city(update, context):
    city = update.message.text.strip()
    if is_bad_text(city):
        await update.message.reply_text("متن نامعتبره! دوباره بفرست:")
        return ASK_CITY
    uid = update.effective_user.id
    temp_data.setdefault(uid, {})["city"] = city
    await update.message.reply_text("🖼️ عکس پروفایل بفرست (یا /skip):")
    return ASK_PHOTO

async def ask_photo(update, context):
    uid = update.effective_user.id
    data = temp_data.setdefault(uid, {})
    data["photo_id"] = update.message.photo[-1].file_id if update.message.photo else None
    await update.message.reply_text("📝 بیو کوتاه بنویس (یا /skip):")
    return ASK_BIO

async def skip_photo(update, context):
    uid = update.effective_user.id
    temp_data.setdefault(uid, {})["photo_id"] = None
    await update.message.reply_text("📝 بیو کوتاه بنویس (یا /skip):")
    return ASK_BIO

async def ask_bio(update, context):
    uid = update.effective_user.id
    data = temp_data.get(uid, {})
    bio = update.message.text.strip() if update.message.text and not update.message.text.startswith("/") else None
    if bio and is_bad_text(bio):
        await update.message.reply_text("متن نامعتبره! دوباره بفرست:")
        return ASK_BIO
    user = update.effective_user
    db_save_profile(uid, user.username, data.get("name"), data.get("age"), data.get("height"),
                    data.get("gender"), data.get("city"), None, bio, data.get("photo_id"))
    db_generate_personal_id(uid)
    temp_data.pop(uid, None)
    await update.message.reply_text("✅ پروفایلت ثبت شد! از منوی پایین استفاده کن:", reply_markup=main_reply_kb())
    return ConversationHandler.END

async def skip_bio(update, context):
    return await ask_bio(update, context)

async def cancel(update, context):
    temp_data.pop(update.effective_user.id, None)
    await update.message.reply_text("لغو شد.", reply_markup=main_reply_kb())
    return ConversationHandler.END

async def profile_cmd(update, context):
    await send_profile(update.effective_chat.id, update.effective_user.id, context, is_self=True)

async def complete_profile_cmd(update, context):
    user = update.effective_user
    db_generate_personal_id(user.id)
    temp_data[user.id] = {}
    await update.message.reply_text("📝 اسمت رو بفرست:")
    return ASK_NAME

async def random_search(update, context):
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
        await update.message.reply_text("⏳ در صف انتظار شانسی... به محض پیدا شدن کاربر بهت خبر می‌دم.")

async def list_girls(update, context):
    users = db_get_users_by_gender("female")
    if not users:
        await update.message.reply_text("👧 هنوز هیچ دختری توی ربات ثبت‌نام نکرده.")
        return
    buttons = []
    for u in users:
        uid_, name, age, city, pid = u
        buttons.append([InlineKeyboardButton(f"👧 {name} ({age} ساله، {city}) - {pid}", callback_data=f"view_{uid_}")])
    buttons.append([InlineKeyboardButton("🔙 بازگشت", callback_data="menu_back")])
    await update.message.reply_text("👧 **لیست دختران:**", reply_markup=InlineKeyboardMarkup(buttons), parse_mode="Markdown")

async def list_boys(update, context):
    users = db_get_users_by_gender("male")
    if not users:
        await update.message.reply_text("👦 هنوز هیچ پسری توی ربات ثبت‌نام نکرده.")
        return
    buttons = []
    for u in users:
        uid_, name, age, city, pid = u
        buttons.append([InlineKeyboardButton(f"👦 {name} ({age} ساله، {city}) - {pid}", callback_data=f"view_{uid_}")])
    buttons.append([InlineKeyboardButton("🔙 بازگشت", callback_data="menu_back")])
    await update.message.reply_text("👦 **لیست پسران:**", reply_markup=InlineKeyboardMarkup(buttons), parse_mode="Markdown")

async def selective_search(update, context):
    await list_girls(update, context)

async def buy_stars(update, context):
    await update.message.reply_text(
        "⭐ **خرید استارز (VIP)**\n\n"
        "• ۱ ماهه: ۲ ستاره\n• ۳ ماهه: ۶ ستاره\n• ۶ ماهه: ۱۲ ستاره\n• ۱ ساله: ۲۰ ستاره\n\nیکی رو انتخاب کن:",
        reply_markup=stars_plans_kb(), parse_mode="Markdown"
    )

async def my_coins(update, context):
    q = update.callback_query
    await q.answer()
    uid = q.from_user.id
    row = db_get(uid)
    coins = row[17] if row else 0
    await q.edit_message_text(
        f"🪙 **سکه‌های شما**\n\n💰 سکه فعلی: {coins}\n\n"
        f"**راه‌های کسب سکه:**\n• هر دعوت دوست: {COINS_PER_INVITE} سکه\n• هر ۱۰ چت موفق: {COINS_PER_10_CHATS} سکه\n• خرید استارز: VIP + ۱۰ سکه",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازگشت", callback_data="menu_back")]]),
        parse_mode="Markdown"
    )

async def my_contacts_cb(update, context):
    q = update.callback_query
    await q.answer()
    uid = q.from_user.id
    contacts = db_get_contacts(uid)
    if not contacts:
        await q.edit_message_text("📭 هنوز مخاطبی ذخیره نکردی.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازگشت", callback_data="menu_back")]]))
        return
    buttons = []
    for c in contacts:
        crow = db_get(c)
        if crow:
            cname = crow[0] or f"کاربر {c}"
            cpid = crow[18] or "نامشخص"
            buttons.append([InlineKeyboardButton(f"👤 {cname} - {cpid}", callback_data=f"view_{c}")])
    buttons.append([InlineKeyboardButton("🔙 بازگشت", callback_data="menu_back")])
    await q.edit_message_text("👥 **مخاطبین شما:**", reply_markup=InlineKeyboardMarkup(buttons), parse_mode="Markdown")

async def help_cmd(update, context):
    await update.message.reply_text(
        "📜 **راهنما و قوانین**\n\n"
        "1️⃣ این ربات صرفاً جهت آشنایی و چت ناشناس ساخته شده است.\n"
        "2️⃣ رعایت ادب و موازین اخلاقی الزامی است.\n"
        "3️⃣ رعایت ادب و اخلاق یک امتیاز مثبت دارد.\n"
        "4️⃣ هر ۱۰۰ امتیاز شما را جزو افراد VIP می‌کند.\n"
        "5️⃣ افرادی که بالای ۵۰ چت موفق داشته باشند و هیچ گزارشی از آن‌ها ثبت نشده باشد، ۶ ماه VIP رایگان می‌گیرند.\n"
        "6️⃣ ارسال محتوای مستهجن، سیاسی، لینک، آیدی، شماره کارت و شماره تماس ممنوع است.\n"
        "7️⃣ در چت می‌توانید بازی جرأت یا حقیقت با ۵۰ سوال متنوع و سالم بازی کنید.\n"
        "8️⃣ عکس‌ها و ویس‌ها با قابلیت محافظت ارسال می‌شوند تا مخاطب نتواند ذخیره کند.\n"
        "9️⃣ موقعیت مکانی دقیق شما برای حفظ حریم خصوصی به دیگران نشان داده نمی‌شود (فقط شهر قابل مشاهده است).",
        reply_markup=main_reply_kb(), parse_mode="Markdown"
    )

async def stop_chat(update, context):
    uid = update.effective_user.id
    if uid in waiting_random:
        waiting_random.pop(uid, None)
        await update.message.reply_text("از صف خارج شدی.", reply_markup=main_reply_kb())
        return
    if uid in partner:
        p = partner.pop(uid)
        partner.pop(p, None)
        game_active.pop(uid, None)
        game_active.pop(p, None)
        db_increment(uid, "chats_success")
        db_increment(p, "chats_success")
        row = db_get(uid)
        if row and row[10] % 10 == 0:
            db_add_coins(uid, COINS_PER_10_CHATS)
        row = db_get(p)
        if row and row[10] % 10 == 0:
            db_add_coins(p, COINS_PER_10_CHATS)
        db_check_vip_auto(uid)
        try:
            await context.bot.send_message(p, "❌ طرف مقابل چت رو قطع کرد.", reply_markup=main_reply_kb())
        except Exception:
            pass
        await update.message.reply_text("❌ چت قطع شد.", reply_markup=main_reply_kb())
    else:
        await update.message.reply_text("الان توی چتی نیستی.", reply_markup=main_reply_kb())

async def handle_location(update, context):
    uid = update.effective_user.id
    lat = update.message.location.latitude
    lon = update.message.location.longitude
    db_update_field(uid, "location", f"{lat},{lon}")
    await update.message.reply_text("✅ موقعیتت ذخیره شد (فقط برای خودت قابل مشاهده است).", reply_markup=main_reply_kb())

async def button_handler(update, context):
    q = update.callback_query
    await q.answer()
    data = q.data
    uid = q.from_user.id
    if data.startswith("gender_"):
        return await ask_gender(update, context)
    context.user_data.clear()
    if data == "chat_stop":
        await stop_chat(update, context)
    elif data == "chat_report":
        if uid in partner:
            p = partner[uid]
            db_add_block(uid, p)
            db_increment(p, "reports")
            partner.pop(uid, None)
            partner.pop(p, None)
            await q.edit_message_text("🚫 کاربر گزارش و بلاک شد.")
    elif data == "chat_like":
        db_add_points(uid, POINTS_PER_LIKE)
        await q.answer(f"👍 لایک ثبت شد! {POINTS_PER_LIKE} امتیاز گرفتی.")
    elif data == "chat_profile":
        if uid in partner:
            await send_profile(uid, partner[uid], context, show_actions=True)
    elif data == "game_request":
        if uid not in partner:
            await q.answer("اول باید توی چت باشی!", show_alert=True)
            return
        p = partner[uid]
        await q.edit_message_text("🎮 درخواست بازی ارسال شد. منتظر تایید طرف مقابل...")
        try:
            await context.bot.send_message(chat_id=p, text="🎮 طرف مقابل درخواست بازی جرأت یا حقیقت داده. تایید می‌کنی؟", reply_markup=game_request_kb(uid))
        except Exception:
            await q.edit_message_text("⚠️ ارسال درخواست ناموفق.")
    elif data.startswith("game_accept_"):
        requester = int(data.replace("game_accept_", ""))
        if requester not in partner or partner[requester] != uid:
            await q.answer("این درخواست معتبر نیست.", show_alert=True)
            return
        game_active[uid] = True
        game_active[requester] = True
        await q.edit_message_text("✅ بازی شروع شد!", reply_markup=game_play_kb())
        try:
            await context.bot.send_message(chat_id=requester, text="✅ بازی شروع شد!", reply_markup=game_play_kb())
        except Exception:
            pass
    elif data.startswith("game_reject_"):
        requester = int(data.replace("game_reject_", ""))
        if requester not in partner or partner[requester] != uid:
            await q.answer("این درخواست معتبر نیست.", show_alert=True)
            return
        await q.edit_message_text("❌ درخواست بازی رد شد.")
        try:
            await context.bot.send_message(chat_id=requester, text="❌ طرف مقابل درخواست بازی رو رد کرد.")
        except Exception:
            pass
    elif data == "game_truth":
        if uid not in game_active:
            await q.answer("اول بازی رو شروع کن!", show_alert=True)
            return
        question = random.choice(TRUTH_QUESTIONS)
        p = partner.get(uid)
        await q.edit_message_text(f"💬 **حقیقت:**\n\n{question}\n\nجوابت رو بنویس.", reply_markup=game_answer_kb())
        if p:
            try:
                await context.bot.send_message(chat_id=p, text=f"💬 **حقیقت برای طرف مقابل:**\n\n{question}")
            except Exception:
                pass
    elif data == "game_dare":
        if uid not in game_active:
            await q.answer("اول بازی رو شروع کن!", show_alert=True)
            return
        task = random.choice(DARE_TASKS)
        p = partner.get(uid)
        await q.edit_message_text(f"🔥 **جرأت:**\n\n{task}\n\nانجامش بده و جواب بده.", reply_markup=game_answer_kb())
        if p:
            try:
                await context.bot.send_message(chat_id=p, text=f"🔥 **جرأت برای طرف مقابل:**\n\n{task}")
            except Exception:
                pass
    elif data == "game_send_q":
        if uid not in game_active:
            await q.answer("اول بازی رو شروع کن!", show_alert=True)
            return
        pending_direct[uid] = partner.get(uid)
        await q.edit_message_text("📤 سوال خودت رو بنویس:")
    elif data == "game_next":
        if uid not in game_active:
            await q.answer("اول بازی رو شروع کن!", show_alert=True)
            return
        await q.edit_message_text("🎮 نوبت بعدیه! انتخاب کن:", reply_markup=game_play_kb())
    elif data == "game_accept_ans":
        await q.edit_message_text("✅ جواب تایید شد.")
    elif data == "game_reject_ans":
        await q.edit_message_text("❌ جواب رد شد.")
    elif data == "game_stop":
        p = partner.get(uid)
        game_active.pop(uid, None)
        if p:
            game_active.pop(p, None)
        await q.edit_message_text("⏹️ بازی متوقف شد.")
        if p:
            try:
                await context.bot.send_message(chat_id=p, text="⏹️ بازی متوقف شد.")
            except Exception:
                pass
    elif data.startswith("chatreq_"):
        target = int(data.replace("chatreq_", ""))
        if uid in partner:
            await q.answer("الان توی چتی!", show_alert=True)
            return
        if db_is_blocked(target, uid) or db_is_blocked(uid, target):
            await q.answer("امکان درخواست چت وجود ندارد.", show_alert=True)
            return
        await q.edit_message_text("📨 درخواست چت ارسال شد. منتظر تایید مخاطب...")
        try:
            row = db_get(uid)
            name = row[0] if row else "کاربر"
            await context.bot.send_message(chat_id=target, text=f"💬 **درخواست چت جدید از طرف {name}**\n\nآیا قبول می‌کنی؟", reply_markup=chat_request_kb(uid), parse_mode="Markdown")
        except Exception:
            await q.edit_message_text("⚠️ ارسال درخواست ناموفق.")
    elif data.startswith("chataccept_"):
        requester = int(data.replace("chataccept_", ""))
        if uid in partner or requester in partner:
            await q.answer("یکی از طرفین الان توی چت است.", show_alert=True)
            return
        partner[uid] = requester
        partner[requester] = uid
        await q.edit_message_text("✅ درخواست چت قبول شد! شروع کن به چت.", reply_markup=chat_kb())
        try:
            await context.bot.send_message(chat_id=requester, text="🎉 درخواست چت قبول شد! شروع کن به چت.", reply_markup=chat_kb())
        except Exception:
            pass
    elif data.startswith("chatreject_"):
        requester = int(data.replace("chatreject_", ""))
        await q.edit_message_text("❌ درخواست چت رد شد.")
        try:
            await context.bot.send_message(chat_id=requester, text="❌ درخواست چت رد شد.")
        except Exception:
            pass
    elif data.startswith("dm_"):
        target = int(data.replace("dm_", ""))
        pending_direct[uid] = target
        await q.edit_message_text("💬 پیامت رو بنویس:")
    elif data.startswith("dmreply_"):
        target = int(data.replace("dmreply_", ""))
        pending_direct[uid] = target
        await q.edit_message_text(f"💬 پاسخ خود را برای کاربر {target} بنویس:")
    elif data.startswith("dmview_"):
        await q.answer("پیام مشاهده شد.")
    elif data.startswith("view_"):
        target = int(data.replace("view_", ""))
        await send_profile(uid, target, context, show_actions=True)
    elif data.startswith("like_"):
        target = int(data.replace("like_", ""))
        db_add_points(target, POINTS_PER_LIKE)
        db_increment(target, "likes")
        await q.answer("❤️ لایک ثبت شد!")
    elif data.startswith("save_"):
        target = int(data.replace("save_", ""))
        db_add_contact(uid, target)
        await q.answer("💾 در مخاطبین ذخیره شد!")
    elif data.startswith("report_"):
        target = int(data.replace("report_", ""))
        db_increment(target, "reports")
        await q.answer("🚫 گزارش ثبت شد.")
    elif data.startswith("block_"):
        target = int(data.replace("block_", ""))
        db_add_block(uid, target)
        await q.answer("⛔ کاربر بلاک شد.")
    elif data.startswith("plan_"):
        plan = data.replace("plan_", "")
        stars, days = STAR_PLANS[plan]
        await context.bot.send_invoice(chat_id=uid, title=f"VIP {plan}", description=f"اشتراک VIP برای {days} روز", payload=f"vip_{plan}_{uid}", provider_token="", currency="XTR", prices=[LabeledPrice(f"VIP {plan}", stars)])
    elif data == "menu_back":
        try:
            await q.message.delete()
        except Exception:
            pass
        await context.bot.send_message(chat_id=uid, text="🏠 **منوی اصلی:**", reply_markup=main_reply_kb(), parse_mode="Markdown")
    elif data == "my_coins":
        await my_coins(update, context)
    elif data == "my_contacts":
        await my_contacts_cb(update, context)
    elif data.startswith("edit_"):
        field = data.replace("edit_", "")
        editing[uid] = field
        if field == "gender":
            await q.edit_message_text("🚻 جنسیت جدید رو انتخاب کن:", reply_markup=gender_kb())
        elif field == "photo":
            await q.edit_message_text("🖼️ عکس جدید بفرست:")
        elif field == "name":
            await q.edit_message_text("✏️ اسم جدیدت رو بفرست:")
        elif field == "age":
            await q.edit_message_text("🎂 سن جدیدت رو بفرست:")
        elif field == "height":
            await q.edit_message_text("📏 قد جدیدت رو بفرست:")
        elif field == "city":
            await q.edit_message_text("🌆 شهر جدیدت رو بفرست:")
        elif field == "bio":
            await q.edit_message_text("📝 بیو جدیدت رو بفرست:")

async def relay(update, context):
    uid = update.effective_user.id
    if uid in editing:
        field = editing.pop(uid)
        if field == "gender":
            return
        if field == "photo":
            if update.message.photo:
                db_update_field(uid, "photo_id", update.message.photo[-1].file_id)
                await update.message.reply_text("✅ عکس تغییر کرد!", reply_markup=main_reply_kb())
            else:
                await update.message.reply_text("عکس بفرست!")
            return
        if field in ("age", "height"):
            try:
                val = int(update.message.text.strip())
            except ValueError:
                await update.message.reply_text("عدد بفرست!")
                return
            db_update_field(uid, field, val)
        else:
            val = update.message.text.strip()
            if is_bad_text(val):
                await update.message.reply_text("متن نامعتبر!")
                return
            db_update_field(uid, field, val)
        await update.message.reply_text("✅ تغییر اعمال شد!", reply_markup=main_reply_kb())
        return
    if uid in pending_direct:
        target = pending_direct.pop(uid)
        text = update.message.text or ""
        if is_bad_text(text):
            await update.message.reply_text("⚠️ پیام نامناسب!")
            return
        try:
            row = db_get(uid)
            sender_name = row[0] if row else "کاربر"
            await context.bot.send_message(target, f"💬 **دایرکت از طرف {sender_name}:**\n\n{text}", reply_markup=dm_reply_kb(uid), parse_mode="Markdown")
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
                await context.bot.send_photo(p, update.message.photo[-1].file_id, caption=update.message.caption or "🖼️ عکس", protect_content=True)
            elif update.message.voice:
                await context.bot.send_voice(p, update.message.voice.file_id, caption="🎤 ویس", protect_content=True)
            elif update.message.video_note:
                await context.bot.send_video_note(p, update.message.video_note.file_id, protect_content=True)
            elif update.message.sticker:
                await context.bot.send_sticker(p, update.message.sticker.file_id)
            elif update.message.text:
                await context.bot.send_message(p, f"💬 {update.message.text}")
        except Exception:
            await update.message.reply_text("⚠️ پیام نرسید.")
    else:
        await update.message.reply_text("از منوی پایین استفاده کن.", reply_markup=main_reply_kb())

async def precheckout(update, context):
    await update.pre_checkout_query.answer(ok=True)

async def successful_payment(update, context):
    uid = update.effective_user.id
    plan = update.message.successful_payment.invoice_payload.split("_")[1]
    stars, days = STAR_PLANS[plan]
    until = (datetime.now() + timedelta(days=days)).isoformat()
    db_update_field(uid, "vip_until", until)
    db_add_coins(uid, 10)
    await update.message.reply_text(f"🎉 VIP {plan} فعال شد! +۱۰ سکه", reply_markup=main_reply_kb())

def main():
    init_db()
    app = ApplicationBuilder().token(TOKEN).build()
    conv = ConversationHandler(
        entry_points=[
            CommandHandler("start", start),
            MessageHandler(filters.Regex("^🚀 استارت$"), start),
            MessageHandler(filters.Regex("^📝 تکمیل / ویرایش پروفایل$"), complete_profile_cmd),
        ],
        states={
            ASK_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_name)],
            ASK_AGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_age)],
            ASK_HEIGHT: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_height)],
            ASK_GENDER: [CallbackQueryHandler(ask_gender, pattern="^gender_")],
            ASK_CITY: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_city)],
            ASK_PHOTO: [MessageHandler(filters.PHOTO, ask_photo), CommandHandler("skip", skip_photo)],
            ASK_BIO: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_bio), CommandHandler("skip", skip_bio)],
        },
        fallbacks=[
            CommandHandler("cancel", cancel),
            CallbackQueryHandler(ask_gender, pattern="^gender_"),
            CallbackQueryHandler(button_handler),
            MessageHandler(filters.Regex("^👤 پروفایل من$"), profile_cmd),
            MessageHandler(filters.Regex("^📜 راهنما$"), help_cmd),
            MessageHandler(filters.Regex("^🟢 وصل شدن به ناشناس$"), random_search),
            MessageHandler(filters.Regex("^🔍 جستجوی کاربران$"), selective_search),
            MessageHandler(filters.Regex("^🪙 خرید استارز$"), buy_stars),
            MessageHandler(filters.Regex("^👧 لیست دختران$"), list_girls),
            MessageHandler(filters.Regex("^👦 لیست پسران$"), list_boys),
        ],
    )
    app.add_handler(conv)
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(CommandHandler("search", random_search))
    app.add_handler(CommandHandler("stop", stop_chat))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("profile", profile_cmd))
    app.add_handler(MessageHandler(filters.LOCATION, handle_location))
    app.add_handler(MessageHandler(filters.Regex("^🟢 وصل شدن به ناشناس$"), random_search))
    app.add_handler(MessageHandler(filters.Regex("^🔍 جستجوی کاربران$"), selective_search))
    app.add_handler(MessageHandler(filters.Regex("^👧 لیست دختران$"), list_girls))
    app.add_handler(MessageHandler(filters.Regex("^👦 لیست پسران$"), list_boys))
    app.add_handler(MessageHandler(filters.Regex("^👤 پروفایل من$"), profile_cmd))
    app.add_handler(MessageHandler(filters.Regex("^🪙 خرید استارز$"), buy_stars))
    app.add_handler(MessageHandler(filters.Regex("^📜 راهنما$"), help_cmd))
    app.add_handler(PreCheckoutQueryHandler(precheckout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, relay))
    app.run_polling()

if __name__ == "__main__":
    main()

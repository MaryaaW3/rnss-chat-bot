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

VIP_AUTO_CHATS = 50
VIP_DURATION_DAYS = 180
STAR_PLANS = {"1m": (2, 30), "3m": (6, 90), "6m": (12, 180), "12m": (20, 365)}
POINTS_PER_LIKE = 5
COINS_PER_INVITE = 5
COINS_PER_10_CHATS = 1

logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)

(ASK_NAME, ASK_AGE, ASK_HEIGHT, ASK_GENDER, ASK_PROVINCE, ASK_CITY, ASK_LOCATION, ASK_PHOTO, ASK_BIO) = range(9)

waiting_random = {}
partner = {}
temp_data = {}
pending_direct = {}
editing = {}
pending_reply = {}

BAD_WORDS = ["سکس","جنده","کس","کیر","کون","لخت","شهوت","گایید","sex","porn","nude","naked","fuck","shit","bitch","ass","dick","سکسی","فحش","کثافت","عوضی","حرومزاده","لاشی","جاکش","کسخل","گه","شاش","مادرت","خواهرت","ناموست","ننت"]
BAD_POLITICAL = ["سیاسی","انتخابات","رئیس جمهور","دولت","کابینه","مجلس","تحریم","انقلاب","شورش","ترور"]
BAD_PATTERNS = [r"http[s]?://", r"t\.me/", r"@\w+", r"\b\d{16}\b", r"\b09\d{9}\b", r"\b\d{10,}\b"]

def is_bad_text(text):
    if not text: return False
    t = text.lower()
    for w in BAD_WORDS + BAD_POLITICAL:
        if w in t: return True
    for p in BAD_PATTERNS:
        if re.search(p, t): return True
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
        points INTEGER DEFAULT 0, likes INTEGER DEFAULT 0, coins INTEGER DEFAULT 0,
        invited_by INTEGER DEFAULT 0, created_at TEXT)""")
    c.execute("CREATE TABLE IF NOT EXISTS blocks (user_id INTEGER, blocked_id INTEGER)")
    c.execute("CREATE TABLE IF NOT EXISTS contacts (user_id INTEGER, contact_id INTEGER)")
    conn.commit()
    conn.close()

def db_get(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""SELECT name, age, height, gender, province, city, location, bio, photo_id,
                 random_connections, selective_connections, chats_success, reports,
                 vip_until, vip_auto, stars, points, likes, coins, invited_by
                 FROM users WHERE user_id=?""", (user_id,))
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
    if not row or not row[13]: return False
    try:
        return datetime.fromisoformat(row[13]) > datetime.now()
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

def db_check_vip_auto(user_id):
    row = db_get(user_id)
    if not row: return False
    chats = row[11] or 0
    reports = row[12] or 0
    if chats >= VIP_AUTO_CHATS and reports == 0 and not db_is_vip(user_id):
        until = (datetime.now() + timedelta(days=VIP_DURATION_DAYS)).isoformat()
        db_update_field(user_id, "vip_until", until)
        db_update_field(user_id, "vip_auto", 1)
        return True
    return False

def main_reply_kb():
    return ReplyKeyboardMarkup([
        [KeyboardButton("🟢 وصل شدن به ناشناس"), KeyboardButton("🔍 جستجوی کاربران")],
        [KeyboardButton("👤 پروفایل من"), KeyboardButton("🪙 خرید استارز")],
        [KeyboardButton("📜 راهنما"), KeyboardButton("🚀 استارت")],
    ], resize_keyboard=True)

def profile_self_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ تغییر اسم", callback_data="edit_name"), InlineKeyboardButton("🎂 تغییر سن", callback_data="edit_age")],
        [InlineKeyboardButton("📏 تغییر قد", callback_data="edit_height"), InlineKeyboardButton("🚻 تغییر جنسیت", callback_data="edit_gender")],
        [InlineKeyboardButton("🏙️ تغییر استان", callback_data="edit_province"), InlineKeyboardButton("🌆 تغییر شهر", callback_data="edit_city")],
        [InlineKeyboardButton("📍 ارسال موقعیت", callback_data="send_location"), InlineKeyboardButton("🖼️ تغییر عکس", callback_data="edit_photo")],
        [InlineKeyboardButton("📝 تغییر بیو", callback_data="edit_bio"), InlineKeyboardButton("🪙 سکه‌ها", callback_data="my_coins")],
        [InlineKeyboardButton("🔙 بازگشت", callback_data="menu_back")],
    ])

def profile_view_kb(target_id):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💬 دایرکت", callback_data=f"dm_{target_id}"), InlineKeyboardButton("❤️ لایک", callback_data=f"like_{target_id}")],
        [InlineKeyboardButton("💾 ذخیره", callback_data=f"save_{target_id}"), InlineKeyboardButton("🚫 گزارش", callback_data=f"report_{target_id}")],
        [InlineKeyboardButton("⛔ بلاک", callback_data=f"block_{target_id}")],
        [InlineKeyboardButton("🔙 بازگشت", callback_data="menu_back")],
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

def gender_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("👦 پسر", callback_data="gender_male"), InlineKeyboardButton("👧 دختر", callback_data="gender_female")],
    ])

def dm_reply_kb(from_id):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💬 ارسال پاسخ", callback_data=f"dmreply_{from_id}")],
        [InlineKeyboardButton("👁️ مشاهده پیام", callback_data=f"dmview_{from_id}")],
    ])

def format_profile(user_id):
    row = db_get(user_id)
    if not row: return "پروفایلی ثبت نشده."
    name, age, height, gender, province, city, location, bio, photo_id, rand_c, sel_c, chats, reports, vip_until, vip_auto, stars, points, likes, coins, invited_by = row
    gender_text = {"male": "👦 پسر", "female": "👧 دختر"}.get(gender, "نامشخص")
    vip_text = "⭐ VIP" if db_is_vip(user_id) else ""
    return (
        f"👤 **پروفایل {vip_text}**\n\n"
        f"📛 اسم: {name or 'ثبت نشده'}\n🎂 سن: {age or 'ثبت نشده'}\n"
        f"📏 قد: {height or 'ثبت نشده'}\n🚻 جنسیت: {gender_text}\n"
        f"🏙️ استان: {province or 'ثبت نشده'}\n🌆 شهر: {city or 'ثبت نشده'}\n"
        f"📍 لوکیشن: {location or 'ثبت نشده'}\n📝 بیو: {bio or 'ثبت نشده'}\n"
        f"❤️ لایک‌ها: {likes or 0}\n🏆 امتیاز: {points or 0}\n"
        f"🪙 سکه: {coins or 0}\n💬 چت موفق: {chats or 0}\n🚫 گزارش: {reports or 0}"
    )

async def send_profile(chat_id, user_id, context, show_actions=False, is_self=False):
    row = db_get(user_id)
    text = format_profile(user_id)
    photo_id = row[8] if row else None
    if is_self:
        kb = profile_self_kb()
    elif show_actions:
        kb = profile_view_kb(user_id)
    else:
        kb = None
    if photo_id:
        await context.bot.send_photo(chat_id=chat_id, photo=photo_id, caption=text, parse_mode="Markdown", reply_markup=kb)
    else:
        await context.bot.send_message(chat_id=chat_id, text=text, parse_mode="Markdown", reply_markup=kb)

async def start(update, context):
    user = update.effective_user
    row = db_get(user.id)
    if not row:
        db_save_profile(user.id, user.username, None, None, None, None, None, None, None, None, None)
    await update.message.reply_text(
        "👋 **سلام! به ربات چت ناشناس خوش اومدی!**\n\nاز منوی پایین استفاده کن:",
        reply_markup=main_reply_kb(), parse_mode="Markdown"
    )
    if not row or not row[0]:
        await update.message.reply_text("⚠️ اول پروفایلت رو کامل کن.\nاسمت رو بفرست:")
        return ASK_NAME
    return ConversationHandler.END

async def ask_name(update, context):
    name = update.message.text.strip()
    if len(name) > 30 or is_bad_text(name):
        await update.message.reply_text("اسم نامعتبره! دوباره بفرست:")
        return ASK_NAME
    temp_data[update.effective_user.id] = {"name": name}
    await update.message.reply_text("🎂 سنت رو بفرست (۱۰ تا ۹۹):")
    return ASK_AGE

async def ask_age(update, context):
    try:
        age = int(update.message.text.strip())
        if age < 10 or age > 99: raise ValueError
    except ValueError:
        await update.message.reply_text("عدد معتبر بین ۱۰ تا ۹۹ بفرست:")
        return ASK_AGE
    temp_data[update.effective_user.id]["age"] = age
    await update.message.reply_text("📏 قدت رو بفرست (سانتی‌متر):")
    return ASK_HEIGHT

async def ask_height(update, context):
    try:
        height = int(update.message.text.strip())
        if height < 100 or height > 250: raise ValueError
    except ValueError:
        await update.message.reply_text("قد معتبر بفرست (۱۰۰ تا ۲۵۰):")
        return ASK_HEIGHT
    temp_data[update.effective_user.id]["height"] = height
    await update.message.reply_text("🚻 جنسیتت رو انتخاب کن:", reply_markup=gender_kb())
    return ASK_GENDER

async def ask_gender(update, context):
    q = update.callback_query
    await q.answer()
    uid = q.from_user.id
    temp_data[uid]["gender"] = q.data.replace("gender_", "")
    await q.edit_message_text("🏙️ استان خود را بفرست:")
    return ASK_PROVINCE

async def ask_province(update, context):
    province = update.message.text.strip()
    if is_bad_text(province):
        await update.message.reply_text("متن نامعتبره! دوباره بفرست:")
        return ASK_PROVINCE
    temp_data[update.effective_user.id]["province"] = province
    await update.message.reply_text("🌆 شهرت رو بفرست:")
    return ASK_CITY

async def ask_city(update, context):
    city = update.message.text.strip()
    if is_bad_text(city):
        await update.message.reply_text("متن نامعتبره! دوباره بفرست:")
        return ASK_CITY
    temp_data[update.effective_user.id]["city"] = city
    await update.message.reply_text("📍 لوکیشن فعلیت رو بفرست (دکمه 📎 → Location) یا /skip:")
    return ASK_LOCATION

async def ask_location(update, context):
    uid = update.effective_user.id
    if update.message.location:
        loc = f"{update.message.location.latitude},{update.message.location.longitude}"
    else:
        loc = update.message.text.strip() if update.message.text and not update.message.text.startswith("/") else None
    temp_data[uid]["location"] = loc
    await update.message.reply_text("🖼️ عکس پروفایل بفرست (یا /skip):")
    return ASK_PHOTO

async def skip_location(update, context):
    uid = update.effective_user.id
    temp_data[uid]["location"] = None
    await update.message.reply_text("🖼️ عکس پروفایل بفرست (یا /skip):")
    return ASK_PHOTO

async def ask_photo(update, context):
    uid = update.effective_user.id
    data = temp_data.get(uid, {})
    data["photo_id"] = update.message.photo[-1].file_id if update.message.photo else None
    await update.message.reply_text("📝 بیو کوتاه بنویس (یا /skip):")
    return ASK_BIO

async def skip_photo(update, context):
    uid = update.effective_user.id
    temp_data[uid]["photo_id"] = None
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
                    data.get("gender"), data.get("province"), data.get("city"), data.get("location"),
                    bio, data.get("photo_id"))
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
        await update.message.reply_text("⏳ در صف انتظار شانسی...")

async def selective_search(update, context):
    uid = update.effective_user.id
    if not db_is_vip(uid):
        await update.message.reply_text("⚠️ جستجوی انتخابی فقط برای VIP‌هاست!\nبا خرید استارز VIP بگیر.", reply_markup=stars_plans_kb())
        return
    contacts = db_get_contacts(uid)
    if not contacts:
        await update.message.reply_text("📭 هنوز مخاطبی ذخیره نکردی.")
        return
    buttons = []
    for c in contacts[:10]:
        crow = db_get(c)
        cname = crow[0] if crow else f"کاربر {c}"
        buttons.append([InlineKeyboardButton(f"👤 {cname}", callback_data=f"view_{c}")])
    buttons.append([InlineKeyboardButton("🔙 بازگشت", callback_data="menu_back")])
    await update.message.reply_text("🔍 یکی از مخاطبین رو انتخاب کن:", reply_markup=InlineKeyboardMarkup(buttons))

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
    coins = row[18] if row else 0
    invited_by = row[19] if row else 0
    await q.edit_message_text(
        f"🪙 **سکه‌های شما**\n\n"
        f"💰 سکه فعلی: {coins}\n"
        f"👥 معرف: {invited_by or 'ندارد'}\n\n"
        f"**راه‌های کسب سکه:**\n"
        f"• هر دعوت دوست: {COINS_PER_INVITE} سکه\n"
        f"• هر ۱۰ چت موفق: {COINS_PER_10_CHATS} سکه\n"
        f"• خرید استارز: VIP",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازگشت", callback_data="menu_back")]]),
        parse_mode="Markdown"
    )

async def help_cmd(update, context):
    await update.message.reply_text(
        "📜 **راهنما و قوانین**\n\n"
        "1️⃣ این ربات صرفاً جهت آشنایی و چت ناشناس ساخته شده است.\n"
        "2️⃣ رعایت ادب و موازین اخلاقی الزامی است.\n"
        "3️⃣ رعایت ادب و اخلاق یک امتیاز مثبت دارد.\n"
        "4️⃣ هر ۱۰۰ امتیاز شما را جزو افراد VIP می‌کند.\n"
        "5️⃣ افرادی که بالای ۵۰ چت موفق داشته باشند و هیچ گزارشی از آن‌ها ثبت نشده باشد، ۶ ماه VIP رایگان می‌گیرند.\n"
        "6️⃣ ارسال محتوای مستهجن، سیاسی، لینک، آیدی، شماره کارت و شماره تماس ممنوع است.",
        reply_markup=main_reply_kb(), parse_mode="Markdown"
    )

async def stop_chat(update, context):
    uid = update.effective_user.id
    if uid in waiting_random:
        waiting_random.pop(uid, None)
        await update.message.reply_text("از صف خارج شدی.", reply_markup=main_reply_kb())
    elif uid in partner:
        p = partner.pop(uid)
        partner.pop(p, None)
        db_increment(uid, "chats_success")
        db_increment(p, "chats_success")
        # هر ۱۰ چت موفق = ۱ سکه
        row = db_get(uid)
        if row and row[11] % 10 == 0:
            db_add_coins(uid, COINS_PER_10_CHATS)
        row = db_get(p)
        if row and row[11] % 10 == 0:
            db_add_coins(p, COINS_PER_10_CHATS)
        vip_up = db_check_vip_auto(uid)
        await context.bot.send_message(p, "❌ طرف مقابل چت رو قطع کرد.", reply_markup=main_reply_kb())
        msg = "❌ چت قطع شد."
        if vip_up: msg += "\n🎉 تبریک! VIP رایگان ۶ ماهه فعال شد!"
        await update.message.reply_text(msg, reply_markup=main_reply_kb())
    else:
        await update.message.reply_text("الان توی چتی نیستی.", reply_markup=main_reply_kb())

async def handle_location(update, context):
    uid = update.effective_user.id
    lat = update.message.location.latitude
    lon = update.message.location.longitude
    loc = f"{lat},{lon}"
    db_update_field(uid, "location", loc)
    await update.message.reply_text("✅ موقعیتت ذخیره شد!", reply_markup=main_reply_kb())

async def button_handler(update, context):
    q = update.callback_query
    await q.answer()
    data = q.data
    uid = q.from_user.id
    context.user_data.clear()
    if data == "chat_stop": await stop_chat(update, context)
    elif data == "chat_report":
        if uid in partner:
            p = partner[uid]
            db_add_block(uid, p)
            db_increment(p, "reports")
            partner.pop(uid, None); partner.pop(p, None)
            await q.edit_message_text("🚫 کاربر گزارش و بلاک شد.")
    elif data == "chat_like":
        db_add_points(uid, POINTS_PER_LIKE)
        await q.answer(f"👍 لایک ثبت شد! {POINTS_PER_LIKE} امتیاز گرفتی.")
    elif data == "chat_profile":
        if uid in partner:
            await send_profile(uid, partner[uid], context, show_actions=True)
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
        await q.answer("💾 در مخاطبین ذخیره شد.")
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
        await context.bot.send_invoice(
            chat_id=uid, title=f"VIP {plan}",
            description=f"اشتراک VIP برای {days} روز",
            payload=f"vip_{plan}_{uid}",
            provider_token="", currency="XTR",
            prices=[LabeledPrice(f"VIP {plan}", stars)],
        )
    elif data == "menu_back":
        await q.edit_message_text("منوی اصلی:", reply_markup=main_reply_kb())
    elif data == "send_location":
        await q.edit_message_text("📍 موقعیت فعلیت رو بفرست (دکمه 📎 → Location):")
    elif data == "my_coins":
        await my_coins(update, context)
    elif data.startswith("edit_"):
        field = data.replace("edit_", "")
        editing[uid] = field
        if field == "gender":
            await q.edit_message_text("🚻 جنسیت جدید رو انتخاب کن:", reply_markup=gender_kb())
        elif field == "photo":
            await q.edit_message_text("🖼️ عکس جدید بفرست:")
        else:
            await q.edit_message_text(f"مقدار جدید برای {field} رو بفرست:")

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
            await context.bot.send_message(
                target,
                f"💬 **دایرکت از طرف {sender_name}:**\n\n{text}",
                reply_markup=dm_reply_kb(uid),
                parse_mode="Markdown"
            )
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
        entry_points=[CommandHandler("start", start)],
        states={
            ASK_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_name)],
            ASK_AGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_age)],
            ASK_HEIGHT: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_height)],
            ASK_GENDER: [CallbackQueryHandler(ask_gender, pattern="^gender_")],
            ASK_PROVINCE: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_province)],
            ASK_CITY: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_city)],
            ASK_LOCATION: [MessageHandler(filters.LOCATION | filters.TEXT, ask_location), CommandHandler("skip", skip_location)],
            ASK_PHOTO: [MessageHandler(filters.PHOTO, ask_photo), CommandHandler("skip", skip_photo)],
            ASK_BIO: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_bio), CommandHandler("skip", skip_bio)],
        },
        fallbacks=[
            CommandHandler("cancel", cancel),
            CallbackQueryHandler(button_handler),
            MessageHandler(filters.Regex("^🚀 استارت$"), start),
            MessageHandler(filters.Regex("^👤 پروفایل من$"), profile_cmd),
            MessageHandler(filters.Regex("^📜 راهنما$"), help_cmd),
            MessageHandler(filters.Regex("^🟢 وصل شدن به ناشناس$"), random_search),
            MessageHandler(filters.Regex("^🔍 جستجوی کاربران$"), selective_search),
            MessageHandler(filters.Regex("^🪙 خرید استارز$"), buy_stars),
        ],
        per_message=True,
    )
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(conv)
    app.add_handler(CommandHandler("search", random_search))
    app.add_handler(CommandHandler("stop", stop_chat))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("profile", profile_cmd))
    app.add_handler(MessageHandler(filters.LOCATION, handle_location))
    app.add_handler(MessageHandler(filters.Regex("^🟢 وصل شدن به ناشناس$"), random_search))
    app.add_handler(MessageHandler(filters.Regex("^🔍 جستجوی کاربران$"), selective_search))
    app.add_handler(MessageHandler(filters.Regex("^👤 پروفایل من$"), profile_cmd))
    app.add_handler(MessageHandler(filters.Regex("^🪙 خرید استارز$"), buy_stars))
    app.add_handler(MessageHandler(filters.Regex("^📜 راهنما$"), help_cmd))
    app.add_handler(MessageHandler(filters.Regex("^🚀 استارت$"), start))
    app.add_handler(PreCheckoutQueryHandler(precheckout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, relay))
    app.run_polling()

if __name__ == "__main__":
    main()

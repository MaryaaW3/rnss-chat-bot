import os
import random
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder, CommandHandler, MessageHandler,
    CallbackQueryHandler, filters, ContextTypes
)

TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))

waiting = {}
partner = {}
interests = {}
gender = {}
blocked = set()

INTEREST_LIST = ["موسیقی", "فیلم", "ورزش", "کتاب", "سفر", "بازی", "هنر", "تکنولوژی"]

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "سلام! به ربات چت ناشناس خوش اومدی 🤖\n\n"
        "دستورات:\n"
        "/search - پیدا کردن پارتنر تصادفی\n"
        "/stop - قطع چت\n"
        "/interests - انتخاب علایق\n"
        "/gender - انتخاب جنسیت\n"
        "/report - گزارش کاربر فعلی\n"
    )

async def set_gender(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("پسر", callback_data="g_male")],
        [InlineKeyboardButton("دختر", callback_data="g_female")],
    ]
    await update.message.reply_text("جنسیتت رو انتخاب کن:", reply_markup=InlineKeyboardMarkup(keyboard))

async def set_interests(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    user_interests = interests.get(uid, set())
    keyboard = []
    for i in INTEREST_LIST:
        mark = "✅ " if i in user_interests else "⬜ "
        keyboard.append([InlineKeyboardButton(mark + i, callback_data=f"i_{i}")])
    keyboard.append([InlineKeyboardButton("تمام ✅", callback_data="i_done")])
    await update.message.reply_text("علایقت رو انتخاب کن:", reply_markup=InlineKeyboardMarkup(keyboard))

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    data = query.data

    if data.startswith("g_"):
        gender[uid] = data[2:]
        await query.edit_message_text(f"جنسیتت ثبت شد: {'پسر' if gender[uid]=='male' else 'دختر'}")
    elif data.startswith("i_"):
        if data == "i_done":
            await query.edit_message_text("علایقت ثبت شد ✅")
            return
        interest = data[2:]
        s = interests.setdefault(uid, set())
        if interest in s:
            s.remove(interest)
        else:
            s.add(interest)
        keyboard = []
        for i in INTEREST_LIST:
            mark = "✅ " if i in s else "⬜ "
            keyboard.append([InlineKeyboardButton(mark + i, callback_data=f"i_{i}")])
        keyboard.append([InlineKeyboardButton("تمام ✅", callback_data="i_done")])
        await query.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(keyboard))

async def search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid in partner:
        await update.message.reply_text("الان توی چت هستی! اول /stop بزن.")
        return
    if uid in waiting:
        await update.message.reply_text("در صف انتظاری، صبر کن...")
        return

    candidates = [u for u in waiting if u != uid and u not in blocked and uid not in blocked]
    my_interests = interests.get(uid, set())
    if my_interests and candidates:
        common = [u for u in candidates if interests.get(u, set()) & my_interests]
        if common:
            candidates = common

    if candidates:
        p = random.choice(candidates)
        waiting.pop(p, None)
        partner[uid] = p
        partner[p] = uid
        await update.message.reply_text("🎉 پارتنر پیدا شد! شروع کن به چت.")
        await context.bot.send_message(p, "🎉 پارتنر پیدا شد! شروع کن به چت.")
    else:
        waiting[uid] = True
        await update.message.reply_text("⏳ در صف انتظار... به محض پیدا شدن پارتنر بهت خبر می‌دم.")

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid in waiting:
        waiting.pop(uid, None)
        await update.message.reply_text("از صف خارج شدی.")
    elif uid in partner:
        p = partner.pop(uid)
        partner.pop(p, None)
        await update.message.reply_text("چت قطع شد.")
        await context.bot.send_message(p, "طرف مقابل چت رو قطع کرد.")
    else:
        await update.message.reply_text("الان توی چتی نیستی.")

async def relay(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid in partner:
        p = partner[uid]
        try:
            await update.message.forward(p)
        except Exception:
            await update.message.reply_text("پیام نرسید، طرف مقابل ربات رو بلاک کرده.")
    elif uid not in waiting:
        await update.message.reply_text("برای شروع چت /search بزن.")

async def report(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in partner:
        await update.message.reply_text("الان توی چتی نیستی که گزارش بدی.")
        return
    p = partner[uid]
    blocked.add(p)
    partner.pop(uid, None)
    partner.pop(p, None)
    await update.message.reply_text("🚫 کاربر گزارش و بلاک شد. چت قطع شد.")
    if ADMIN_ID:
        await context.bot.send_message(ADMIN_ID, f"گزارش جدید: {uid} کاربر {p} رو گزارش کرد.")

async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    await update.message.reply_text(
        f"آمار:\nدر صف: {len(waiting)}\nدر چت: {len(partner)//2}\nبلاک شده: {len(blocked)}"
    )

def main():
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("search", search))
    app.add_handler(CommandHandler("stop", stop))
    app.add_handler(CommandHandler("gender", set_gender))
    app.add_handler(CommandHandler("interests", set_interests))
    app.add_handler(CommandHandler("report", report))
    app.add_handler(CommandHandler("stats", admin_stats))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, relay))
    app.run_polling()

if __name__ == "__main__":
    main()

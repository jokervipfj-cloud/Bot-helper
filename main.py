import sqlite3
import logging
import asyncio
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    KeyboardButton,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)

# ================= إعدادات البوت الأساسية =================
BOT_TOKEN = "8963125630:AAE12BBBowEhggjzA1zTATNcO29pPGsf0pc"
OWNER_ID = 1855731015  # ضع الآيدي (Telegram ID) الخاص بك كمالك للبوت

DB_NAME = "bot_database.db"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ================= حالات المحادثة (States) =================
(
    SELECTING_SUBJECT,
    SELECTING_LECTURE,
    ADMIN_BROADCAST,
    ADMIN_ADD_ID,
    ADMIN_DEL_ID,
    ADMIN_ADD_REPLY_KEY,
    ADMIN_ADD_REPLY_VAL,
    ADMIN_DEL_REPLY_KEY,
    ADMIN_ADD_LEC_COURSE,
    ADMIN_ADD_LEC_SUBJECT,
    ADMIN_ADD_LEC_NUM,
    ADMIN_ADD_LEC_LINK,
    ADMIN_DEL_LEC_COURSE,
    ADMIN_DEL_LEC_SUBJECT,
    ADMIN_DEL_LEC_NUM,
) = range(15)


# ================= إدارة قاعدة البيانات (SQLite) =================
def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()

    # جدول المستخدمين
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            full_name TEXT,
            username TEXT
        )
    """)

    # جدول الأدمنية
    c.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            user_id INTEGER PRIMARY KEY
        )
    """)

    # جدول المحاضرات (الكورس، المادة، رقم المحاضرة، رابط الرسالة في القناة)
    c.execute("""
        CREATE TABLE IF NOT EXISTS lectures (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course TEXT NOT NULL,
            subject TEXT NOT NULL,
            lecture_num TEXT NOT NULL,
            link TEXT NOT NULL,
            UNIQUE(course, subject, lecture_num)
        )
    """)

    # جدول الردود التلقائية المخصصة
    c.execute("""
        CREATE TABLE IF NOT EXISTS auto_replies (
            trigger_text TEXT PRIMARY KEY,
            response_text TEXT NOT NULL
        )
    """)

    conn.commit()
    conn.close()


def db_execute(query, params=(), fetchone=False, fetchall=False):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(query, params)
    res = None
    if fetchone:
        res = c.fetchone()
    elif fetchall:
        res = c.fetchall()
    conn.commit()
    conn.close()
    return res


def add_user(user_id: int, full_name: str, username: str):
    db_execute(
        "INSERT OR REPLACE INTO users (user_id, full_name, username) VALUES (?, ?, ?)",
        (user_id, full_name, username or "")
    )


def is_owner(user_id: int) -> bool:
    return user_id == OWNER_ID


def is_admin(user_id: int) -> bool:
    if is_owner(user_id):
        return True
    row = db_execute("SELECT user_id FROM admins WHERE user_id = ?", (user_id,), fetchone=True)
    return row is not None


# ================= القوائم ولوحات التحكم =================
def user_main_keyboard(user_id: int):
    buttons = [
        [KeyboardButton("محاضرات الكورس الاول"), KeyboardButton("محاضرات الكورس الثاني")],
    ]
    if is_admin(user_id):
        buttons.append([KeyboardButton("⚙️ لوحة التحكم")])
    return ReplyKeyboardMarkup(buttons, resize_keyboard=True)


def admin_panel_keyboard(user_id: int):
    users_count = db_execute("SELECT COUNT(*) FROM users", fetchone=True)[0]
    admins_count = db_execute("SELECT COUNT(*) FROM admins", fetchone=True)[0]
    lectures_count = db_execute("SELECT COUNT(*) FROM lectures", fetchone=True)[0]
    replies_count = db_execute("SELECT COUNT(*) FROM auto_replies", fetchone=True)[0]

    keyboard = [
        [
            InlineKeyboardButton(f"📢 إذاعة للمستخدمين ({users_count})", callback_data="panel_broadcast"),
        ],
        [
            InlineKeyboardButton(f"📚 إضافة محاضرة ({lectures_count})", callback_data="panel_add_lec"),
            InlineKeyboardButton("🗑 حذف محاضرة", callback_data="panel_del_lec"),
        ],
        [
            InlineKeyboardButton(f"💬 إضافة رد تلقائي ({replies_count})", callback_data="panel_add_reply"),
            InlineKeyboardButton("🗑 حذف رد تلقائي", callback_data="panel_del_reply"),
        ],
        [
            InlineKeyboardButton("📋 عرض الردود والمواد", callback_data="panel_list_info"),
        ]
    ]

    # خيارات إدارة الأدمنية متاحة حصراً لمالك البوت (OWNER)
    if is_owner(user_id):
        keyboard.insert(1, [
            InlineKeyboardButton(f"➕ إضافة أدمن ({admins_count})", callback_data="panel_add_admin"),
            InlineKeyboardButton("➖ إزالة أدمن", callback_data="panel_del_admin"),
        ])

    return InlineKeyboardMarkup(keyboard)


# ================= أوامر البداية ولوحة التحكم =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    add_user(user.id, user.full_name, user.username)

    role_msg = ""
    if is_owner(user.id):
        role_msg = "\n👑 تم التعرف عليك كـ **مالك البوت (Owner)**."
    elif is_admin(user.id):
        role_msg = "\n🛡 تم التعرف عليك كـ **أدمن (Admin)**."

    await update.message.reply_text(
        f"أهلاً بك {user.first_name} في البوت الدراسي!{role_msg}\n\n"
        "يمكنك كتابة **محاضرات الكورس الاول** أو **محاضرات الكورس الثاني** أو اختيارها من القائمة بالأسفل.",
        reply_markup=user_main_keyboard(user.id),
        parse_mode="Markdown"
    )
    return ConversationHandler.END


async def open_admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not is_admin(user_id):
        await update.message.reply_text("⛔ عذراً، هذا القسم مخصص للإدارة فقط.")
        return ConversationHandler.END

    role = "مالك البوت 👑" if is_owner(user_id) else "أدمن 🛡"
    await update.message.reply_text(
        f"⚙️ **لوحة تحكم البوت**\n"
        f"صلاحيتك الحالية: **{role}**\n"
        f"اختر الإجراء المطلوب من الأزرار أدناه:",
        reply_markup=admin_panel_keyboard(user_id),
        parse_mode="Markdown"
    )
    return ConversationHandler.END


async def cancel_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    await update.message.reply_text(
        "❌ تم إلغاء العملية والعودة للقائمة الرئيسية.",
        reply_markup=user_main_keyboard(user_id)
    )
    return ConversationHandler.END


# ================= مسار طلب المحاضرات خطوة بخطوة =================
async def start_lectures_flow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    add_user(user.id, user.full_name, user.username)

    text = update.message.text.strip()
    # توحيد صيغة الكورس
    if "الاول" in text or "الأول" in text:
        course = "الكورس الاول"
    else:
        course = "الكورس الثاني"

    context.user_data["selected_course"] = course

    # جلب المواد المتاحة للتوضيح أو التحقق
    subjects = db_execute(
        "SELECT DISTINCT subject FROM lectures WHERE course = ?",
        (course,),
        fetchall=True
    )

    hint = ""
    if subjects:
        subj_list = " ، ".join([s[0] for s in subjects])
        hint = f"\n\n📌 المواد المتوفرة حالياً: ({subj_list})"

    await update.message.reply_text(
        f"اختر المادة{hint}\n\n(أرسل اسم المادة أو اكتب /cancel للإلغاء)"
    )
    return SELECTING_SUBJECT


async def receive_subject_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    subject_input = update.message.text.strip()
    course = context.user_data.get("selected_course", "الكورس الاول")

    # البحث عن المادة في قاعدة البيانات (مطابقة مرنة بدون حساسية لحالة الأحرف)
    row = db_execute(
        "SELECT DISTINCT subject FROM lectures WHERE course = ? AND LOWER(subject) = LOWER(?)",
        (course, subject_input),
        fetchone=True
    )

    if not row:
        await update.message.reply_text(
            "عذراً هذه المادة غير موجودة\n\n"
            "تأكد من كتابة اسم المادة بشكل صحيح وحاول مرة أخرى، أو أرسل /cancel للإلغاء."
        )
        return SELECTING_SUBJECT

    context.user_data["selected_subject"] = row[0]

    # جلب أرقام المحاضرات المتوفرة لهذه المادة
    nums = db_execute(
        "SELECT lecture_num FROM lectures WHERE course = ? AND subject = ? ORDER BY CAST(lecture_num AS INTEGER), lecture_num",
        (course, row[0]),
        fetchall=True
    )
    nums_hint = ""
    if nums:
        nums_hint = f"\n📑 أرقام المحاضرات المتوفرة: {', '.join([n[0] for n in nums])}"

    await update.message.reply_text(
        f"ارسل رقم المحاضرة{nums_hint}"
    )
    return SELECTING_LECTURE


async def receive_lecture_number(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lec_num = update.message.text.strip()
    course = context.user_data.get("selected_course")
    subject = context.user_data.get("selected_subject")

    row = db_execute(
        "SELECT link FROM lectures WHERE course = ? AND subject = ? AND lecture_num = ?",
        (course, subject, lec_num),
        fetchone=True
    )

    if not row:
        await update.message.reply_text(
            f"❌ عذراً، المحاضرة رقم ({lec_num}) غير متوفرة لمادة ({subject}).\n"
            "أرسل رقماً آخر أو أرسل /cancel للإلغاء."
        )
        return SELECTING_LECTURE

    lecture_link = row[0]
    await update.message.reply_text(
        f"✅ **تم العثور على المحاضرة:**\n"
        f"📚 المادة: {subject} ({course})\n"
        f"🔢 المحاضرة رقم: {lec_num}\n\n"
        f"🔗 رابط ملف المحاضرة في القناة:\n{lecture_link}",
        reply_markup=user_main_keyboard(update.effective_user.id),
        parse_mode="Markdown"
    )
    return ConversationHandler.END


# ================= معالجة أزرار لوحة التحكم =================
async def panel_button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if not is_admin(user_id):
        await query.edit_message_text("⛔ ليس لديك صلاحية الوصول.")
        return ConversationHandler.END

    data = query.data

    if data == "panel_broadcast":
        await query.message.reply_text(
            "📢 **وضع الإذاعة:**\nأرسل الآن الرسالة (نص، صورة، ملف، أو توجيه) ليتم إرسالها لجميع مستخدمي البوت.\n"
            "أرسل /cancel للإلغاء.",
            parse_mode="Markdown"
        )
        return ADMIN_BROADCAST

    elif data == "panel_add_admin":
        if not is_owner(user_id):
            await query.message.reply_text("⛔ هذه الميزة متاحة لمالك البوت فقط.")
            return ConversationHandler.END
        await query.message.reply_text("➕ أرسل الآيدي (Telegram User ID) للشخص الذي تريد رفعه كأدمن:")
        return ADMIN_ADD_ID

    elif data == "panel_del_admin":
        if not is_owner(user_id):
            await query.message.reply_text("⛔ هذه الميزة متاحة لمالك البوت فقط.")
            return ConversationHandler.END
        admins = db_execute("SELECT user_id FROM admins", fetchall=True)
        admins_str = "\n".join([f"- `{a[0]}`" for a in admins]) if admins else "لا يوجد أدمنية حالياً."
        await query.message.reply_text(
            f"➖ **الأدمنية الحاليون:**\n{admins_str}\n\nأرسل آيدي الأدمن الذي تريد إزالته:",
            parse_mode="Markdown"
        )
        return ADMIN_DEL_ID

    elif data == "panel_add_reply":
        await query.message.reply_text(
            "💬 **إضافة رد تلقائي جديد:**\n"
            "أرسل أولاً **الكلمة أو الجملة** التي سيكتبها المستخدم (مثلاً: جدول الامتحانات):",
            parse_mode="Markdown"
        )
        return ADMIN_ADD_REPLY_KEY

    elif data == "panel_del_reply":
        replies = db_execute("SELECT trigger_text FROM auto_replies", fetchall=True)
        if not replies:
            await query.message.reply_text("لا توجد ردود تلقائية مضافة حالياً.")
            return ConversationHandler.END
        list_str = "\n".join([f"- {r[0]}" for r in replies])
        await query.message.reply_text(
            f"🗑 **الردود التلقائية الحالية:**\n{list_str}\n\nأرسل الكلمة المفتاحية التي تريد حذف ردّها:"
        )
        return ADMIN_DEL_REPLY_KEY

    elif data == "panel_add_lec":
        await query.message.reply_text(
            "📚 **إضافة محاضرة جديدة:**\n"
            "أرسل اسم الكورس بالضبط: `الكورس الاول` أو `الكورس الثاني`",
            parse_mode="Markdown"
        )
        return ADMIN_ADD_LEC_COURSE

    elif data == "panel_del_lec":
        await query.message.reply_text(
            "🗑 **حذف محاضرة:**\n"
            "أرسل اسم الكورس: `الكورس الاول` أو `الكورس الثاني`",
            parse_mode="Markdown"
        )
        return ADMIN_DEL_LEC_COURSE

    elif data == "panel_list_info":
        subjects = db_execute("SELECT course, subject, COUNT(*) FROM lectures GROUP BY course, subject", fetchall=True)
        replies = db_execute("SELECT trigger_text FROM auto_replies", fetchall=True)

        subj_txt = "\n".join([f"• {s[0]} | {s[1]} ({s[2]} محاضرة)" for s in subjects]) or "لا توجد مواد مضافة."
        rep_txt = "\n".join([f"• {r[0]}" for r in replies]) or "لا توجد ردود مخصصة."

        await query.message.reply_text(
            f"📊 **إحصائيات ومحتوى البوت:**\n\n"
            f"📚 **المواد والمحاضرات:**\n{subj_txt}\n\n"
            f"💬 **الردود التلقائية:**\n{rep_txt}",
            parse_mode="Markdown"
        )
        return ConversationHandler.END

    return ConversationHandler.END


# ================= تنفيذ عمليات لوحة التحكم =================
async def do_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    users = db_execute("SELECT user_id FROM users", fetchall=True)
    total = len(users)
    sent = 0
    failed = 0

    status_msg = await update.message.reply_text(f"⏳ جاري إرسال الإذاعة إلى {total} مستخدم...")

    for (uid,) in users:
        try:
            await update.message.copy(chat_id=uid)
            sent += 1
            await asyncio.sleep(0.05)  # لتجنب حظر السبام من تيليجرام
        except Exception:
            failed += 1

    await status_msg.edit_text(
        f"✅ **تمت الإذاعة بنجاح!**\n"
        f"📨 وصلت إلى: {sent}\n"
        f"⚠️ فشل الإرسال (حظروا البوت): {failed}",
        parse_mode="Markdown"
    )
    return ConversationHandler.END


async def do_add_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        new_admin_id = int(update.message.text.strip())
        db_execute("INSERT OR IGNORE INTO admins (user_id) VALUES (?)", (new_admin_id,))
        await update.message.reply_text(f"✅ تم إضافة المستخدم `{new_admin_id}` كأدمن بنجاح.", parse_mode="Markdown")
    except ValueError:
        await update.message.reply_text("❌ يرجى إرسال أرقام الآيدي (ID) فقط.")
        return ADMIN_ADD_ID
    return ConversationHandler.END


async def do_del_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        target_id = int(update.message.text.strip())
        db_execute("DELETE FROM admins WHERE user_id = ?", (target_id,))
        await update.message.reply_text(f"✅ تم إزالة `{target_id}` من قائمة الأدمنية.", parse_mode="Markdown")
    except ValueError:
        await update.message.reply_text("❌ يرجى إرسال أرقام الآيدي (ID) فقط.")
        return ADMIN_DEL_ID
    return ConversationHandler.END


async def do_add_reply_key(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["new_reply_key"] = update.message.text.strip()
    await update.message.reply_text("✍️ الآن أرسل **نص الرد** الذي سيظهر للمستخدم عندما يكتب هذه الكلمة:", parse_mode="Markdown")
    return ADMIN_ADD_REPLY_VAL


async def do_add_reply_val(update: Update, context: ContextTypes.DEFAULT_TYPE):
    key = context.user_data.get("new_reply_key")
    val = update.message.text.strip()
    db_execute(
        "INSERT OR REPLACE INTO auto_replies (trigger_text, response_text) VALUES (?, ?)",
        (key, val)
    )
    await update.message.reply_text(f"✅ تم حفظ الرد التلقائي بنجاح!\nالكلمة: `{key}`", parse_mode="Markdown")
    return ConversationHandler.END


async def do_del_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    key = update.message.text.strip()
    db_execute("DELETE FROM auto_replies WHERE trigger_text = ?", (key,))
    await update.message.reply_text(f"✅ تم حذف الرد الخاص بـ `{key}`.", parse_mode="Markdown")
    return ConversationHandler.END


# إضافة محاضرة
async def do_add_lec_course(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    course = "الكورس الاول" if ("الاول" in txt or "الأول" in txt) else "الكورس الثاني"
    context.user_data["lec_course"] = course
    await update.message.reply_text(f"تم اختيار: **{course}**\nالآن أرسل **اسم المادة** (مثلاً: تشريح):", parse_mode="Markdown")
    return ADMIN_ADD_LEC_SUBJECT


async def do_add_lec_subject(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["lec_subject"] = update.message.text.strip()
    await update.message.reply_text("الآن أرسل **رقم المحاضرة** (مثلاً: 1):")
    return ADMIN_ADD_LEC_NUM


async def do_add_lec_num(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["lec_num"] = update.message.text.strip()
    await update.message.reply_text("الآن أرسل **رابط رسالة المحاضرة في القناة** (مثال: `https://t.me/channel_name/125`):", parse_mode="Markdown")
    return ADMIN_ADD_LEC_LINK


async def do_add_lec_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    course = context.user_data["lec_course"]
    subject = context.user_data["lec_subject"]
    num = context.user_data["lec_num"]
    link = update.message.text.strip()

    db_execute(
        "INSERT OR REPLACE INTO lectures (course, subject, lecture_num, link) VALUES (?, ?, ?, ?)",
        (course, subject, num, link)
    )
    await update.message.reply_text(
        f"✅ **تمت إضافة المحاضرة بنجاح!**\n"
        f"• الكورس: {course}\n"
        f"• المادة: {subject}\n"
        f"• الرقم: {num}\n"
        f"• الرابط: {link}",
        parse_mode="Markdown"
    )
    return ConversationHandler.END


# حذف محاضرة
async def do_del_lec_course(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    course = "الكورس الاول" if ("الاول" in txt or "الأول" in txt) else "الكورس الثاني"
    context.user_data["del_lec_course"] = course
    await update.message.reply_text("أرسل **اسم المادة**:")
    return ADMIN_DEL_LEC_SUBJECT


async def do_del_lec_subject(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["del_lec_subject"] = update.message.text.strip()
    await update.message.reply_text("أرسل **رقم المحاضرة** المراد حذفها:")
    return ADMIN_DEL_LEC_NUM


async def do_del_lec_num(update: Update, context: ContextTypes.DEFAULT_TYPE):
    course = context.user_data["del_lec_course"]
    subject = context.user_data["del_lec_subject"]
    num = update.message.text.strip()

    db_execute(
        "DELETE FROM lectures WHERE course = ? AND subject = ? AND lecture_num = ?",
        (course, subject, num)
    )
    await update.message.reply_text(f"✅ تم حذف المحاضرة رقم ({num}) من مادة ({subject}).")
    return ConversationHandler.END


# ================= الردود التلقائية المخصصة =================
async def handle_custom_replies(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    user = update.effective_user
    add_user(user.id, user.full_name, user.username)

    text = update.message.text.strip()
    row = db_execute(
        "SELECT response_text FROM auto_replies WHERE LOWER(trigger_text) = LOWER(?)",
        (text,),
        fetchone=True
    )
    if row:
        await update.message.reply_text(row[0])


# ================= تشغيل البوت =================
def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[
            MessageHandler(filters.Regex(r"^محاضرات الكورس (الاول|الأول|الثاني)$"), start_lectures_flow),
            CallbackQueryHandler(panel_button_handler, pattern=r"^panel_"),
        ],
        states={
            SELECTING_SUBJECT: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_subject_name)],
            SELECTING_LECTURE: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_lecture_number)],
            ADMIN_BROADCAST: [MessageHandler(filters.ALL & ~filters.COMMAND, do_broadcast)],
            ADMIN_ADD_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, do_add_admin)],
            ADMIN_DEL_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, do_del_admin)],
            ADMIN_ADD_REPLY_KEY: [MessageHandler(filters.TEXT & ~filters.COMMAND, do_add_reply_key)],
            ADMIN_ADD_REPLY_VAL: [MessageHandler(filters.TEXT & ~filters.COMMAND, do_add_reply_val)],
            ADMIN_DEL_REPLY_KEY: [MessageHandler(filters.TEXT & ~filters.COMMAND, do_del_reply)],
            ADMIN_ADD_LEC_COURSE: [MessageHandler(filters.TEXT & ~filters.COMMAND, do_add_lec_course)],
            ADMIN_ADD_LEC_SUBJECT: [MessageHandler(filters.TEXT & ~filters.COMMAND, do_add_lec_subject)],
            ADMIN_ADD_LEC_NUM: [MessageHandler(filters.TEXT & ~filters.COMMAND, do_add_lec_num)],
            ADMIN_ADD_LEC_LINK: [MessageHandler(filters.TEXT & ~filters.COMMAND, do_add_lec_link)],
            ADMIN_DEL_LEC_COURSE: [MessageHandler(filters.TEXT & ~filters.COMMAND, do_del_lec_course)],
            ADMIN_DEL_LEC_SUBJECT: [MessageHandler(filters.TEXT & ~filters.COMMAND, do_del_lec_subject)],
            ADMIN_DEL_LEC_NUM: [MessageHandler(filters.TEXT & ~filters.COMMAND, do_del_lec_num)],
        },
        fallbacks=[CommandHandler("cancel", cancel_action)],
        allow_reentry=True,
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", open_admin_panel))
    app.add_handler(MessageHandler(filters.Regex(r"^⚙️ لوحة التحكم$"), open_admin_panel))
    app.add_handler(conv_handler)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_custom_replies))

    print("Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()

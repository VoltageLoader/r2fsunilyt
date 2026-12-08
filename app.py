import io
import os
import re
import threading
import time
import urllib.parse

from flask import Flask
import telebot
from telebot import types
from pymongo import MongoClient, ASCENDING
from pymongo.errors import DuplicateKeyError

try:
    import qrcode
    HAS_QRCODE = True
except Exception:
    HAS_QRCODE = False


# ============================================================
# CONFIGURATION
# ============================================================

TOKEN = os.environ.get("BOT_TOKEN")
MONGODB_URI = os.environ.get("MONGODB_URI")

if not TOKEN:
    raise ValueError("BOT_TOKEN ENVIRONMENT VARIABLE IS NOT SET")

if not MONGODB_URI:
    raise ValueError("MONGODB_URI ENVIRONMENT VARIABLE IS NOT SET")


ADMIN_ID = 6795305850
UPI_ID = "8905094188@ybl"
UPI_NAME = "NEXA CYBER"
OWNER_USERNAME = "R2FSUNILYT"
CHANNEL_LINK = "https://t.me/+YBATwAPAGSBjNjg1"

ANDROID_PLANS = [
    ("⏱ 6 HOUR - ₹45", "6 Hour", 45),
    ("⏱ 1 DAY - ₹120", "1 Day", 120),
    ("⏱ 2 DAY - ₹180", "2 Day", 180),
    ("⏱ 3 DAY - ₹250", "3 Day", 250),
    ("⏱ 7 DAY - ₹450", "7 Day", 450),
    ("⏱ 15 DAY - ₹650", "15 Day", 650),
    ("⏱ 30 DAY - ₹799", "30 Day", 799),
    ("🏆 SEASON - ₹1199", "Season", 1199),
]

IOS_PLANS = [
    ("⏱ 1 DAY - ₹170", "1 Day", 170),
    ("⏱ 7 DAY - ₹699", "7 Day", 699),
    ("⏱ 30 DAY - ₹1599", "30 Day", 1599),
]

ANDROID_DURATIONS = [dur for _, dur, _ in ANDROID_PLANS]
IOS_DURATIONS = [dur for _, dur, _ in IOS_PLANS]


bot = telebot.TeleBot(TOKEN)


# ============================================================
# MONGODB DATABASE
# ============================================================

try:
    mongo_client = MongoClient(
        MONGODB_URI,
        serverSelectionTimeoutMS=10000,
        connectTimeoutMS=10000,
        socketTimeoutMS=10000,
    )

    mongo_client.admin.command("ping")

    db = mongo_client["r2f_bot"]

    keys_collection = db["keys_table"]
    orders_collection = db["orders"]
    counters_collection = db["counters"]
    loaders_collection = db["loaders_table"]
    blocked_collection = db["blocked_users"]
    users_collection = db["users_table"]

    keys_collection.create_index(
        [("license_key", ASCENDING)],
        unique=True,
        name="unique_license_key",
    )

    keys_collection.create_index(
        [("platform", ASCENDING), ("duration", ASCENDING), ("status", ASCENDING)]
    )

    keys_collection.create_index(
        [("assigned_to", ASCENDING), ("status", ASCENDING)]
    )

    orders_collection.create_index(
        [("user_id", ASCENDING)]
    )

    loaders_collection.create_index(
        [("loader_key", ASCENDING)],
        unique=True,
        name="unique_loader_key",
    )

    blocked_collection.create_index(
        [("user_id", ASCENDING)],
        unique=True,
        name="unique_blocked_user",
    )

    users_collection.create_index(
        [("user_id", ASCENDING)],
        unique=True,
        name="unique_user_id",
    )

    print("MONGODB CONNECTED SUCCESSFULLY!")

except Exception as e:
    raise RuntimeError(f"MONGODB CONNECTION FAILED: {e}")


# ============================================================
# MONGODB AUTO INTEGER ID
# ============================================================

def get_next_id(sequence_name):
    result = counters_collection.find_one_and_update(
        {"_id": sequence_name},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=True,
    )
    return result["seq"]


# ============================================================
# HELPER: PARSE DURATION TO SECONDS
# ============================================================

def parse_duration_seconds(duration_str):
    try:
        cleaned = duration_str.strip().lower()
        if "season" in cleaned:
            return 60 * 86400
        parts = cleaned.split()
        num = int(parts[0])
        unit = parts[1]
        if "hour" in unit:
            return num * 3600
        elif "day" in unit:
            return num * 86400
    except Exception:
        pass
    return 86400


# ============================================================
# HELPER: BUILD QR PHOTO / FALLBACK URL
# ============================================================

def build_qr_payload(upi_url, tag="qr"):
    if HAS_QRCODE:
        qr_img = qrcode.make(upi_url)
        bio = io.BytesIO()
        qr_img.save(bio, format="PNG")
        bio.seek(0)
        bio.name = f"{tag}.png"
        return bio
    return f"https://api.qrserver.com/v1/create-qr-code/?size=300x300&data={urllib.parse.quote(upi_url)}"


# ============================================================
# HELPER: SEND HOW TO BUY MP4 VIDEO
# ============================================================

def send_howtobuy_video(chat_id, platform):
    doc_key = f"howtobuy_{platform.lower()}"
    doc = loaders_collection.find_one({"loader_key": doc_key})
    if not doc or "file_id" not in doc:
        return
    try:
        bot.send_video(
            chat_id,
            video=doc["file_id"],
            caption=f"🎬 *HOW TO BUY {platform.upper()} KEY* • _Quick Guide_",
            parse_mode="Markdown",
        )
    except Exception:
        try:
            bot.send_document(
                chat_id,
                document=doc["file_id"],
                caption=f"🎬 *HOW TO BUY {platform.upper()} KEY* • _Quick Guide_",
                parse_mode="Markdown",
            )
        except Exception:
            pass


# ============================================================
# USER STATE & TRACKING
# ============================================================

user_states = {}
admin_reply_map = {}
user_last_notif = {}


# ============================================================
# HELPER: CHECK IF USER IS BLOCKED
# ============================================================

def is_blocked(user_id):
    if user_id == ADMIN_ID:
        return False
    return blocked_collection.find_one({"user_id": user_id}) is not None


# ============================================================
# HELPER: FORWARD MESSAGE TO ADMIN
# ============================================================

def forward_message_to_admin(message):
    try:
        user = message.from_user
        user_id = user.id
        if is_blocked(user_id):
            return

        users_collection.update_one(
            {"user_id": user_id},
            {"$set": {"user_id": user_id, "username": user.username, "first_name": user.first_name}},
            upsert=True,
        )

        current_time = time.time()

        if user_id not in user_last_notif or (current_time - user_last_notif[user_id]) > 86400:
            user_last_notif[user_id] = current_time
            username = f"@{user.username}" if user.username else "NO USERNAME"
            first_name = user.first_name if user.first_name else "USER"
            info_text = (
                f"📩 *INCOMING USER PING* ⚡\n"
                f"├ *Name:* {first_name}\n"
                f"├ *ID:* `{user_id}`\n"
                f"└ *Handle:* {username}"
            )
            sent_info = bot.send_message(ADMIN_ID, info_text, parse_mode="Markdown")
            admin_reply_map[sent_info.message_id] = user_id

        sent_forward = bot.forward_message(ADMIN_ID, message.chat.id, message.id)
        admin_reply_map[sent_forward.message_id] = user_id
    except Exception as e:
        print(f"ERROR FORWARDING MESSAGE TO ADMIN: {e}")


# ============================================================
# BACKGROUND WORKER
# ============================================================

def send_timeout_failed_message(chat_id, user_id, order_id):
    time.sleep(300)
    try:
        row = orders_collection.find_one({"id": order_id}, {"status": 1})
        if row and row.get("status") in ["pending", "pending_admin"]:
            try:
                bot.send_message(
                    chat_id,
                    f"⏳ *SESSION TIMED OUT*\n"
                    f"Order window closed after 5 mins.\n"
                    f"Restart anytime or ping @{OWNER_USERNAME} ⚡",
                    parse_mode="Markdown",
                    reply_markup=get_platform_keyboard(user_id),
                )
            except Exception:
                pass
    except Exception as e:
        print(f"TIMEOUT WORKER ERROR: {e}")


# ============================================================
# KEYBOARDS (COMPACT & UNIQUE)
# ============================================================

def get_platform_keyboard(user_id=None):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("🤖 ANDROID"),
        types.KeyboardButton("🍏 iOS"),
    )
    if user_id == ADMIN_ID:
        markup.add(
            types.KeyboardButton("👑 SUPER ADMIN"),
            types.KeyboardButton("📢 BROADCAST"),
        )
    markup.add(types.KeyboardButton("💬 CONTACT SUPPORT"))
    return markup


def get_android_main_keyboard(user_id=None):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("🛒 PURCHASE KEY"),
        types.KeyboardButton("🔐 MY KEYS"),
    )
    if user_id == ADMIN_ID:
        markup.add(types.KeyboardButton("🔑 GENERATE KEY"))
    markup.add(
        types.KeyboardButton("♻️ APK & SETUP"),
        types.KeyboardButton("🔙 BACK"),
    )
    return markup


def get_ios_main_keyboard(user_id=None):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("🛒 PURCHASE KEY (iOS)"),
        types.KeyboardButton("🔐 MY KEYS"),
    )
    markup.add(
        types.KeyboardButton("📥 DOWNLOAD LINK"),
        types.KeyboardButton("🔙 BACK"),
    )
    return markup


def get_super_admin_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("⚡ QR CODE MANAGER"),
        types.KeyboardButton("📂 ANDROID MANAGER"),
    )
    markup.add(
        types.KeyboardButton("🍏 iOS MANAGER"),
        types.KeyboardButton("🔙 BACK"),
    )
    return markup


def get_android_manager_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("Upload APK"),
        types.KeyboardButton("Video Set-Up"),
        types.KeyboardButton("Upload How To Buy"),
        types.KeyboardButton("Add Key"),
        types.KeyboardButton("Delete Key"),
        types.KeyboardButton("📦 Stock"),
        types.KeyboardButton("🔙 BACK"),
    )
    return markup


def get_ios_manager_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("Upload APK"),
        types.KeyboardButton("Video Set-Up"),
        types.KeyboardButton("Upload How To Buy"),
        types.KeyboardButton("Add Key"),
        types.KeyboardButton("Delete Key"),
        types.KeyboardButton("📦 iOS Stock"),
        types.KeyboardButton("🔙 BACK"),
    )
    return markup


def get_qr_manager_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("🖼️ CHANGE UPI QR"),
        types.KeyboardButton("🎨 GENERATE CUSTOM QR"),
        types.KeyboardButton("🔄 RESET QR"),
        types.KeyboardButton("🔙 BACK"),
    )
    return markup


def get_android_loader_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("⚙️ VOLTAGE LOADER"),
        types.KeyboardButton("🚀 VIP LOADER"),
        types.KeyboardButton("💎 NICE X NEXA"),
        types.KeyboardButton("⚡ NICE X NEXA SERVER"),
        types.KeyboardButton("🔙 BACK"),
    )
    return markup


def get_ios_loader_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add(
        types.KeyboardButton("🍏 WIN iOS"),
        types.KeyboardButton("👑 KING iOS"),
        types.KeyboardButton("🔙 BACK"),
    )
    return markup


def get_delete_options_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add(
        types.KeyboardButton("🗑️ DELETE SINGLE KEY"),
        types.KeyboardButton("🗑️ DELETE ALL KEYS"),
        types.KeyboardButton("💥 DELETE ALL PLATFORM KEYS"),
        types.KeyboardButton("🔙 BACK"),
    )
    return markup


def get_durations_reply_keyboard(durations):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    for d in durations:
        markup.add(types.KeyboardButton(f"⏱ {d}"))
    markup.add(types.KeyboardButton("🔙 BACK"))
    return markup


def get_key_method_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add(
        types.KeyboardButton("➕ ADD SINGLE KEY"),
        types.KeyboardButton("📦 ADD BULK KEYS"),
        types.KeyboardButton("🔙 BACK"),
    )
    return markup


def get_support_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("📞 CONTACT OWNER"),
        types.KeyboardButton("🔚 BACK"),
    )
    return markup


def get_back_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add(types.KeyboardButton("🔚 BACK"))
    return markup


def get_payment_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add(types.KeyboardButton("❌ ORDER CANCEL"))
    return markup


# ============================================================
# START COMMAND
# ============================================================

@bot.message_handler(commands=["start"])
def send_welcome(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return

    if user_id in user_states:
        del user_states[user_id]

    users_collection.update_one(
        {"user_id": user_id},
        {"$set": {"user_id": user_id, "username": message.from_user.username, "first_name": message.from_user.first_name}},
        upsert=True,
    )

    welcome_text = (
        "💎 *R2F VAULT • INSTANT ACCESS* ⚡\n"
        "_Low-latency delivery • Direct support • Verified stock_\n\n"
        "👇 *Pick your device platform:*"
    )
    bot.send_message(message.chat.id, welcome_text, parse_mode="Markdown", reply_markup=get_platform_keyboard(user_id))


# ============================================================
# DIRECT BLOCK & UNBLOCK BY USER ID (ADMIN)
# ============================================================

@bot.message_handler(commands=["block"])
def cmd_block_user(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").strip().split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "⚠️ Format: `/block <user_id>`", parse_mode="Markdown")
        return
    target_id = int(parts[1])
    if target_id == ADMIN_ID:
        bot.reply_to(message, "🛡️ Admin account cannot be restricted.")
        return
    blocked_collection.update_one({"user_id": target_id}, {"$set": {"user_id": target_id}}, upsert=True)
    bot.reply_to(message, f"🚫 *ACCESS REVOKED* — `{target_id}` added to blacklist.", parse_mode="Markdown")


@bot.message_handler(commands=["unblock"])
def cmd_unblock_user(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").strip().split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "⚠️ Format: `/unblock <user_id>`", parse_mode="Markdown")
        return
    target_id = int(parts[1])
    res = blocked_collection.delete_one({"user_id": target_id})
    if res.deleted_count > 0:
        bot.reply_to(message, f"🔓 *ACCESS RESTORED* — `{target_id}` removed from blacklist.", parse_mode="Markdown")
    else:
        bot.reply_to(message, f"ℹ️ `{target_id}` is not currently blocked.", parse_mode="Markdown")


# ============================================================
# PLATFORM SELECTION & BACK BUTTONS
# ============================================================

@bot.message_handler(func=lambda message: message.text in ["🔙 BACK", "🔚 BACK"])
def handle_platform_back(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return

    if user_id == ADMIN_ID and user_id in user_states:
        state = user_states[user_id]
        st_type = state.get("type")
        if st_type in ["waiting_upi_qr_photo", "waiting_custom_qr_amount"]:
            user_states[ADMIN_ID] = {"type": "qr_manager"}
            bot.send_message(message.chat.id, "⚡ *QR CODE STUDIO*", parse_mode="Markdown", reply_markup=get_qr_manager_reply_keyboard())
            return
        elif st_type in ["waiting_loader_apk", "waiting_loader_video", "waiting_howtobuy_video", "waiting_select_apk_loader", "waiting_select_video_loader", "delete_menu_choice", "waiting_delete_single_key", "waiting_delete_all_select_dur", "view_stock_select_dur"]:
            user_states[ADMIN_ID] = {"type": "android_manager"}
            bot.send_message(message.chat.id, "📂 *ANDROID CONSOLE*", parse_mode="Markdown", reply_markup=get_android_manager_reply_keyboard())
            return
        elif st_type in ["waiting_ios_download_link", "waiting_ios_video_link", "waiting_ios_howtobuy_video", "waiting_select_ios_link_loader", "waiting_select_ios_video_loader", "ios_delete_menu_choice", "waiting_ios_delete_single_key", "waiting_ios_delete_all_select_dur", "ios_view_stock_select_dur"]:
            user_states[ADMIN_ID] = {"type": "ios_manager"}
            bot.send_message(message.chat.id, "🍏 *iOS CONSOLE*", parse_mode="Markdown", reply_markup=get_ios_manager_reply_keyboard())
            return
        elif st_type in ["waiting_single_key", "waiting_bulk_keys", "waiting_key_method", "waiting_select_android_key_dur", "waiting_select_ios_key_dur"]:
            platform = state.get("platform", "android")
            if platform == "ios":
                user_states[ADMIN_ID] = {"type": "ios_manager"}
                bot.send_message(message.chat.id, "🍏 *iOS CONSOLE*", parse_mode="Markdown", reply_markup=get_ios_manager_reply_keyboard())
            else:
                user_states[ADMIN_ID] = {"type": "android_manager"}
                bot.send_message(message.chat.id, "📂 *ANDROID CONSOLE*", parse_mode="Markdown", reply_markup=get_android_manager_reply_keyboard())
            return
        elif st_type in ["qr_manager", "android_manager", "ios_manager"]:
            del user_states[ADMIN_ID]
            bot.send_message(message.chat.id, "👑 *COMMAND DECK*", parse_mode="Markdown", reply_markup=get_super_admin_reply_keyboard())
            return

    if user_id in user_states:
        if "qr_msg_id" in user_states[user_id]:
            try:
                bot.delete_message(message.chat.id, user_states[user_id]["qr_msg_id"])
            except Exception:
                pass
        del user_states[user_id]

    bot.send_message(message.chat.id, "🧭 *MAIN HUB* — Choose a platform:", parse_mode="Markdown", reply_markup=get_platform_keyboard(user_id))


@bot.message_handler(func=lambda message: message.text == "🤖 ANDROID")
def handle_android_platform(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return
    send_howtobuy_video(message.chat.id, "android")
    bot.send_message(message.chat.id, "🤖 *ANDROID BAY* — Keys, APKs & setup:", parse_mode="Markdown", reply_markup=get_android_main_keyboard(user_id))


@bot.message_handler(func=lambda message: message.text == "🍏 iOS")
def handle_ios_platform(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return
    send_howtobuy_video(message.chat.id, "ios")
    bot.send_message(message.chat.id, "🍏 *iOS BAY* — Loaders & passes:", parse_mode="Markdown", reply_markup=get_ios_main_keyboard(user_id))


# ============================================================
# BROADCAST FEATURE HANDLER (ADMIN)
# ============================================================

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and message.text == "📢 BROADCAST")
def broadcast_prompt(message):
    user_states[ADMIN_ID] = {"type": "waiting_broadcast_message"}
    bot.send_message(
        message.chat.id,
        "📢 *GLOBAL DISPATCH*\n\nDrop any text, photo, video, or post to push to all members:",
        parse_mode="Markdown",
        reply_markup=get_back_reply_keyboard(),
    )


# ============================================================
# GENERATE KEY MENU HANDLER (FOR ADMIN)
# ============================================================

@bot.message_handler(func=lambda message: message.text == "🔑 GENERATE KEY")
def handle_gen_key_menu(message):
    user_id = message.from_user.id
    if user_id != ADMIN_ID:
        return

    markup = types.InlineKeyboardMarkup(row_width=2)
    for d in ANDROID_DURATIONS:
        cb_val = d.replace(" ", "_")
        markup.add(types.InlineKeyboardButton(f"⏱ {d.upper()}", callback_data=f"genkey_android_{cb_val}"))

    bot.send_message(message.chat.id, "🔑 *INSTANT KEY DRAW (ANDROID)*\n\nPick a duration slot:", parse_mode="Markdown", reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("genkey_"))
def handle_genkey_callback(call):
    user_id = call.from_user.id
    if user_id != ADMIN_ID:
        bot.answer_callback_query(call.id, "🔒 Admin only.", show_alert=True)
        return

    parts = call.data.split("_")
    platform = parts[1]
    duration = "_".join(parts[2:]).replace("_", " ")
    bot.answer_callback_query(call.id)

    query_filter = {"platform": platform, "duration": duration, "status": "unused"}
    key_row = keys_collection.find_one_and_update(
        query_filter,
        {"$set": {"status": "used", "assigned_to": user_id, "assigned_at": time.time()}},
        return_document=True,
    )

    if not key_row:
        bot.send_message(
            call.message.chat.id,
            f"🪫 *EMPTY SLOT* — Zero unused *{duration}* keys left on *{platform.upper()}*.",
            parse_mode="Markdown",
        )
        return

    kid = key_row["id"]
    license_key = key_row["license_key"]

    bot.send_message(
        call.message.chat.id,
        f"🎟️ *KEY CLAIMED*\n"
        f"├ *Slot:* `{kid}` • *{platform.upper()}*\n"
        f"├ *Validity:* *{duration}*\n"
        f"└ *Token:* `{license_key}`",
        parse_mode="Markdown",
    )


# ============================================================
# SUPER ADMIN PANEL & REPLY MENU MANAGERS
# ============================================================

@bot.message_handler(func=lambda message: message.text == "👑 SUPER ADMIN")
def super_admin_panel(message):
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, "🔒 Restricted zone.")
        return
    bot.send_message(message.chat.id, "👑 *COMMAND DECK*\n\nSelect a subsystem:", parse_mode="Markdown", reply_markup=get_super_admin_reply_keyboard())


@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and message.text == "⚡ QR CODE MANAGER")
def sa_qr_manager_handler(message):
    user_states[ADMIN_ID] = {"type": "qr_manager"}
    bot.send_message(message.chat.id, "⚡ *QR CODE STUDIO*\n\nManage static QR, custom amounts, or auto-reset:", parse_mode="Markdown", reply_markup=get_qr_manager_reply_keyboard())


@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and message.text == "📂 ANDROID MANAGER")
def sa_android_manager_handler(message):
    user_states[ADMIN_ID] = {"type": "android_manager"}
    bot.send_message(message.chat.id, "📂 *ANDROID CONSOLE*", parse_mode="Markdown", reply_markup=get_android_manager_reply_keyboard())


@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and message.text == "🍏 iOS MANAGER")
def sa_ios_manager_handler(message):
    user_states[ADMIN_ID] = {"type": "ios_manager"}
    bot.send_message(message.chat.id, "🍏 *iOS CONSOLE*", parse_mode="Markdown", reply_markup=get_ios_manager_reply_keyboard())


# ============================================================
# ADMIN REPLY MENU TEXT ROUTING & STATE INPUT
# ============================================================

@bot.message_handler(
    func=lambda message:
        message.from_user.id == ADMIN_ID
        and message.from_user.id in user_states,
    content_types=["text", "document", "photo", "video", "audio", "voice"],
)
def handle_admin_state_input(message):
    user_id = message.from_user.id
    state = user_states[user_id]
    action_type = state["type"]
    text = (message.text or "").strip()

    if text in ["🔚 BACK", "🔙 BACK"]:
        handle_platform_back(message)
        return

    if action_type == "qr_manager":
        if text == "🖼️ CHANGE UPI QR":
            user_states[ADMIN_ID] = {"type": "waiting_upi_qr_photo"}
            bot.send_message(message.chat.id, "🖼️ *SET STATIC QR*\n\nSend a crisp QR image (`.jpg` / `.png`):", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        elif text == "🎨 GENERATE CUSTOM QR":
            user_states[ADMIN_ID] = {"type": "waiting_custom_qr_amount"}
            bot.send_message(message.chat.id, "🎨 *ONE-OFF AMOUNT QR*\n\nType INR amount (e.g. `120`, `450`):", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        elif text == "🔄 RESET QR":
            res = loaders_collection.delete_one({"loader_key": "static_upi_qr"})
            if res.deleted_count > 0:
                bot.send_message(
                    message.chat.id,
                    "♻️ *QR RESET TO DYNAMIC UPI*\nStatic QR cleared — dynamic per-order UPI QR is active now.",
                    parse_mode="Markdown",
                    reply_markup=get_qr_manager_reply_keyboard(),
                )
            else:
                bot.send_message(
                    message.chat.id,
                    "ℹ️ *ALREADY DYNAMIC*\nNo custom static QR was stored; dynamic per-order QR is live.",
                    parse_mode="Markdown",
                    reply_markup=get_qr_manager_reply_keyboard(),
                )
        return

    if action_type == "android_manager":
        if text == "Upload APK":
            user_states[ADMIN_ID] = {"type": "waiting_select_apk_loader"}
            bot.send_message(message.chat.id, "📂 *APK TARGET* — Pick loader:", parse_mode="Markdown", reply_markup=get_android_loader_reply_keyboard())
        elif text == "Video Set-Up":
            user_states[ADMIN_ID] = {"type": "waiting_select_video_loader"}
            bot.send_message(message.chat.id, "📺 *GUIDE LINK TARGET* — Pick loader:", parse_mode="Markdown", reply_markup=get_android_loader_reply_keyboard())
        elif text == "Upload How To Buy":
            user_states[ADMIN_ID] = {"type": "waiting_howtobuy_video", "platform": "android"}
            bot.send_message(message.chat.id, "🎬 *ANDROID BUY GUIDE*\n\nSend `.mp4` walkthrough video:", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        elif text == "Add Key":
            user_states[ADMIN_ID] = {"type": "waiting_select_android_key_dur", "platform": "android"}
            markup = types.InlineKeyboardMarkup(row_width=2)
            for d in ANDROID_DURATIONS:
                markup.add(types.InlineKeyboardButton(f"⏱ {d}", callback_data=f"admindur_android_{d.replace(' ', '_')}"))
            bot.send_message(message.chat.id, "🔑 *RESTOCK ANDROID*\n\nPick plan duration:", parse_mode="Markdown", reply_markup=markup)
        elif text == "Delete Key":
            user_states[ADMIN_ID] = {"type": "delete_menu_choice", "platform": "android"}
            bot.send_message(message.chat.id, "🪣 *PURGE ANDROID KEYS*\n\nChoose scope:", parse_mode="Markdown", reply_markup=get_delete_options_reply_keyboard())
        elif text == "📦 Stock":
            user_states[ADMIN_ID] = {"type": "view_stock_select_dur", "platform": "android"}
            markup = types.InlineKeyboardMarkup(row_width=2)
            for d in ANDROID_DURATIONS:
                markup.add(types.InlineKeyboardButton(f"⏱ {d}", callback_data=f"admstock_android_{d.replace(' ', '_')}"))
            bot.send_message(message.chat.id, "📦 *ANDROID INVENTORY*\n\nPick plan duration:", parse_mode="Markdown", reply_markup=markup)
        return

    if action_type == "ios_manager":
        if text == "Upload APK":
            user_states[ADMIN_ID] = {"type": "waiting_select_ios_link_loader"}
            bot.send_message(message.chat.id, "📥 *iOS BUILD LINK* — Pick loader:", parse_mode="Markdown", reply_markup=get_ios_loader_reply_keyboard())
        elif text == "Video Set-Up":
            user_states[ADMIN_ID] = {"type": "waiting_select_ios_video_loader"}
            bot.send_message(message.chat.id, "📺 *iOS GUIDE LINK* — Pick loader:", parse_mode="Markdown", reply_markup=get_ios_loader_reply_keyboard())
        elif text == "Upload How To Buy":
            user_states[ADMIN_ID] = {"type": "waiting_ios_howtobuy_video", "platform": "ios"}
            bot.send_message(message.chat.id, "🎬 *iOS BUY GUIDE*\n\nSend `.mp4` walkthrough video:", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        elif text == "Add Key":
            user_states[ADMIN_ID] = {"type": "waiting_select_ios_key_dur", "platform": "ios"}
            markup = types.InlineKeyboardMarkup(row_width=2)
            for d in IOS_DURATIONS:
                markup.add(types.InlineKeyboardButton(f"⏱ {d}", callback_data=f"admindur_ios_{d.replace(' ', '_')}"))
            bot.send_message(message.chat.id, "🔑 *RESTOCK iOS*\n\nPick plan duration:", parse_mode="Markdown", reply_markup=markup)
        elif text == "Delete Key":
            user_states[ADMIN_ID] = {"type": "ios_delete_menu_choice", "platform": "ios"}
            bot.send_message(message.chat.id, "🪣 *PURGE iOS KEYS*\n\nChoose scope:", parse_mode="Markdown", reply_markup=get_delete_options_reply_keyboard())
        elif text == "📦 iOS Stock":
            user_states[ADMIN_ID] = {"type": "ios_view_stock_select_dur", "platform": "ios"}
            markup = types.InlineKeyboardMarkup(row_width=2)
            for d in IOS_DURATIONS:
                markup.add(types.InlineKeyboardButton(f"⏱ {d}", callback_data=f"admstock_ios_{d.replace(' ', '_')}"))
            bot.send_message(message.chat.id, "📦 *iOS INVENTORY*\n\nPick plan duration:", parse_mode="Markdown", reply_markup=markup)
        return

    if action_type in ["waiting_howtobuy_video", "waiting_ios_howtobuy_video"]:
        platform = state["platform"]
        file_id = None
        if message.video:
            file_id = message.video.file_id
        elif message.document and (message.document.file_name or "").lower().endswith(".mp4"):
            file_id = message.document.file_id

        if not file_id:
            bot.reply_to(message, "🎬 Drop a valid `.mp4` video file.")
            return

        loaders_collection.update_one(
            {"loader_key": f"howtobuy_{platform}"},
            {"$set": {"file_id": file_id}},
            upsert=True,
        )
        bot.reply_to(
            message,
            f"🎬 *GUIDE LOCKED ({platform.upper()})* — Ready for users.",
            parse_mode="Markdown",
        )
        return

    if action_type in ["delete_menu_choice", "ios_delete_menu_choice"]:
        platform = state["platform"]
        if text == "🗑️ DELETE SINGLE KEY":
            state_key = "waiting_delete_single_key" if platform == "android" else "waiting_ios_delete_single_key"
            user_states[ADMIN_ID] = {"type": state_key, "platform": platform}
            bot.send_message(
                message.chat.id,
                f"🎯 *REMOVE KEY ({platform.upper()})*\n\nPaste exact key string to wipe:",
                parse_mode="Markdown",
                reply_markup=get_back_reply_keyboard(),
            )
        elif text == "🗑️ DELETE ALL KEYS":
            user_states[ADMIN_ID] = {"type": "waiting_delete_all_select_dur", "platform": platform}
            durations = ANDROID_DURATIONS if platform == "android" else IOS_DURATIONS
            bot.send_message(
                message.chat.id,
                f"🧹 *WIPE TIER ({platform.upper()})*\n\nSelect duration tier to clear:",
                parse_mode="Markdown",
                reply_markup=get_durations_reply_keyboard(durations),
            )
        elif text == "💥 DELETE ALL PLATFORM KEYS":
            res = keys_collection.delete_many({"platform": platform})
            bot.send_message(
                message.chat.id,
                f"💥 *PLATFORM WIPED ({platform.upper()})*\nRemoved `{res.deleted_count}` keys.",
                parse_mode="Markdown",
            )
        return

    if action_type in ["waiting_delete_single_key", "waiting_ios_delete_single_key"]:
        platform = state["platform"]
        res = keys_collection.delete_one({"platform": platform, "license_key": text})
        if res.deleted_count > 0:
            bot.reply_to(
                message,
                f"🧹 *WIPED* — `{text}` removed.",
                parse_mode="Markdown",
            )
        else:
            bot.reply_to(
                message,
                f"🔍 *NO MATCH* — `{text}` not found under `{platform}`.",
                parse_mode="Markdown",
            )
        return

    if action_type == "waiting_delete_all_select_dur":
        platform = state["platform"]
        if text.startswith("⏱ ") or text.startswith("🏆 "):
            dur = text.replace("⏱ ", "").replace("🏆 ", "")
            res = keys_collection.delete_many({"platform": platform, "duration": dur})
            bot.send_message(
                message.chat.id,
                f"🧹 *TIER CLEARED*\n"
                f"├ *Platform:* `{platform.upper()}`\n"
                f"├ *Tier:* `{dur}`\n"
                f"└ *Removed:* `{res.deleted_count}`",
                parse_mode="Markdown",
            )
        return

    if action_type in ["waiting_select_apk_loader", "waiting_select_video_loader"]:
        loader_map = {
            "⚙️ VOLTAGE LOADER": "voltage_loader",
            "🚀 VIP LOADER": "vip_loader",
            "💎 NICE X NEXA": "nicexnexa",
            "⚡ NICE X NEXA SERVER": "nicexnexaserver",
        }
        if text in loader_map:
            l_key = loader_map[text]
            if action_type == "waiting_select_apk_loader":
                user_states[ADMIN_ID] = {"type": "waiting_loader_apk", "loader_key": l_key}
                bot.send_message(message.chat.id, f"📂 *{text}* — Send `.apk` file:", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
            else:
                user_states[ADMIN_ID] = {"type": "waiting_loader_video", "loader_key": l_key}
                bot.send_message(message.chat.id, f"📺 *{text}* — Paste setup video URL:", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        return

    if action_type in ["waiting_select_ios_link_loader", "waiting_select_ios_video_loader"]:
        ios_map = {
            "🍏 WIN iOS": "win_ios",
            "👑 KING iOS": "king_ios",
        }
        if text in ios_map:
            l_key = ios_map[text]
            if action_type == "waiting_select_ios_link_loader":
                user_states[ADMIN_ID] = {"type": "waiting_ios_download_link", "loader_key": l_key}
                bot.send_message(message.chat.id, f"📥 *{text}* — Paste install/download URL:", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
            else:
                user_states[ADMIN_ID] = {"type": "waiting_ios_video_link", "loader_key": l_key}
                bot.send_message(message.chat.id, f"📺 *{text}* — Paste setup video URL:", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        return

    if action_type == "waiting_key_method":
        platform = state["platform"]
        duration = state["duration"]
        if text == "➕ ADD SINGLE KEY":
            user_states[ADMIN_ID] = {"type": "waiting_single_key", "platform": platform, "duration": duration}
            bot.send_message(message.chat.id, f"➕ *SINGLE KEY • {platform.upper()} ({duration})*\n\nSend one key:", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        elif text == "📦 ADD BULK KEYS":
            user_states[ADMIN_ID] = {"type": "waiting_bulk_keys", "platform": platform, "duration": duration}
            bot.send_message(message.chat.id, f"📦 *BULK IMPORT • {platform.upper()} ({duration})*\n\nPaste keys (one per line):", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        return

    if action_type == "waiting_broadcast_message":
        if text in ["🔚 BACK", "🔙 BACK"]:
            handle_platform_back(message)
            return

        users = list(users_collection.find({}, {"user_id": 1}))
        total_users = len(users)

        if total_users == 0:
            bot.reply_to(message, "📭 User list is empty.")
            return

        sent_count = 0
        fail_count = 0

        status_msg = bot.send_message(message.chat.id, f"📡 Pushing dispatch to `{total_users}` recipients...", parse_mode="Markdown")

        for u in users:
            uid = u["user_id"]
            if uid == ADMIN_ID or is_blocked(uid):
                continue
            try:
                bot.copy_message(chat_id=uid, from_chat_id=message.chat.id, message_id=message.id)
                sent_count += 1
                time.sleep(0.04)
            except Exception:
                fail_count += 1

        bot.edit_message_text(
            f"📡 *DISPATCH REPORT*\n"
            f"├ *Audience:* `{total_users}`\n"
            f"├ *Delivered:* `{sent_count}`\n"
            f"└ *Dropped:* `{fail_count}`",
            chat_id=message.chat.id,
            message_id=status_msg.message_id,
            parse_mode="Markdown",
        )
        return

    if action_type == "waiting_upi_qr_photo":
        if not message.photo:
            bot.reply_to(message, "🖼️ Send a photo of the QR code.")
            return
        file_id = message.photo[-1].file_id
        loaders_collection.update_one({"loader_key": "static_upi_qr"}, {"$set": {"file_id": file_id}}, upsert=True)
        bot.reply_to(message, "🖼️ *STATIC QR ACTIVE* — All checkout cards will use this QR.", parse_mode="Markdown")
        return

    if action_type == "waiting_custom_qr_amount":
        try:
            amount = int(text)
            if amount <= 0:
                raise ValueError("Invalid amount")
            unique_tr = f"R2FCUST{int(time.time())}"
            upi_url = f"upi://pay?pa={UPI_ID}&pn={UPI_NAME}&am={amount}.00&cu=INR&tr={unique_tr}"
            qr_payload = build_qr_payload(upi_url, f"custom_{amount}")
            bot.send_photo(
                message.chat.id,
                photo=qr_payload,
                caption=f"🎨 *CUSTOM QR • ₹{amount}*\n`{UPI_ID}`",
                parse_mode="Markdown",
            )
        except Exception:
            bot.reply_to(message, "🔢 Enter a valid positive number (e.g. `120`).")
        return

    if action_type == "waiting_loader_apk":
        loader_key = state["loader_key"]
        if not message.document:
            bot.reply_to(message, "📦 Attach an `.apk` document file.")
            return
        file_id = message.document.file_id
        file_name = message.document.file_name or "app.apk"
        loaders_collection.update_one({"loader_key": loader_key}, {"$set": {"file_id": file_id, "file_name": file_name}}, upsert=True)
        bot.reply_to(message, f"📦 *BUILD UPDATED* — `{file_name}` linked to *{loader_key.replace('_', ' ').upper()}*.", parse_mode="Markdown")
        return

    if action_type == "waiting_loader_video":
        loader_key = state["loader_key"]
        video_link = text
        if not video_link:
            bot.reply_to(message, "🔗 Send a valid video link.")
            return
        loaders_collection.update_one({"loader_key": loader_key}, {"$set": {"video_link": video_link}}, upsert=True)
        bot.reply_to(message, f"📺 *GUIDE LINK SAVED* — `{video_link}`", parse_mode="Markdown")
        return

    if action_type == "waiting_ios_download_link":
        loader_key = state["loader_key"]
        download_link = text
        if not download_link:
            bot.reply_to(message, "🔗 Send a valid iOS download URL.")
            return
        loaders_collection.update_one({"loader_key": f"ios_{loader_key}"}, {"$set": {"download_link": download_link}}, upsert=True)
        bot.reply_to(message, f"📥 *iOS LINK SAVED* — `{download_link}`", parse_mode="Markdown")
        return

    if action_type == "waiting_ios_video_link":
        loader_key = state["loader_key"]
        video_link = text
        if not video_link:
            bot.reply_to(message, "🔗 Send a valid iOS setup video URL.")
            return
        loaders_collection.update_one({"loader_key": f"ios_{loader_key}"}, {"$set": {"video_link": video_link}}, upsert=True)
        bot.reply_to(message, f"📺 *iOS GUIDE SAVED* — `{video_link}`", parse_mode="Markdown")
        return

    if text.startswith("/") or text in ["🤖 ANDROID", "🍏 iOS", "👑 SUPER ADMIN", "📢 BROADCAST", "💬 CONTACT SUPPORT"]:
        del user_states[user_id]
        return

    if action_type == "waiting_single_key":
        duration = state["duration"]
        platform = state.get("platform", "android")
        try:
            new_id = get_next_id("keys")
            keys_collection.insert_one({"id": new_id, "platform": platform, "duration": duration, "license_key": text, "status": "unused", "assigned_to": None})
            bot.reply_to(message, f"➕ *STORED ({platform.upper()} • {duration})*\n`{text}`", parse_mode="Markdown")
        except DuplicateKeyError:
            bot.reply_to(message, "♻️ *DUPLICATE* — Key already exists in vault.", parse_mode="Markdown")
        except Exception:
            bot.reply_to(message, "⚠️ Write failed while saving key.")

    elif action_type == "waiting_bulk_keys":
        duration = state["duration"]
        platform = state.get("platform", "android")
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        if not lines:
            bot.reply_to(message, "📭 No non-empty lines detected.")
            return

        added_count, duplicate_count = 0, 0
        for key in lines:
            try:
                existing = keys_collection.find_one({"platform": platform, "license_key": key})
                if existing:
                    duplicate_count += 1
                    continue

                new_id = get_next_id("keys")
                keys_collection.insert_one({
                    "id": new_id,
                    "platform": platform,
                    "duration": duration,
                    "license_key": key,
                    "status": "unused",
                    "assigned_to": None,
                })
                added_count += 1
            except DuplicateKeyError:
                duplicate_count += 1
            except Exception:
                pass

        bot.reply_to(
            message,
            f"📦 *IMPORT SUMMARY ({platform.upper()} • {duration})*\n"
            f"├ *Inserted:* `{added_count}`\n"
            f"└ *Skipped (Dup):* `{duplicate_count}`",
            parse_mode="Markdown",
        )


# ============================================================
# INLINE CALLBACKS FOR ADMIN DURATION SELECTION
# ============================================================

@bot.callback_query_handler(func=lambda call: call.data.startswith("admindur_"))
def handle_admin_duration_inline(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "🔒 Admin only.", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    parts = call.data.split("_")
    platform = parts[1]
    duration = "_".join(parts[2:]).replace("_", " ")

    user_states[ADMIN_ID] = {"type": "waiting_key_method", "platform": platform, "duration": duration}

    bot.send_message(
        call.message.chat.id,
        f"🎛️ *{platform.upper()} • {duration}*\nChoose single entry or bulk paste:",
        parse_mode="Markdown",
        reply_markup=get_key_method_reply_keyboard(),
    )


@bot.callback_query_handler(func=lambda call: call.data.startswith("admstock_"))
def handle_admin_stock_inline(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "🔒 Admin only.", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    parts = call.data.split("_")
    platform = parts[1]
    dur = "_".join(parts[2:]).replace("_", " ")

    unused_keys = list(keys_collection.find({"platform": platform, "duration": dur, "status": "unused"}, {"license_key": 1}))
    total_count = len(unused_keys)

    if total_count == 0:
        bot.send_message(call.message.chat.id, f"🪫 *ZERO STOCK* — `{platform.upper()}` / `{dur}`", parse_mode="Markdown")
        return

    keys_text_list = [f"{idx}. `{k_doc['license_key']}`" for idx, k_doc in enumerate(unused_keys, 1)]

    chunk_size = 30
    for i in range(0, total_count, chunk_size):
        chunk = keys_text_list[i:i + chunk_size]
        chunk_str = "\n".join(chunk)
        msg_content = (
            f"📦 *VAULT STOCK ({platform.upper()} • {dur})* — `{total_count}` left\n\n"
            f"{chunk_str}"
        )
        bot.send_message(call.message.chat.id, msg_content, parse_mode="Markdown")


# ============================================================
# REPLY MENUS (ANDROID & iOS)
# ============================================================

@bot.message_handler(
    func=lambda message:
        message.text in [
            "🛒 PURCHASE KEY",
            "🔐 MY KEYS",
            "♻️ APK & SETUP",
            "💬 CONTACT SUPPORT",
            "🛒 PURCHASE KEY (iOS)",
            "📥 DOWNLOAD LINK",
        ]
)
def handle_reply_menu(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return

    if user_id in user_states:
        del user_states[user_id]

    text = message.text

    if text == "🛒 PURCHASE KEY":
        markup = types.InlineKeyboardMarkup(row_width=2)
        for title, duration, amount in ANDROID_PLANS:
            stock_count = keys_collection.count_documents({"platform": "android", "duration": duration, "status": "unused"})
            button_title = f"{title} | Stock: {stock_count}"
            cb_duration = duration.replace(" ", "_")
            markup.add(types.InlineKeyboardButton(button_title, callback_data=f"plan_android_{cb_duration}_{amount}"))

        bot.send_message(message.chat.id, "🛒 *ANDROID PLANS*\nSelect validity tier:", parse_mode="Markdown", reply_markup=markup)

    elif text == "🛒 PURCHASE KEY (iOS)":
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(
            types.InlineKeyboardButton("🍏 WIN iOS", callback_data="ios_plan_win_ios"),
            types.InlineKeyboardButton("👑 KING iOS", callback_data="ios_plan_king_ios"),
        )
        bot.send_message(message.chat.id, "🍏 *iOS LOADERS*\nSelect target loader:", parse_mode="Markdown", reply_markup=markup)

    elif text == "🔐 MY KEYS":
        current_time = time.time()
        all_keys = list(keys_collection.find({"status": "used", "assigned_to": user_id}))

        valid_keys = []
        for key in all_keys:
            duration = key.get("duration", "1 Day")
            assigned_at = key.get("assigned_at", current_time)
            duration_secs = parse_duration_seconds(duration)
            if current_time - (assigned_at or current_time) > duration_secs:
                keys_collection.delete_one({"id": key["id"]})
            else:
                valid_keys.append(key)

        if not valid_keys:
            bot.send_message(message.chat.id, "🗝️ *NO ACTIVE KEYS* — Purchase a plan to get started.", parse_mode="Markdown")
            return

        for key in valid_keys:
            key_id = key["id"]
            platform = key.get("platform", "android").upper()
            duration = key["duration"]
            license_key = key["license_key"]
            assigned_at = key.get("assigned_at", current_time)
            date_str = time.strftime("%d-%m-%Y %H:%M", time.localtime(assigned_at))

            markup = types.InlineKeyboardMarkup(row_width=2)
            markup.add(
                types.InlineKeyboardButton("🔄 RESET", callback_data=f"reset_{license_key}"),
                types.InlineKeyboardButton("🪣 DELETE", callback_data=f"delmykey_{key_id}"),
            )

            bot.send_message(
                message.chat.id,
                f"🔐 *{platform}* • *{duration}*\n"
                f"🕒 `{date_str}`\n"
                f"🔑 `{license_key}`",
                parse_mode="Markdown",
                reply_markup=markup,
            )

    elif text == "♻️ APK & SETUP":
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(
            types.InlineKeyboardButton("⚙️ VOLTAGE LOADER", callback_data="setup_voltage_loader"),
            types.InlineKeyboardButton("🚀 VIP LOADER", callback_data="setup_vip_loader"),
            types.InlineKeyboardButton("💎 NICE X NEXA", callback_data="setup_nicexnexa"),
            types.InlineKeyboardButton("⚡ NICE X NEXA SERVER", callback_data="setup_nicexnexaserver"),
        )
        bot.send_message(message.chat.id, "♻️ *ANDROID BUILDS & GUIDES*\nSelect a loader:", parse_mode="Markdown", reply_markup=markup)

    elif text == "📥 DOWNLOAD LINK":
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(
            types.InlineKeyboardButton("🍏 WIN iOS", callback_data="download_ios_win_ios"),
            types.InlineKeyboardButton("👑 KING iOS", callback_data="download_ios_king_ios"),
        )
        bot.send_message(message.chat.id, "📥 *iOS INSTALLERS*\nSelect a loader:", parse_mode="Markdown", reply_markup=markup)

    elif text == "💬 CONTACT SUPPORT":
        user_states[user_id] = {"type": "support"}
        bot.send_message(
            message.chat.id,
            "💬 *LIVE DESK*\nType your query or attach media — forwarded straight to admin.",
            parse_mode="Markdown",
            reply_markup=get_support_reply_keyboard(),
        )


# ============================================================
# iOS PLANS & DOWNLOAD CALLBACKS
# ============================================================

@bot.callback_query_handler(func=lambda call: call.data.startswith("ios_plan_"))
def handle_ios_plan_selection(call):
    if is_blocked(call.from_user.id):
        bot.answer_callback_query(call.id, "🚫 Access restricted.", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    loader_type = call.data.replace("ios_plan_", "")
    loader_title = loader_type.upper().replace("_", " ")

    markup = types.InlineKeyboardMarkup(row_width=1)
    for title, duration, amount in IOS_PLANS:
        stock_count = keys_collection.count_documents({"platform": "ios", "duration": duration, "status": "unused"})
        btn_text = f"{title} | Stock: {stock_count}"
        cb_dur = duration.replace(" ", "_")
        markup.add(types.InlineKeyboardButton(btn_text, callback_data=f"plan_ios_{cb_dur}_{amount}"))

    bot.send_message(call.message.chat.id, f"🍏 *{loader_title} TIERS*\nPick your duration:", parse_mode="Markdown", reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("download_ios_"))
def handle_ios_download_callback(call):
    if is_blocked(call.from_user.id):
        bot.answer_callback_query(call.id, "🚫 Access restricted.", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    loader_key = call.data.replace("download_ios_", "")
    doc_key = f"ios_{loader_key}"

    loader_doc = loaders_collection.find_one({"loader_key": doc_key})
    download_link = loader_doc.get("download_link", CHANNEL_LINK) if loader_doc else CHANNEL_LINK
    video_link = loader_doc.get("video_link", CHANNEL_LINK) if loader_doc else CHANNEL_LINK

    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("📥 GET PACKAGE", url=download_link),
        types.InlineKeyboardButton("📺 SETUP GUIDE", url=video_link),
    )
    bot.send_message(
        call.message.chat.id,
        f"🍏 *{loader_key.upper().replace('_', ' ')} PACKAGE*\nUse the buttons below to download & watch setup:",
        parse_mode="Markdown",
        reply_markup=markup,
    )


# ============================================================
# SETUP CALLBACKS (ANDROID)
# ============================================================

@bot.callback_query_handler(func=lambda call: call.data.startswith("setup_"))
def handle_setup_callbacks(call):
    if is_blocked(call.from_user.id):
        bot.answer_callback_query(call.id, "🚫 Access restricted.", show_alert=True)
        return

    bot.answer_callback_query(call.id)
    key = call.data.replace("setup_", "")

    loader_doc = loaders_collection.find_one({"loader_key": key})
    video_link = loader_doc.get("video_link", CHANNEL_LINK) if loader_doc else CHANNEL_LINK

    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(types.InlineKeyboardButton("📺 SETUP GUIDE", url=video_link))

    if loader_doc and "file_id" in loader_doc:
        file_id = loader_doc["file_id"]
        try:
            bot.send_document(
                call.message.chat.id,
                document=file_id,
                caption=f"📦 *{key.upper().replace('_', ' ')} APK*\nFollow the setup guide before launching:",
                parse_mode="Markdown",
                reply_markup=markup,
            )
        except Exception:
            bot.send_message(call.message.chat.id, "⚠️ APK transfer failed — check the setup guide:", parse_mode="Markdown", reply_markup=markup)
    else:
        bot.send_message(call.message.chat.id, "📭 *APK PENDING UPLOAD* — Watch setup guide in the meantime:", parse_mode="Markdown", reply_markup=markup)


# ============================================================
# SUPPORT CHAT MESSAGE HANDLER
# ============================================================

@bot.message_handler(
    func=lambda message:
        message.from_user.id != ADMIN_ID
        and message.from_user.id in user_states
        and user_states[message.from_user.id].get("type") == "support",
    content_types=["text", "photo", "document", "video", "audio", "voice"],
)
def handle_support_chat_messages(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return

    text = (message.text or "").strip()

    if text == "🔚 BACK":
        if user_id in user_states:
            del user_states[user_id]
        bot.send_message(
            message.chat.id,
            "🧭 *MAIN HUB*",
            parse_mode="Markdown",
            reply_markup=get_platform_keyboard(user_id),
        )
        return

    if text == "📞 CONTACT OWNER":
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("✉️ DIRECT DM", url=f"https://t.me/{OWNER_USERNAME}"))
        bot.send_message(
            message.chat.id,
            f"✉️ *OWNER DM:* https://t.me/{OWNER_USERNAME}",
            parse_mode="Markdown",
            reply_markup=markup,
        )
        return

    forward_message_to_admin(message)


# ============================================================
# HANDLE DELETE MY KEY
# ============================================================

@bot.callback_query_handler(func=lambda call: call.data.startswith("delmykey_"))
def handle_delete_my_key(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        bot.answer_callback_query(call.id, "🚫 Access restricted.", show_alert=True)
        return

    try:
        key_id = int(call.data.split("_")[1])
    except Exception:
        bot.answer_callback_query(call.id, "⚠️ Bad key reference.", show_alert=True)
        return

    result = keys_collection.delete_one({"id": key_id, "assigned_to": user_id})
    if result.deleted_count > 0:
        bot.answer_callback_query(call.id, "🗑️ Key removed from your list.", show_alert=True)
        try:
            bot.edit_message_text("🗑️ *Key removed.*", call.message.chat.id, call.message.message_id, parse_mode="Markdown")
        except Exception:
            pass
    else:
        bot.answer_callback_query(call.id, "ℹ️ Already gone or unassigned.", show_alert=True)


# ============================================================
# HANDLE PLAN (PURCHASE) - ANDROID & iOS
# ============================================================

@bot.callback_query_handler(func=lambda call: call.data.startswith("plan_"))
def handle_plan(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        bot.answer_callback_query(call.id, "🚫 Access restricted.", show_alert=True)
        return

    bot.answer_callback_query(call.id)
    parts = call.data.split("_")
    platform = parts[1]
    amount = int(parts[-1])
    duration = "_".join(parts[2:-1]).replace("_", " ")
    current_time = time.time()

    order_id = get_next_id("orders")
    orders_collection.insert_one({
        "id": order_id,
        "user_id": user_id,
        "platform": platform,
        "duration": duration,
        "amount": amount,
        "created_at": current_time,
        "status": "pending",
    })

    static_qr_doc = loaders_collection.find_one({"loader_key": "static_upi_qr"})
    unique_tr = f"R2F{order_id}{int(current_time)}"
    upi_url = f"upi://pay?pa={UPI_ID}&pn={UPI_NAME}&am={amount}.00&cu=INR&tr={unique_tr}"

    caption_text = (
        f"💳 *CHECKOUT • #{order_id}*\n"
        f"├ *Platform:* *{platform.upper()}*\n"
        f"├ *Plan:* *{duration}*\n"
        f"├ *Payable:* *₹{amount}*\n"
        f"└ *UPI:* `{UPI_ID}`\n\n"
        f"📸 *Step 1:* Pay exact amount via QR/UPI.\n"
        f"📸 *Step 2:* Send payment screenshot here."
    )

    sent_msg = None
    try:
        if static_qr_doc and "file_id" in static_qr_doc:
            sent_msg = bot.send_photo(
                chat_id=call.message.chat.id,
                photo=static_qr_doc["file_id"],
                caption=caption_text,
                parse_mode="Markdown",
                reply_markup=get_payment_reply_keyboard(),
            )
        else:
            qr_payload = build_qr_payload(upi_url, f"order_{order_id}")
            sent_msg = bot.send_photo(
                chat_id=call.message.chat.id,
                photo=qr_payload,
                caption=caption_text,
                parse_mode="Markdown",
                reply_markup=get_payment_reply_keyboard(),
            )
    except Exception as e:
        print(f"QR SEND ERROR: {e}")
        sent_msg = bot.send_message(
            chat_id=call.message.chat.id,
            text=f"{caption_text}\n\n🔗 *UPI URI:* `{upi_url}`",
            parse_mode="Markdown",
            reply_markup=get_payment_reply_keyboard(),
        )

    user_states[user_id] = {
        "type": "plan",
        "order_id": order_id,
        "platform": platform,
        "duration": duration,
        "amount": amount,
        "timestamp": current_time,
        "qr_msg_id": sent_msg.message_id if sent_msg else None,
    }

    threading.Thread(
        target=send_timeout_failed_message,
        args=(call.message.chat.id, user_id, order_id),
        daemon=True,
    ).start()


# ============================================================
# HANDLE SCREENSHOT
# ============================================================

@bot.message_handler(
    func=lambda message:
        message.from_user.id in user_states
        and user_states[message.from_user.id]["type"] == "plan",
    content_types=["text", "photo"],
)
def handle_user_payment_input(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return

    state = user_states[user_id]

    if message.text:
        text = message.text.strip()
        if "ORDER CANCEL" in text.upper():
            handle_cancel_button(message)
            return

        if any(menu_item in text.upper() for menu_item in ["🤖 ANDROID", "🍏 iOS", "👑 SUPER ADMIN", "📢 BROADCAST", "💬 CONTACT SUPPORT", "🔚 BACK", "🔙 BACK"]) or text.startswith("/"):
            if user_id in user_states and "qr_msg_id" in user_states[user_id] and user_states[user_id]["qr_msg_id"]:
                try:
                    bot.delete_message(message.chat.id, user_states[user_id]["qr_msg_id"])
                except Exception:
                    pass
            del user_states[user_id]
            return

        bot.reply_to(message, "📸 Please send a *screenshot photo* of your payment (or tap *❌ ORDER CANCEL*).", parse_mode="Markdown", reply_markup=get_payment_reply_keyboard())
        return

    if message.photo:
        order_id = state["order_id"]
        platform = state["platform"]
        duration = state["duration"]
        amount = state["amount"]

        orders_collection.update_one({"id": order_id}, {"$set": {"status": "pending_admin"}})

        if "qr_msg_id" in state and state["qr_msg_id"]:
            try:
                bot.delete_message(message.chat.id, state["qr_msg_id"])
            except Exception:
                pass

        del user_states[user_id]

        bot.reply_to(
            message,
            f"📤 *PROOF LOGGED (#{order_id})*\nSent to admin queue for manual verification.",
            parse_mode="Markdown",
            reply_markup=get_platform_keyboard(user_id),
        )

        markup = types.InlineKeyboardMarkup(row_width=2)
        markup.add(
            types.InlineKeyboardButton("✅ APPROVE", callback_data=f"adm_yes_{order_id}"),
            types.InlineKeyboardButton("❌ REJECT", callback_data=f"adm_no_{order_id}"),
        )

        user_info = message.from_user
        username_str = f"@{user_info.username}" if user_info.username else "NO USERNAME"
        first_name = user_info.first_name if user_info.first_name else "USER"

        admin_text = (
            f"🧾 *PAYMENT REVIEW • #{order_id}*\n"
            f"├ *Buyer:* {first_name} ({username_str})\n"
            f"├ *User ID:* `{user_id}`\n"
            f"├ *Platform:* *{platform.upper()}*\n"
            f"├ *Plan:* *{duration}*\n"
            f"└ *Amount:* *₹{amount}*"
        )

        try:
            bot.send_photo(
                ADMIN_ID,
                photo=message.photo[-1].file_id,
                caption=admin_text,
                parse_mode="Markdown",
                reply_markup=markup,
            )
        except Exception:
            pass


# ============================================================
# ADMIN YES / NO CALLBACK
# ============================================================

@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_"))
def admin_approval_callback(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "🔒 Admin only.", show_alert=True)
        return

    parts = call.data.split("_")
    action = parts[1]
    order_id = int(parts[2])

    row = orders_collection.find_one({"id": order_id})
    if not row:
        bot.answer_callback_query(call.id, "🕵️ Order record missing.")
        return

    user_id = row["user_id"]
    platform = row.get("platform", "android")
    duration = row["duration"]
    status = row["status"]

    if status not in ["pending", "pending_admin"]:
        bot.answer_callback_query(call.id, f"🔒 Already {status.upper()}.", show_alert=True)
        return

    try:
        user_chat = bot.get_chat(user_id)
        u_name = user_chat.first_name if user_chat.first_name else "USER"
        u_uname = f"@{user_chat.username}" if user_chat.username else "NO USERNAME"
    except Exception:
        u_name = "USER"
        u_uname = "NO USERNAME"

    if action == "yes":
        key_row = keys_collection.find_one({"platform": platform, "duration": duration, "status": "unused"}, {"id": 1, "license_key": 1})
        if not key_row:
            bot.answer_callback_query(call.id, "🪫 Out of stock for this tier!", show_alert=True)
            return

        key_id = key_row["id"]
        license_key = key_row["license_key"]

        assigned_key = keys_collection.find_one_and_update(
            {"id": key_id, "status": "unused"},
            {"$set": {"status": "used", "assigned_to": user_id, "assigned_at": time.time()}},
            return_document=True,
        )

        if not assigned_key:
            bot.answer_callback_query(call.id, "⚡ Key was just claimed.", show_alert=True)
            return

        orders_collection.update_one({"id": order_id}, {"$set": {"status": "approved"}})
        bot.answer_callback_query(call.id, "✅ Approved & dispatched!")

        try:
            bot.edit_message_caption(
                f"{call.message.caption}\n\n"
                f"🟢 *APPROVED*\n"
                f"├ *Buyer:* {u_name} ({u_uname})\n"
                f"├ *ID:* `{user_id}`\n"
                f"└ *Key:* `{license_key}`",
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                parse_mode="Markdown",
            )
        except Exception:
            pass

        try:
            bot.send_message(
                user_id,
                f"🎉 *KEY UNLOCKED*\n"
                f"├ *Platform:* *{platform.upper()}*\n"
                f"├ *Validity:* *{duration}*\n"
                f"└ *License:* `{license_key}`\n\n"
                f"📢 *Updates:* {CHANNEL_LINK}\n"
                f"👑 *Owner:* @{OWNER_USERNAME}",
                parse_mode="Markdown",
                reply_markup=get_platform_keyboard(user_id),
            )
        except Exception:
            pass

    else:
        orders_collection.delete_one({"id": order_id})
        bot.answer_callback_query(call.id, "🗑️ Rejected & cleared.")

        try:
            bot.edit_message_caption(
                f"{call.message.caption}\n\n🔴 *REJECTED & WIPED*",
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                parse_mode="Markdown",
            )
        except Exception:
            pass

        try:
            bot.send_message(
                user_id,
                f"⚠️ *PAYMENT NOT VERIFIED*\nPlease re-check your transfer or send a clearer receipt.",
                parse_mode="Markdown",
                reply_markup=get_platform_keyboard(user_id),
            )
        except Exception:
            pass


# ============================================================
# CANCEL ORDER
# ============================================================

@bot.message_handler(func=lambda message: "ORDER CANCEL" in (message.text or "").upper())
def handle_cancel_button(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return

    if user_id not in user_states:
        bot.send_message(message.chat.id, "↩️ Returned to menu.", reply_markup=get_platform_keyboard(user_id))
        return

    state = user_states[user_id]
    order_id = state["order_id"]

    if "qr_msg_id" in state and state["qr_msg_id"]:
        try:
            bot.delete_message(message.chat.id, state["qr_msg_id"])
        except Exception:
            pass

    orders_collection.delete_one({"id": order_id})
    del user_states[user_id]

    bot.send_message(message.chat.id, f"🛑 *ORDER #{order_id} ABORTED*", parse_mode="Markdown", reply_markup=get_platform_keyboard(user_id))


# ============================================================
# RESET KEY
# ============================================================

@bot.callback_query_handler(func=lambda call: call.data.startswith("reset_"))
def handle_reset_key(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        bot.answer_callback_query(call.id, "🚫 Access restricted.", show_alert=True)
        return

    license_key = call.data.replace("reset_", "")

    bot.answer_callback_query(call.id, "🔁 HWID reset ping sent to admin!", show_alert=True)

    reset_msg = (
        f"🔁 *HWID RESET TICKET*\n"
        f"├ *User:* `{user_id}`\n"
        f"└ *Key:* `{license_key}`"
    )
    bot.send_message(ADMIN_ID, reset_msg, parse_mode="Markdown")


# ============================================================
# CATCH-ALL: FORWARD USER MESSAGES TO ADMIN
# ============================================================

@bot.message_handler(
    func=lambda message: message.from_user.id != ADMIN_ID and message.from_user.id not in user_states,
    content_types=["text", "photo", "document", "video", "audio", "voice"],
)
def forward_user_messages_to_admin_catchall(message):
    if is_blocked(message.from_user.id):
        return
    forward_message_to_admin(message)


# ============================================================
# ADMIN REPLY TO USER (AND BLOCK FEATURE)
# ============================================================

@bot.message_handler(
    func=lambda message: message.from_user.id == ADMIN_ID and message.reply_to_message is not None,
    content_types=["text", "photo", "document", "video", "audio", "voice"],
)
def handle_admin_reply(message):
    reply_msg = message.reply_to_message
    target_user_id = admin_reply_map.get(reply_msg.message_id)

    if not target_user_id:
        text_content = reply_msg.text or reply_msg.caption or ""
        match = re.search(r"(?:USER\s*ID|ID):\s*`?(\d+)`?", text_content, re.IGNORECASE)
        if match:
            target_user_id = int(match.group(1))
        elif reply_msg.forward_from:
            target_user_id = reply_msg.forward_from.id

    if not target_user_id:
        bot.reply_to(message, "🎯 Reply directly to a user's forwarded message or info card.", parse_mode="Markdown")
        return

    admin_text = (message.text or "").strip().lower()

    if admin_text == "block":
        if target_user_id == ADMIN_ID:
            bot.reply_to(message, "🛡️ Cannot block admin.")
            return
        try:
            blocked_collection.update_one(
                {"user_id": target_user_id},
                {"$set": {"user_id": target_user_id}},
                upsert=True,
            )
            bot.reply_to(message, f"🚫 *BLACKLISTED* — `{target_user_id}`.", parse_mode="Markdown")
        except Exception as e:
            bot.reply_to(message, f"⚠️ Block failed: `{e}`", parse_mode="Markdown")
        return

    try:
        bot.copy_message(chat_id=target_user_id, from_chat_id=message.chat.id, message_id=message.id)
    except Exception:
        bot.reply_to(message, "⚠️ Relay failed — user may have blocked the bot.", parse_mode="Markdown")


# ============================================================
# FLASK SERVER
# ============================================================

app = Flask(__name__)


@app.route("/")
def home():
    return "BOT IS ACTIVE AND RUNNING SMOOTHLY WITH MONGODB!"


def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)


# ============================================================
# START BOT
# ============================================================

if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()

    try:
        bot.remove_webhook()
        bot.delete_webhook(drop_pending_updates=True)
        bot.set_my_commands([])
    except Exception as e:
        print(f"WEBHOOK CLEANUP ERROR: {e}")

    print("BOT IS RUNNING WITH FLASK + MONGODB ON RENDER...")

    bot.infinity_polling(timeout=60, long_polling_timeout=60)

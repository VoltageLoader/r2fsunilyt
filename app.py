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
    ("5 HOUR - ₹35", "5 Hour", 35),
    ("1 DAY - ₹100", "1 Day", 100),
    ("2 DAY - ₹180", "2 Day", 180),
    ("7 DAY - ₹399", "7 Day", 399),
    ("30 DAY - ₹799", "30 Day", 799),
]

WIN_IOS_PLANS = [
    ("1 DAY - ₹150", "1 Day", 150),
    ("7 DAY - ₹800", "7 Day", 800),
    ("30 DAY - ₹1500", "30 Day", 1500),
]

AURIX_IOS_PLANS = [
    ("1 DAY - ₹250", "1 Day", 250),
    ("7 DAY - ₹800", "7 Day", 800),
    ("30 DAY - ₹1500", "30 Day", 1500),
]

IOS_LOADER_PLANS = {
    "win_ios": ("Win iOS", WIN_IOS_PLANS),
    "aurix_ios": ("Aurix iOS", AURIX_IOS_PLANS),
}

ANDROID_DURATIONS = [dur for _, dur, _ in ANDROID_PLANS]
IOS_DURATIONS = ["1 Day", "7 Day", "30 Day"]

# ============================================================
# EDITABLE FEATURES (NAME + EMOJI BOTH EDITABLE FROM BOT)
# ============================================================
DEFAULT_FEATURES = {
    "purchase": {"label": "PURCHASE KEY", "emoji": "🛒"},
    "my_keys": {"label": "MY KEYS", "emoji": "🔐"},
    "support": {"label": "CONTACT SUPPORT", "emoji": "💬"},
    "setup": {"label": "SETUP", "emoji": "♻️"},
    "live_stock": {"label": "LIVE STOCK", "emoji": "📊"},
    "android": {"label": "ANDROID", "emoji": "🤖"},
    "ios": {"label": "iOS", "emoji": "🍏"},
    "super_admin": {"label": "SUPER ADMIN", "emoji": "👑"},
    "broadcast": {"label": "BROADCAST", "emoji": "📢"},
    "back": {"label": "BACK", "emoji": "🔙"},
    "manager": {"label": "LOADER MANAGER", "emoji": "📂"},
    "qr": {"label": "QR CODE MANAGER", "emoji": "⚡"},
    "feature_editor": {"label": "FEATURE EDITOR", "emoji": "🛠️"},
    "upload_link": {"label": "UPLOAD SETUP LINK", "emoji": "🔗"},
    "add_key": {"label": "ADD KEY", "emoji": "🔑"},
    "delete_key": {"label": "DELETE KEY", "emoji": "🗑️"},
    "stock_mgr": {"label": "STOCK", "emoji": "📦"},
    "dur_5h": {"label": "5 HOUR", "emoji": "⏱"},
    "dur_1d": {"label": "1 DAY", "emoji": "⏱"},
    "dur_2d": {"label": "2 DAY", "emoji": "⏱"},
    "dur_7d": {"label": "7 DAY", "emoji": "⏱"},
    "dur_30d": {"label": "30 DAY", "emoji": "⏱"},
}

DURATION_FEATURE_KEYS = {
    "5 Hour": "dur_5h",
    "1 Day": "dur_1d",
    "2 Day": "dur_2d",
    "7 Day": "dur_7d",
    "30 Day": "dur_30d",
}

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
    settings_collection = db["bot_settings"]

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
    orders_collection.create_index([("user_id", ASCENDING)])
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
# DYNAMIC FEATURE SYSTEM (NAME + EMOJI SAVED IN MONGODB)
# ============================================================
def get_features():
    features = {k: v.copy() for k, v in DEFAULT_FEATURES.items()}
    try:
        doc = settings_collection.find_one({"_id": "custom_features"})
        if doc and isinstance(doc.get("features"), dict):
            for k, v in doc["features"].items():
                if k in features and isinstance(v, dict):
                    lbl = v.get("label")
                    emo = v.get("emoji")
                    if isinstance(lbl, str) and lbl.strip():
                        features[k]["label"] = lbl.strip()
                    if isinstance(emo, str) and emo.strip():
                        features[k]["emoji"] = emo.strip()
    except Exception:
        pass
    return features

def update_feature_config(key, label=None, emoji=None):
    features = get_features()
    if key not in features:
        return
    if label is not None and label.strip():
        features[key]["label"] = label.strip()
    if emoji is not None and emoji.strip():
        features[key]["emoji"] = emoji.strip()
    settings_collection.update_one(
        {"_id": "custom_features"},
        {"$set": {"features": features}},
        upsert=True,
    )

def reset_all_features():
    settings_collection.update_one(
        {"_id": "custom_features"},
        {"$set": {"features": {k: v.copy() for k, v in DEFAULT_FEATURES.items()}}},
        upsert=True,
    )

def feat_text(key):
    f = get_features().get(key, DEFAULT_FEATURES.get(key, {"label": key.upper(), "emoji": "✨"}))
    return f"{f['emoji']} {f['label']}".strip()

def feat_emoji(key):
    f = get_features().get(key, DEFAULT_FEATURES.get(key, {"label": "", "emoji": "✨"}))
    return f["emoji"]

def feat_label(key):
    f = get_features().get(key, DEFAULT_FEATURES.get(key, {"label": key.upper(), "emoji": "✨"}))
    return f["label"]

def dur_feat(duration_str):
    fkey = DURATION_FEATURE_KEYS.get(duration_str)
    if fkey:
        return get_features().get(fkey, {"label": duration_str.upper(), "emoji": "⏱"})
    return {"label": duration_str.upper(), "emoji": feat_emoji("dur_1d")}

def find_feature_key_by_button_text(text):
    cleaned = (text or "").strip()
    if not cleaned:
        return None
    features = get_features()
    for k, cfg in features.items():
        full_btn = f"{cfg['emoji']} {cfg['label']}".strip()
        if cleaned == full_btn or cleaned.upper() == cfg["label"].upper():
            return k
    return None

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
# HELPER: SETUP LINKS & HOW TO BUY TEXT GUIDE
# ============================================================
def get_setup_link(platform):
    doc = loaders_collection.find_one({"loader_key": f"setup_link_{platform.lower()}"})
    if doc and doc.get("setup_link"):
        return doc["setup_link"].strip()
    return CHANNEL_LINK

def normalize_url(url_str):
    cleaned = (url_str or "").strip()
    if cleaned.startswith("http://") or cleaned.startswith("https://"):
        return cleaned
    if cleaned.startswith("t.me/") or cleaned.startswith("telegram.me/"):
        return f"https://{cleaned}"
    return CHANNEL_LINK

def get_how_to_buy_guide_text(mode="general"):
    f = get_features()
    if mode == "ios":
        return (
            f"📖 *HOW TO BUY ({f['ios']['label']})*\n"
            f"1️⃣ `{feat_text('purchase')}` par click karein aur `{feat_text('ios')}` chunein.\n"
            f"2️⃣ *Win iOS* ya *Aurix iOS* aur apna plan select karein.\n"
            f"3️⃣ UPI QR par payment karke *screenshot* bhejein.\n"
            f"4️⃣ Approval ke baad key `{feat_text('my_keys')}` mein aayegi aur setup ke liye `{feat_text('setup')}` use karein."
        )
    if mode == "android":
        return (
            f"📖 *HOW TO BUY ({f['android']['label']})*\n"
            f"1️⃣ `{feat_text('purchase')}` par click karein aur `{feat_text('android')}` chunein.\n"
            f"2️⃣ Apna plan select karein, UPI QR pay karein aur *screenshot* bhejein.\n"
            f"3️⃣ Verify hote hi key `{feat_text('my_keys')}` mein mil jayegi.\n"
            f"4️⃣ Setup channel link ke liye `{feat_text('setup')}` par click karein."
        )
    return (
        f"📖 *HOW TO BUY GUIDE*\n"
        f"• *Key Kharidne Ke Liye:* `{feat_text('purchase')}` par click karein -> `{feat_label('android')}` ya `{feat_label('ios')}` chunein -> plan select karke UPI QR pay karein aur *screenshot* bhejein.\n"
        f"• *Key Dekhne / Reset Ke Liye:* `{feat_text('my_keys')}` par click karein.\n"
        f"• *Setup Channel Ke Liye:* `{feat_text('setup')}` par click karein.\n"
        f"• *Price & Stock Ke Liye:* `{feat_text('live_stock')}` par click karein.\n"
        f"• *Support Ke Liye:* `{feat_text('support')}` par click karein."
    )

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
            {
                "$set": {
                    "user_id": user_id,
                    "username": user.username,
                    "first_name": user.first_name,
                }
            },
            upsert=True,
        )
        current_time = time.time()
        if user_id not in user_last_notif or (current_time - user_last_notif[user_id]) > 86400:
            user_last_notif[user_id] = current_time
            username = f"@{user.username}" if user.username else "NO USERNAME"
            first_name = user.first_name if user.first_name else "USER"
            info_text = (
                f"📩 *USER PING*\n"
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
                    f"⏳ TIME EXPIRED\n@{OWNER_USERNAME}",
                    parse_mode="Markdown",
                    reply_markup=get_main_menu_keyboard(user_id),
                )
            except Exception:
                pass
    except Exception as e:
        print(f"TIMEOUT WORKER ERROR: {e}")

# ============================================================
# KEYBOARDS (DYNAMIC FEATURE NAMES & EMOJIS)
# ============================================================
def get_main_menu_keyboard(user_id=None):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton(feat_text("purchase")),
        types.KeyboardButton(feat_text("my_keys")),
    )
    markup.add(
        types.KeyboardButton(feat_text("support")),
        types.KeyboardButton(feat_text("setup")),
    )
    markup.add(
        types.KeyboardButton(feat_text("live_stock")),
    )
    if user_id == ADMIN_ID:
        markup.add(
            types.KeyboardButton(feat_text("super_admin")),
            types.KeyboardButton(feat_text("broadcast")),
        )
    return markup

def get_purchase_platform_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton(feat_text("android")),
        types.KeyboardButton(feat_text("ios")),
    )
    markup.add(types.KeyboardButton(feat_text("back")))
    return markup

def get_super_admin_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton(feat_text("qr")),
        types.KeyboardButton(feat_text("manager")),
    )
    markup.add(
        types.KeyboardButton(feat_text("feature_editor")),
        types.KeyboardButton(feat_text("back")),
    )
    return markup

def get_unified_loader_manager_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton(feat_text("upload_link")),
        types.KeyboardButton(feat_text("add_key")),
        types.KeyboardButton(feat_text("delete_key")),
        types.KeyboardButton(feat_text("stock_mgr")),
        types.KeyboardButton(feat_text("back")),
    )
    return markup

def get_manager_platform_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton(feat_text("android")),
        types.KeyboardButton(feat_text("ios")),
    )
    markup.add(types.KeyboardButton(feat_text("back")))
    return markup

def get_qr_manager_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("🖼️ CHANGE UPI QR"),
        types.KeyboardButton("🎨 GENERATE CUSTOM QR"),
        types.KeyboardButton("🔄 RESET QR"),
        types.KeyboardButton(feat_text("back")),
    )
    return markup

def get_delete_options_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add(
        types.KeyboardButton("🗑️ DELETE SINGLE KEY"),
        types.KeyboardButton("🗑️ DELETE ALL KEYS"),
        types.KeyboardButton("💥 DELETE ALL PLATFORM KEYS"),
        types.KeyboardButton(feat_text("back")),
    )
    return markup

def get_durations_reply_keyboard(durations):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    for d in durations:
        df = dur_feat(d)
        markup.add(types.KeyboardButton(f"{df['emoji']} {df['label']}"))
    markup.add(types.KeyboardButton(feat_text("back")))
    return markup

def get_key_method_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add(
        types.KeyboardButton("➕ ADD SINGLE KEY"),
        types.KeyboardButton("📦 ADD BULK KEYS"),
        types.KeyboardButton(feat_text("back")),
    )
    return markup

def get_support_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("📞 CONTACT OWNER"),
        types.KeyboardButton(feat_text("back")),
    )
    return markup

def get_back_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add(types.KeyboardButton(feat_text("back")))
    return markup

def get_payment_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add(types.KeyboardButton("❌ ORDER CANCEL"))
    return markup

# ============================================================
# INLINE PLAN SENDERS (ANDROID & iOS)
# ============================================================
def send_android_plans_inline(chat_id):
    markup = types.InlineKeyboardMarkup(row_width=1)
    for _, duration, amount in ANDROID_PLANS:
        df = dur_feat(duration)
        stock_count = keys_collection.count_documents(
            {"platform": "android", "duration": duration, "status": "unused"}
        )
        stock_tag = f"Stock: {stock_count}" if stock_count > 0 else "Out of stock"
        button_title = f"{df['emoji']} {df['label']} - ₹{amount} ({stock_tag})"
        cb_duration = duration.replace(" ", "_")
        markup.add(
            types.InlineKeyboardButton(
                button_title,
                callback_data=f"plan_android_{cb_duration}_{amount}",
            )
        )
    bot.send_message(
        chat_id,
        f"*{feat_text('android')} PLANS*\n{get_how_to_buy_guide_text('android')}",
        parse_mode="Markdown",
        reply_markup=markup,
    )

def send_ios_loaders_inline(chat_id):
    markup = types.InlineKeyboardMarkup(row_width=1)
    for loader_key, (loader_name, plans) in IOS_LOADER_PLANS.items():
        total_stock = sum(
            keys_collection.count_documents(
                {"platform": "ios", "duration": dur, "status": "unused"}
            )
            for _, dur, _ in plans
        )
        stock_tag = f"Stock: {total_stock}" if total_stock > 0 else "Out of stock"
        markup.add(
            types.InlineKeyboardButton(
                f"{feat_emoji('ios')} {loader_name} ({stock_tag})",
                callback_data=f"ios_plan_{loader_key}",
            )
        )
    bot.send_message(
        chat_id,
        f"*{feat_text('ios')} LOADERS*\n{get_how_to_buy_guide_text('ios')}",
        parse_mode="Markdown",
        reply_markup=markup,
    )

def send_live_stock_and_prices(chat_id):
    lines = [f"*{feat_text('live_stock')} & PRICES*\n"]

    lines.append(f"*{feat_text('android')}*")
    for _, duration, amount in ANDROID_PLANS:
        df = dur_feat(duration)
        cnt = keys_collection.count_documents(
            {"platform": "android", "duration": duration, "status": "unused"}
        )
        status_txt = f"`{cnt} keys`" if cnt > 0 else "`Out of stock`"
        lines.append(f"{df['emoji']} {df['label']} — *₹{amount}* ({status_txt})")

    lines.append(f"\n*{feat_text('ios')}*")
    for loader_key, (loader_name, plans) in IOS_LOADER_PLANS.items():
        lines.append(f"▸ *{loader_name}*")
        for _, duration, amount in plans:
            df = dur_feat(duration)
            cnt = keys_collection.count_documents(
                {"platform": "ios", "duration": duration, "status": "unused"}
            )
            status_txt = f"`{cnt} keys`" if cnt > 0 else "`Out of stock`"
            lines.append(f"  {df['emoji']} {df['label']} — *₹{amount}* ({status_txt})")

    bot.send_message(chat_id, "\n".join(lines), parse_mode="Markdown")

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
        {
            "$set": {
                "user_id": user_id,
                "username": message.from_user.username,
                "first_name": message.from_user.first_name,
            }
        },
        upsert=True,
    )
    welcome_text = (
        "💎 *R2F STORE*\n"
        "• Pay securely via UPI QR\n"
        "• Instant keys & setup access\n\n"
        f"{get_how_to_buy_guide_text('general')}"
    )
    bot.send_message(
        message.chat.id,
        welcome_text,
        parse_mode="Markdown",
        reply_markup=get_main_menu_keyboard(user_id),
    )

# ============================================================
# DIRECT BLOCK & UNBLOCK BY USER ID (ADMIN)
# ============================================================
@bot.message_handler(commands=["block"])
def cmd_block_user(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").strip().split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "⚠️ /block <id>", parse_mode="Markdown")
        return
    target_id = int(parts[1])
    if target_id == ADMIN_ID:
        bot.reply_to(message, "🛡️ ADMIN PROTECTED", parse_mode="Markdown")
        return
    blocked_collection.update_one({"user_id": target_id}, {"$set": {"user_id": target_id}}, upsert=True)
    bot.reply_to(message, "🚫 USER BLOCKED", parse_mode="Markdown")

@bot.message_handler(commands=["unblock"])
def cmd_unblock_user(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").strip().split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "⚠️ /unblock <id>", parse_mode="Markdown")
        return
    target_id = int(parts[1])
    res = blocked_collection.delete_one({"user_id": target_id})
    if res.deleted_count > 0:
        bot.reply_to(message, "✅ USER UNBLOCKED", parse_mode="Markdown")
    else:
        bot.reply_to(message, "ℹ️ NOT FOUND", parse_mode="Markdown")

# ============================================================
# BACK BUTTON HANDLER
# ============================================================
@bot.message_handler(func=lambda message: find_feature_key_by_button_text(message.text) == "back")
def handle_platform_back(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return

    if user_id == ADMIN_ID and user_id in user_states:
        state = user_states[user_id]
        st_type = state.get("type")

        if st_type in ["waiting_upi_qr_photo", "waiting_custom_qr_amount"]:
            user_states[ADMIN_ID] = {"type": "qr_manager"}
            bot.send_message(
                message.chat.id,
                f"*{feat_text('qr')}*",
                parse_mode="Markdown",
                reply_markup=get_qr_manager_reply_keyboard(),
            )
            return

        if st_type in ["waiting_feat_edit_choice", "waiting_feat_new_name", "waiting_feat_new_emoji"]:
            del user_states[ADMIN_ID]
            sa_feature_editor_handler(message)
            return

        if st_type in [
            "waiting_loader_action_platform",
            "waiting_setup_link_input",
            "delete_menu_choice",
            "waiting_delete_single_key",
            "waiting_delete_all_select_dur",
            "view_stock_select_dur",
            "waiting_single_key",
            "waiting_bulk_keys",
            "waiting_key_method",
            "waiting_select_key_dur",
        ]:
            user_states[ADMIN_ID] = {"type": "loader_manager"}
            bot.send_message(
                message.chat.id,
                f"*{feat_text('manager')}*",
                parse_mode="Markdown",
                reply_markup=get_unified_loader_manager_keyboard(),
            )
            return

        if st_type in ["qr_manager", "loader_manager", "feature_editor"]:
            del user_states[ADMIN_ID]
            bot.send_message(
                message.chat.id,
                f"*{feat_text('super_admin')}*",
                parse_mode="Markdown",
                reply_markup=get_super_admin_reply_keyboard(),
            )
            return

    if user_id in user_states:
        if "qr_msg_id" in user_states[user_id]:
            try:
                bot.delete_message(message.chat.id, user_states[user_id]["qr_msg_id"])
            except Exception:
                pass
        del user_states[user_id]

    bot.send_message(
        message.chat.id,
        "🧭 *MAIN MENU*",
        parse_mode="Markdown",
        reply_markup=get_main_menu_keyboard(user_id),
    )

# ============================================================
# PURCHASE PLATFORM SELECTION (ANDROID / iOS)
# ============================================================
@bot.message_handler(func=lambda message: find_feature_key_by_button_text(message.text) in ["android", "ios"])
def handle_platform_choice_button(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return
    state = user_states.get(user_id, {})
    if state.get("type") != "purchase_platform":
        return

    fkey = find_feature_key_by_button_text(message.text)
    del user_states[user_id]
    if fkey == "android":
        send_android_plans_inline(message.chat.id)
        bot.send_message(
            message.chat.id,
            "👇 Upar diye gaye plan par click karein:",
            reply_markup=get_main_menu_keyboard(user_id),
        )
    elif fkey == "ios":
        send_ios_loaders_inline(message.chat.id)
        bot.send_message(
            message.chat.id,
            "👇 Upar se Win iOS ya Aurix iOS chunein:",
            reply_markup=get_main_menu_keyboard(user_id),
        )

# ============================================================
# BROADCAST FEATURE HANDLER (ADMIN)
# ============================================================
@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "broadcast")
def broadcast_prompt(message):
    user_states[ADMIN_ID] = {"type": "waiting_broadcast_message"}
    bot.send_message(
        message.chat.id,
        f"*{feat_text('broadcast')} MESSAGE*",
        parse_mode="Markdown",
        reply_markup=get_back_reply_keyboard(),
    )

# ============================================================
# SUPER ADMIN PANEL, MANAGERS & FULL FEATURE EDITOR
# ============================================================
@bot.message_handler(func=lambda message: find_feature_key_by_button_text(message.text) == "super_admin")
def super_admin_panel(message):
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, "🔒 ACCESS DENIED", parse_mode="Markdown")
        return
    bot.send_message(
        message.chat.id,
        f"*{feat_text('super_admin')}*",
        parse_mode="Markdown",
        reply_markup=get_super_admin_reply_keyboard(),
    )

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "qr")
def sa_qr_manager_handler(message):
    user_states[ADMIN_ID] = {"type": "qr_manager"}
    bot.send_message(
        message.chat.id,
        f"*{feat_text('qr')}*",
        parse_mode="Markdown",
        reply_markup=get_qr_manager_reply_keyboard(),
    )

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "manager")
def sa_loader_manager_handler(message):
    user_states[ADMIN_ID] = {"type": "loader_manager"}
    bot.send_message(
        message.chat.id,
        f"*{feat_text('manager')}*",
        parse_mode="Markdown",
        reply_markup=get_unified_loader_manager_keyboard(),
    )

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "feature_editor")
def sa_feature_editor_handler(message):
    user_states[ADMIN_ID] = {"type": "feature_editor"}
    feats = get_features()
    summary_lines = [
        f"• `{k}` → {v['emoji']} *{v['label']}*"
        for k, v in feats.items()
    ]
    markup = types.InlineKeyboardMarkup(row_width=2)
    for k, v in feats.items():
        markup.add(
            types.InlineKeyboardButton(f"{v['emoji']} {v['label']}", callback_data=f"editfeat_{k}")
        )
    markup.add(types.InlineKeyboardButton("🔄 RESET ALL FEATURES", callback_data="editfeat_reset_all"))
    bot.send_message(
        message.chat.id,
        f"*{feat_text('feature_editor')}*\nKisi bhi feature ka *Naam* ya *Emoji* badalne ke liye neeche click karein:\n\n" + "\n".join(summary_lines),
        parse_mode="Markdown",
        reply_markup=markup,
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("editfeat_"))
def handle_edit_feature_callback(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "🔒 ADMIN ONLY", show_alert=True)
        return

    payload = call.data.replace("editfeat_", "", 1)
    if payload == "reset_all":
        reset_all_features()
        user_states[ADMIN_ID] = {"type": "feature_editor"}
        bot.answer_callback_query(call.id, "✅ ALL FEATURES RESET", show_alert=True)
        bot.send_message(
            call.message.chat.id,
            "🔄 *ALL FEATURES RESET TO DEFAULT*",
            parse_mode="Markdown",
            reply_markup=get_super_admin_reply_keyboard(),
        )
        return

    if payload.startswith("mode_name_"):
        fkey = payload.replace("mode_name_", "", 1)
        curr = get_features().get(fkey, DEFAULT_FEATURES[fkey])
        user_states[ADMIN_ID] = {"type": "waiting_feat_new_name", "feat_key": fkey}
        bot.answer_callback_query(call.id, "✏️ SEND NEW NAME")
        bot.send_message(
            call.message.chat.id,
            f"✏️ *{fkey}* ka naya **NAAM** bhejein:\nCurrent: `{curr['label']}`",
            parse_mode="Markdown",
            reply_markup=get_back_reply_keyboard(),
        )
        return

    if payload.startswith("mode_emoji_"):
        fkey = payload.replace("mode_emoji_", "", 1)
        curr = get_features().get(fkey, DEFAULT_FEATURES[fkey])
        user_states[ADMIN_ID] = {"type": "waiting_feat_new_emoji", "feat_key": fkey}
        bot.answer_callback_query(call.id, "✨ SEND NEW EMOJI")
        bot.send_message(
            call.message.chat.id,
            f"✨ *{fkey}* ({curr['label']}) ka naya **EMOJI** bhejein:\nCurrent: {curr['emoji']}",
            parse_mode="Markdown",
            reply_markup=get_back_reply_keyboard(),
        )
        return

    fkey = payload
    if fkey not in DEFAULT_FEATURES:
        bot.answer_callback_query(call.id, "⚠️ INVALID", show_alert=True)
        return

    curr = get_features()[fkey]
    user_states[ADMIN_ID] = {"type": "waiting_feat_edit_choice", "feat_key": fkey}
    bot.answer_callback_query(call.id, "🛠️ SELECT OPTION")
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✏️ CHANGE NAME", callback_data=f"editfeat_mode_name_{fkey}"),
        types.InlineKeyboardButton("✨ CHANGE EMOJI", callback_data=f"editfeat_mode_emoji_{fkey}"),
    )
    bot.send_message(
        call.message.chat.id,
        f"🛠️ *EDIT FEATURE:* `{fkey}`\n"
        f"├ *Current Name:* `{curr['label']}`\n"
        f"└ *Current Emoji:* {curr['emoji']}\n\n"
        f"Kya badalna hai?",
        parse_mode="Markdown",
        reply_markup=markup,
    )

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

    if find_feature_key_by_button_text(text) == "back":
        handle_platform_back(message)
        return

    if action_type == "waiting_feat_new_name":
        if not text:
            bot.reply_to(message, "✏️ *PLEASE SEND A NAME*", parse_mode="Markdown")
            return
        fkey = state["feat_key"]
        update_feature_config(fkey, label=text)
        curr = get_features()[fkey]
        user_states[ADMIN_ID] = {"type": "feature_editor"}
        bot.send_message(
            message.chat.id,
            f"✅ *{fkey}* name updated to: {curr['emoji']} *{curr['label']}*",
            parse_mode="Markdown",
            reply_markup=get_super_admin_reply_keyboard(),
        )
        return

    if action_type == "waiting_feat_new_emoji":
        if not text:
            bot.reply_to(message, "✨ *PLEASE SEND AN EMOJI*", parse_mode="Markdown")
            return
        fkey = state["feat_key"]
        update_feature_config(fkey, emoji=text)
        curr = get_features()[fkey]
        user_states[ADMIN_ID] = {"type": "feature_editor"}
        bot.send_message(
            message.chat.id,
            f"✅ *{fkey}* emoji updated to: {curr['emoji']} *{curr['label']}*",
            parse_mode="Markdown",
            reply_markup=get_super_admin_reply_keyboard(),
        )
        return

    if action_type == "qr_manager":
        if text == "🖼️ CHANGE UPI QR":
            user_states[ADMIN_ID] = {"type": "waiting_upi_qr_photo"}
            bot.send_message(message.chat.id, "🖼️ *SEND QR*", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        elif text == "🎨 GENERATE CUSTOM QR":
            user_states[ADMIN_ID] = {"type": "waiting_custom_qr_amount"}
            bot.send_message(message.chat.id, "🎨 *ENTER AMOUNT*", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        elif text == "🔄 RESET QR":
            res = loaders_collection.delete_one({"loader_key": "static_upi_qr"})
            if res.deleted_count > 0:
                bot.send_message(message.chat.id, "♻️ *QR RESET*", parse_mode="Markdown", reply_markup=get_qr_manager_reply_keyboard())
            else:
                bot.send_message(message.chat.id, "ℹ️ *ALREADY AUTO*", parse_mode="Markdown", reply_markup=get_qr_manager_reply_keyboard())
        return

    # UNIFIED LOADER MANAGER (ANDROID & iOS SEPARATE SETUP LINKS + KEYS)
    if action_type == "loader_manager":
        mgr_action = find_feature_key_by_button_text(text)
        if mgr_action == "upload_link":
            user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": "upload_setup_link"}
            bot.send_message(
                message.chat.id,
                f"*{feat_text('upload_link')}* — Select Platform:",
                parse_mode="Markdown",
                reply_markup=get_manager_platform_keyboard(),
            )
        elif mgr_action == "add_key":
            user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": "add_key"}
            bot.send_message(
                message.chat.id,
                f"*{feat_text('add_key')}* — Select Platform:",
                parse_mode="Markdown",
                reply_markup=get_manager_platform_keyboard(),
            )
        elif mgr_action == "delete_key":
            user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": "delete_key"}
            bot.send_message(
                message.chat.id,
                f"*{feat_text('delete_key')}* — Select Platform:",
                parse_mode="Markdown",
                reply_markup=get_manager_platform_keyboard(),
            )
        elif mgr_action == "stock_mgr":
            user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": "stock"}
            bot.send_message(
                message.chat.id,
                f"*{feat_text('stock_mgr')}* — Select Platform:",
                parse_mode="Markdown",
                reply_markup=get_manager_platform_keyboard(),
            )
        return

    if action_type == "waiting_loader_action_platform":
        sub_action = state["sub_action"]
        plat_fkey = find_feature_key_by_button_text(text)
        if plat_fkey == "android":
            if sub_action == "upload_setup_link":
                curr = get_setup_link("android")
                user_states[ADMIN_ID] = {"type": "waiting_setup_link_input", "platform": "android"}
                bot.send_message(
                    message.chat.id,
                    f"🔗 *{feat_text('android')} SETUP LINK*\nCurrent: `{curr}`\n\nNaya clickable setup link bhejein:",
                    parse_mode="Markdown",
                    reply_markup=get_back_reply_keyboard(),
                )
            elif sub_action == "add_key":
                user_states[ADMIN_ID] = {"type": "waiting_select_key_dur", "platform": "android"}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in ANDROID_DURATIONS:
                    df = dur_feat(d)
                    markup.add(types.InlineKeyboardButton(f"{df['emoji']} {df['label']}", callback_data=f"admindur_android_{d.replace(' ', '_')}"))
                bot.send_message(message.chat.id, f"*{feat_text('add_key')} ({feat_text('android')})*:", parse_mode="Markdown", reply_markup=markup)
            elif sub_action == "delete_key":
                user_states[ADMIN_ID] = {"type": "delete_menu_choice", "platform": "android"}
                bot.send_message(message.chat.id, f"*{feat_text('delete_key')} ({feat_text('android')})*:", parse_mode="Markdown", reply_markup=get_delete_options_reply_keyboard())
            elif sub_action == "stock":
                user_states[ADMIN_ID] = {"type": "view_stock_select_dur", "platform": "android"}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in ANDROID_DURATIONS:
                    df = dur_feat(d)
                    markup.add(types.InlineKeyboardButton(f"{df['emoji']} {df['label']}", callback_data=f"admstock_android_{d.replace(' ', '_')}"))
                bot.send_message(message.chat.id, f"*{feat_text('stock_mgr')} ({feat_text('android')})*:", parse_mode="Markdown", reply_markup=markup)
            return

        if plat_fkey == "ios":
            if sub_action == "upload_setup_link":
                curr = get_setup_link("ios")
                user_states[ADMIN_ID] = {"type": "waiting_setup_link_input", "platform": "ios"}
                bot.send_message(
                    message.chat.id,
                    f"🔗 *{feat_text('ios')} SETUP LINK*\nCurrent: `{curr}`\n\nNaya clickable setup link bhejein:",
                    parse_mode="Markdown",
                    reply_markup=get_back_reply_keyboard(),
                )
            elif sub_action == "add_key":
                user_states[ADMIN_ID] = {"type": "waiting_select_key_dur", "platform": "ios"}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in IOS_DURATIONS:
                    df = dur_feat(d)
                    markup.add(types.InlineKeyboardButton(f"{df['emoji']} {df['label']}", callback_data=f"admindur_ios_{d.replace(' ', '_')}"))
                bot.send_message(message.chat.id, f"*{feat_text('add_key')} ({feat_text('ios')})*:", parse_mode="Markdown", reply_markup=markup)
            elif sub_action == "delete_key":
                user_states[ADMIN_ID] = {"type": "delete_menu_choice", "platform": "ios"}
                bot.send_message(message.chat.id, f"*{feat_text('delete_key')} ({feat_text('ios')})*:", parse_mode="Markdown", reply_markup=get_delete_options_reply_keyboard())
            elif sub_action == "stock":
                user_states[ADMIN_ID] = {"type": "view_stock_select_dur", "platform": "ios"}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in IOS_DURATIONS:
                    df = dur_feat(d)
                    markup.add(types.InlineKeyboardButton(f"{df['emoji']} {df['label']}", callback_data=f"admstock_ios_{d.replace(' ', '_')}"))
                bot.send_message(message.chat.id, f"*{feat_text('stock_mgr')} ({feat_text('ios')})*:", parse_mode="Markdown", reply_markup=markup)
            return

    if action_type == "waiting_setup_link_input":
        platform = state["platform"]
        if not text:
            bot.reply_to(message, "🔗 *PLEASE SEND A VALID LINK*", parse_mode="Markdown")
            return
        final_url = normalize_url(text)
        loaders_collection.update_one(
            {"loader_key": f"setup_link_{platform}"},
            {"$set": {"setup_link": final_url}},
            upsert=True,
        )
        bot.reply_to(
            message,
            f"✅ *{platform.upper()} SETUP LINK SAVED*\n`{final_url}`",
            parse_mode="Markdown",
        )
        return

    if action_type == "delete_menu_choice":
        platform = state["platform"]
        if text == "🗑️ DELETE SINGLE KEY":
            user_states[ADMIN_ID] = {"type": "waiting_delete_single_key", "platform": platform}
            bot.send_message(message.chat.id, "🎯 *SEND KEY*", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        elif text == "🗑️ DELETE ALL KEYS":
            user_states[ADMIN_ID] = {"type": "waiting_delete_all_select_dur", "platform": platform}
            durations = ANDROID_DURATIONS if platform == "android" else IOS_DURATIONS
            bot.send_message(message.chat.id, "🧹 *SELECT DURATION*", parse_mode="Markdown", reply_markup=get_durations_reply_keyboard(durations))
        elif text == "💥 DELETE ALL PLATFORM KEYS":
            res = keys_collection.delete_many({"platform": platform})
            bot.send_message(message.chat.id, f"💥 *ALL WIPED* (`{res.deleted_count}`)", parse_mode="Markdown")
        return

    if action_type == "waiting_delete_single_key":
        platform = state["platform"]
        res = keys_collection.delete_one({"platform": platform, "license_key": text})
        if res.deleted_count > 0:
            bot.reply_to(message, "🧹 *KEY DELETED*", parse_mode="Markdown")
        else:
            bot.reply_to(message, "🔍 *NOT FOUND*", parse_mode="Markdown")
        return

    if action_type == "waiting_delete_all_select_dur":
        platform = state["platform"]
        matched_dur = None
        for d in ANDROID_DURATIONS + IOS_DURATIONS:
            df = dur_feat(d)
            if text in [f"{df['emoji']} {df['label']}", d, df["label"]]:
                matched_dur = d
                break
        if matched_dur:
            res = keys_collection.delete_many({"platform": platform, "duration": matched_dur})
            bot.send_message(message.chat.id, f"🧹 *TIER WIPED* (`{res.deleted_count}`)", parse_mode="Markdown")
        return

    if action_type == "waiting_key_method":
        platform = state["platform"]
        duration = state["duration"]
        if text == "➕ ADD SINGLE KEY":
            user_states[ADMIN_ID] = {"type": "waiting_single_key", "platform": platform, "duration": duration}
            bot.send_message(message.chat.id, "➕ *SEND KEY*", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        elif text == "📦 ADD BULK KEYS":
            user_states[ADMIN_ID] = {"type": "waiting_bulk_keys", "platform": platform, "duration": duration}
            bot.send_message(message.chat.id, "📦 *PASTE KEYS*", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        return

    if action_type == "waiting_broadcast_message":
        users = list(users_collection.find({}, {"user_id": 1}))
        total_users = len(users)
        if total_users == 0:
            bot.reply_to(message, "📭 *NO USERS*", parse_mode="Markdown")
            return
        sent_count = 0
        fail_count = 0
        status_msg = bot.send_message(message.chat.id, "📡 *SENDING BROADCAST*", parse_mode="Markdown")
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
            f"📡 *BROADCAST DONE*\nSent: `{sent_count}` | Failed: `{fail_count}`",
            chat_id=message.chat.id,
            message_id=status_msg.message_id,
            parse_mode="Markdown",
        )
        return

    if action_type == "waiting_upi_qr_photo":
        if not message.photo:
            bot.reply_to(message, "🖼️ *SEND PHOTO*", parse_mode="Markdown")
            return
        file_id = message.photo[-1].file_id
        loaders_collection.update_one({"loader_key": "static_upi_qr"}, {"$set": {"file_id": file_id}}, upsert=True)
        bot.reply_to(message, "🖼️ *QR SAVED*", parse_mode="Markdown")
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
                caption=f"🎨 *QR ₹{amount}*\n`{UPI_ID}`",
                parse_mode="Markdown",
            )
        except Exception:
            bot.reply_to(message, "🔢 *INVALID AMOUNT*", parse_mode="Markdown")
        return

    if text.startswith("/"):
        del user_states[user_id]
        return

    if action_type == "waiting_single_key":
        duration = state["duration"]
        platform = state.get("platform", "android")
        try:
            new_id = get_next_id("keys")
            keys_collection.insert_one({
                "id": new_id,
                "platform": platform,
                "duration": duration,
                "license_key": text,
                "status": "unused",
                "assigned_to": None,
            })
            bot.reply_to(message, "➕ *KEY ADDED*", parse_mode="Markdown")
        except DuplicateKeyError:
            bot.reply_to(message, "♻️ *DUPLICATE KEY*", parse_mode="Markdown")
        except Exception:
            bot.reply_to(message, "⚠️ *SAVE FAILED*", parse_mode="Markdown")
        return

    if action_type == "waiting_bulk_keys":
        duration = state["duration"]
        platform = state.get("platform", "android")
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        if not lines:
            bot.reply_to(message, "📭 *EMPTY LIST*", parse_mode="Markdown")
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
            f"📦 *BULK ADDED*\nAdded: `{added_count}` | Skipped: `{duplicate_count}`",
            parse_mode="Markdown",
        )
        return

# ============================================================
# INLINE CALLBACKS FOR ADMIN DURATION & STOCK
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("admindur_"))
def handle_admin_duration_inline(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "🔒 ADMIN ONLY", show_alert=True)
        return
    bot.answer_callback_query(call.id, "✅ SELECTED")
    parts = call.data.split("_")
    platform = parts[1]
    duration = "_".join(parts[2:]).replace("_", " ")
    df = dur_feat(duration)

    user_states[ADMIN_ID] = {"type": "waiting_key_method", "platform": platform, "duration": duration}
    bot.send_message(
        call.message.chat.id,
        f"🎛️ *{platform.upper()} • {df['emoji']} {df['label']}*",
        parse_mode="Markdown",
        reply_markup=get_key_method_reply_keyboard(),
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("admstock_"))
def handle_admin_stock_inline(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "🔒 ADMIN ONLY", show_alert=True)
        return
    bot.answer_callback_query(call.id, "📦 LOADING...")
    parts = call.data.split("_")
    platform = parts[1]
    dur = "_".join(parts[2:]).replace("_", " ")
    df = dur_feat(dur)

    unused_keys = list(
        keys_collection.find({"platform": platform, "duration": dur, "status": "unused"}, {"license_key": 1})
    )
    total_count = len(unused_keys)
    if total_count == 0:
        bot.send_message(call.message.chat.id, "🪫 *NO STOCK*", parse_mode="Markdown")
        return

    keys_text_list = [f"{idx}. `{k_doc['license_key']}`" for idx, k_doc in enumerate(unused_keys, 1)]
    chunk_size = 30
    for i in range(0, total_count, chunk_size):
        chunk = keys_text_list[i:i + chunk_size]
        chunk_str = "\n".join(chunk)
        msg_content = f"📦 *STOCK ({platform.upper()} • {df['emoji']} {df['label']})* — `{total_count}`\n\n{chunk_str}"
        bot.send_message(call.message.chat.id, msg_content, parse_mode="Markdown")

# ============================================================
# MAIN REPLY MENU HANDLER
# ============================================================
@bot.message_handler(
    func=lambda message: find_feature_key_by_button_text(message.text) in [
        "purchase",
        "my_keys",
        "support",
        "setup",
        "live_stock",
    ]
)
def handle_main_reply_menu(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return

    if user_id in user_states:
        del user_states[user_id]

    action = find_feature_key_by_button_text(message.text)

    if action == "purchase":
        user_states[user_id] = {"type": "purchase_platform"}
        bot.send_message(
            message.chat.id,
            f"*{feat_text('purchase')} — SELECT PLATFORM*\n{get_how_to_buy_guide_text('general')}",
            parse_mode="Markdown",
            reply_markup=get_purchase_platform_keyboard(),
        )
        return

    if action == "my_keys":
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
            bot.send_message(message.chat.id, "🗝️ *NO KEYS*", parse_mode="Markdown")
            return

        for key in valid_keys:
            key_id = key["id"]
            platform = key.get("platform", "android").upper()
            duration = key["duration"]
            df = dur_feat(duration)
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
                f"*{feat_text('my_keys')}* • *{platform}* • {df['emoji']} *{df['label']}*\n"
                f"🕒 `{date_str}`\n"
                f"🔑 `{license_key}`",
                parse_mode="Markdown",
                reply_markup=markup,
            )
        return

    if action == "setup":
        android_url = get_setup_link("android")
        ios_url = get_setup_link("ios")
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(
            types.InlineKeyboardButton(f"{feat_text('android')} SETUP LINK", url=android_url),
            types.InlineKeyboardButton(f"{feat_text('ios')} SETUP LINK", url=ios_url),
        )
        bot.send_message(
            message.chat.id,
            f"*{feat_text('setup')} LINKS*\n"
            f"• {feat_text('android')}: [Open {feat_label('android')} Setup]({android_url})\n"
            f"• {feat_text('ios')}: [Open {feat_label('ios')} Setup]({ios_url})\n\n"
            f"{get_how_to_buy_guide_text('general')}",
            parse_mode="Markdown",
            reply_markup=markup,
        )
        return

    if action == "live_stock":
        send_live_stock_and_prices(message.chat.id)
        return

    if action == "support":
        user_states[user_id] = {"type": "support"}
        bot.send_message(
            message.chat.id,
            f"*{feat_text('support')}*\n{get_how_to_buy_guide_text('general')}",
            parse_mode="Markdown",
            reply_markup=get_support_reply_keyboard(),
        )
        return

# ============================================================
# iOS PLANS CALLBACK
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("ios_plan_"))
def handle_ios_plan_selection(call):
    if is_blocked(call.from_user.id):
        bot.answer_callback_query(call.id, "🚫 USER BLOCKED", show_alert=True)
        return
    loader_key = call.data.replace("ios_plan_", "")
    if loader_key not in IOS_LOADER_PLANS:
        bot.answer_callback_query(call.id, "⚠️ INVALID", show_alert=True)
        return

    bot.answer_callback_query(call.id, f"{feat_text('ios')} PLANS")
    loader_title, plans = IOS_LOADER_PLANS[loader_key]

    markup = types.InlineKeyboardMarkup(row_width=1)
    for _, duration, amount in plans:
        df = dur_feat(duration)
        stock_count = keys_collection.count_documents(
            {"platform": "ios", "duration": duration, "status": "unused"}
        )
        stock_tag = f"Stock: {stock_count}" if stock_count > 0 else "Out of stock"
        btn_text = f"{df['emoji']} {loader_title} • {df['label']} - ₹{amount} ({stock_tag})"
        cb_dur = duration.replace(" ", "_")
        markup.add(
            types.InlineKeyboardButton(
                btn_text,
                callback_data=f"plan_ios_{loader_key}_{cb_dur}_{amount}",
            )
        )
    bot.send_message(
        call.message.chat.id,
        f"{feat_emoji('ios')} *{loader_title} PLANS*\nSelect a duration plan:",
        parse_mode="Markdown",
        reply_markup=markup,
    )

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
    if find_feature_key_by_button_text(text) == "back":
        if user_id in user_states:
            del user_states[user_id]
        bot.send_message(
            message.chat.id,
            "🧭 *MAIN MENU*",
            parse_mode="Markdown",
            reply_markup=get_main_menu_keyboard(user_id),
        )
        return
    if text == "📞 CONTACT OWNER":
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("✉️ OWNER DM", url=f"https://t.me/{OWNER_USERNAME}"))
        bot.send_message(
            message.chat.id,
            f"✉️ https://t.me/{OWNER_USERNAME}",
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
        bot.answer_callback_query(call.id, "🚫 USER BLOCKED", show_alert=True)
        return

    try:
        key_id = int(call.data.split("_")[1])
    except Exception:
        bot.answer_callback_query(call.id, "⚠️ INVALID KEY", show_alert=True)
        return
    result = keys_collection.delete_one({"id": key_id, "assigned_to": user_id})
    if result.deleted_count > 0:
        bot.answer_callback_query(call.id, "🗑️ KEY DELETED", show_alert=True)
        try:
            bot.edit_message_text("🗑️ *KEY DELETED*", call.message.chat.id, call.message.message_id, parse_mode="Markdown")
        except Exception:
            pass
    else:
        bot.answer_callback_query(call.id, "ℹ️ NOT FOUND", show_alert=True)

# ============================================================
# HANDLE PLAN (PURCHASE) - ANDROID & iOS
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("plan_"))
def handle_plan(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        bot.answer_callback_query(call.id, "🚫 USER BLOCKED", show_alert=True)
        return

    bot.answer_callback_query(call.id, "💳 ORDER CREATED")
    parts = call.data.split("_")
    platform = parts[1]
    amount = int(parts[-1])

    if platform == "ios" and len(parts) >= 5 and parts[2] in ["win", "aurix"]:
        loader_label = f"{parts[2].upper()} iOS"
        duration = "_".join(parts[4:-1]).replace("_", " ")
        df = dur_feat(duration)
        plan_display = f"{loader_label} • {df['emoji']} {df['label']}"
    else:
        duration = "_".join(parts[2:-1]).replace("_", " ")
        df = dur_feat(duration)
        plan_display = f"{df['emoji']} {df['label']}"

    current_time = time.time()
    order_id = get_next_id("orders")
    orders_collection.insert_one({
        "id": order_id,
        "user_id": user_id,
        "platform": platform,
        "duration": duration,
        "plan_display": plan_display,
        "amount": amount,
        "created_at": current_time,
        "status": "pending",
    })
    static_qr_doc = loaders_collection.find_one({"loader_key": "static_upi_qr"})
    unique_tr = f"R2F{order_id}{int(current_time)}"
    upi_url = f"upi://pay?pa={UPI_ID}&pn={UPI_NAME}&am={amount}.00&cu=INR&tr={unique_tr}"
    caption_text = (
        f"💳 *PAY ₹{amount}*\n"
        f"├ *Platform:* *{platform.upper()}*\n"
        f"├ *Plan:* *{plan_display}*\n"
        f"└ *UPI:* `{UPI_ID}`\n\n"
        f"📸 *Send Screenshot*"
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
            text=f"{caption_text}\n`{upi_url}`",
            parse_mode="Markdown",
            reply_markup=get_payment_reply_keyboard(),
        )
    user_states[user_id] = {
        "type": "plan",
        "order_id": order_id,
        "platform": platform,
        "duration": duration,
        "plan_display": plan_display,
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
        if find_feature_key_by_button_text(text) == "back" or text.startswith("/"):
            if user_id in user_states and "qr_msg_id" in user_states[user_id] and user_states[user_id]["qr_msg_id"]:
                try:
                    bot.delete_message(message.chat.id, user_states[user_id]["qr_msg_id"])
                except Exception:
                    pass
            del user_states[user_id]
            return
        bot.reply_to(message, "📸 *SEND SCREENSHOT*", parse_mode="Markdown", reply_markup=get_payment_reply_keyboard())
        return

    if message.photo:
        order_id = state["order_id"]
        platform = state["platform"]
        duration = state["duration"]
        plan_display = state.get("plan_display", duration)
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
            "⏳ *VERIFYING PAYMENT*",
            parse_mode="Markdown",
            reply_markup=get_main_menu_keyboard(user_id),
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
            f"🧾 *NEW PAYMENT*\n"
            f"├ *User:* {first_name} ({username_str})\n"
            f"├ *ID:* `{user_id}`\n"
            f"├ *Platform:* *{platform.upper()}*\n"
            f"├ *Plan:* *{plan_display}*\n"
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
        bot.answer_callback_query(call.id, "🔒 ADMIN ONLY", show_alert=True)
        return

    parts = call.data.split("_")
    action = parts[1]
    order_id = int(parts[2])
    row = orders_collection.find_one({"id": order_id})
    if not row:
        bot.answer_callback_query(call.id, "🕵️ NOT FOUND")
        return
    user_id = row["user_id"]
    platform = row.get("platform", "android")
    duration = row["duration"]
    plan_display = row.get("plan_display", duration)
    status = row["status"]
    if status not in ["pending", "pending_admin"]:
        bot.answer_callback_query(call.id, "🔒 ALREADY DONE", show_alert=True)
        return
    try:
        user_chat = bot.get_chat(user_id)
        u_name = user_chat.first_name if user_chat.first_name else "USER"
        u_uname = f"@{user_chat.username}" if user_chat.username else "NO USERNAME"
    except Exception:
        u_name = "USER"
        u_uname = "NO USERNAME"

    if action == "yes":
        key_row = keys_collection.find_one(
            {"platform": platform, "duration": duration, "status": "unused"},
            {"id": 1, "license_key": 1},
        )
        if not key_row:
            bot.answer_callback_query(call.id, "🪫 OUT OF STOCK", show_alert=True)
            return
        key_id = key_row["id"]
        license_key = key_row["license_key"]
        assigned_key = keys_collection.find_one_and_update(
            {"id": key_id, "status": "unused"},
            {"$set": {"status": "used", "assigned_to": user_id, "assigned_at": time.time()}},
            return_document=True,
        )
        if not assigned_key:
            bot.answer_callback_query(call.id, "⚡ ALREADY TAKEN", show_alert=True)
            return
        orders_collection.update_one({"id": order_id}, {"$set": {"status": "approved"}})
        bot.answer_callback_query(call.id, "✅ KEY SENT")
        try:
            bot.edit_message_caption(
                f"{call.message.caption}\n\n"
                f"🟢 *APPROVED*\n"
                f"├ *User:* {u_name} ({u_uname})\n"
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
                f"🎉 *PAYMENT APPROVED*\n"
                f"├ *Platform:* *{platform.upper()}*\n"
                f"├ *Plan:* *{plan_display}*\n"
                f"└ *Key:* `{license_key}`\n\n"
                f"📢 {CHANNEL_LINK}\n"
                f"👑 @{OWNER_USERNAME}",
                parse_mode="Markdown",
                reply_markup=get_main_menu_keyboard(user_id),
            )
        except Exception:
            pass
    else:
        orders_collection.delete_one({"id": order_id})
        bot.answer_callback_query(call.id, "❌ ORDER REJECTED")
        try:
            bot.edit_message_caption(
                f"{call.message.caption}\n\n🔴 *REJECTED*",
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                parse_mode="Markdown",
            )
        except Exception:
            pass
        try:
            bot.send_message(
                user_id,
                "⚠️ *PAYMENT REJECTED*",
                parse_mode="Markdown",
                reply_markup=get_main_menu_keyboard(user_id),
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
        bot.send_message(
            message.chat.id,
            "↩️ *MENU OPENED*",
            parse_mode="Markdown",
            reply_markup=get_main_menu_keyboard(user_id),
        )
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
    bot.send_message(
        message.chat.id,
        "🛑 *ORDER CANCELLED*",
        parse_mode="Markdown",
        reply_markup=get_main_menu_keyboard(user_id),
    )

# ============================================================
# RESET KEY
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("reset_"))
def handle_reset_key(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        bot.answer_callback_query(call.id, "🚫 USER BLOCKED", show_alert=True)
        return

    license_key = call.data.replace("reset_", "")
    bot.answer_callback_query(call.id, "🔁 RESET SENT", show_alert=True)
    reset_msg = (
        f"🔁 *RESET REQUEST*\n"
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
        bot.reply_to(message, "🎯 *REPLY USER*", parse_mode="Markdown")
        return

    admin_text = (message.text or "").strip().lower()
    if admin_text == "block":
        if target_user_id == ADMIN_ID:
            bot.reply_to(message, "🛡️ *ADMIN PROTECTED*", parse_mode="Markdown")
            return
        try:
            blocked_collection.update_one({"user_id": target_user_id}, {"$set": {"user_id": target_user_id}}, upsert=True)
            bot.reply_to(message, "🚫 *USER BLOCKED*", parse_mode="Markdown")
        except Exception:
            bot.reply_to(message, "⚠️ *BLOCK FAILED*", parse_mode="Markdown")
        return

    try:
        bot.copy_message(chat_id=target_user_id, from_chat_id=message.chat.id, message_id=message.id)
    except Exception:
        bot.reply_to(message, "⚠️ *SEND FAILED*", parse_mode="Markdown")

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

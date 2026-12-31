import io
import os
import html
import re
import threading
import time
import urllib.parse
import requests

from flask import Flask
import telebot
from telebot import types
from pymongo import MongoClient, ASCENDING
from pymongo.errors import DuplicateKeyError

try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PIL = True
except Exception:
    HAS_PIL = False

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

FAMGATEWAY_BASE_URL = "https://famgateway.in"
FAM_API_KEY = os.environ.get("FAM_API_KEY", "").strip()
http_session = requests.Session()

if not TOKEN:
    raise ValueError("BOT_TOKEN ENVIRONMENT VARIABLE IS NOT SET")

if not MONGODB_URI:
    raise ValueError("MONGODB_URI ENVIRONMENT VARIABLE IS NOT SET")

ADMIN_ID = 6795305850
UPI_ID = "8905094188@ybl"
UPI_NAME = "R2FSUNILYT"
OWNER_USERNAME = "R2FSUNILYT"
# Set OWNER_WHATSAPP_NUMBER in the hosting environment (country code + number, digits only).
OWNER_WHATSAPP_NUMBER = re.sub(r"\D", "", os.environ.get("OWNER_WHATSAPP_NUMBER", ""))
STORE_TITLE = "R2F STORE"
CHANNEL_LINK = "https://t.me/+YBATwAPAGSBjNjg1"
PROOF_CHANNEL = ""

QR_EXPIRE_SECONDS = 600
PAYMENT_SCREENSHOT_PROMPT = "✅ Automatic Payment Verification"

DEFAULT_QR_TEXT_TEMPLATE = (
    "{platform} · {plan} ×1\n"
    "💳 Method: UPI Direct Pay ({upi_id})\n"
    "💵 Exact Payable: ₹{amount}\n"
    "🧾 Order ID: {order_id}\n"
    "⏳ Expires in 10 minutes\n"
    "📱 Scan this QR with PhonePe, GPay, Paytm, or BHIM.\n\n"
    "✅ Payment is verified automatically. Your license key will be delivered after confirmation."
)

DEFAULT_ADMIN_SS_FOOTER = (
    "✨ Custom note niche set karein — Owner - @R2FSUNILYT\n"
    "Channel: https://t.me/+YBATwAPAGSBjNjg1"
)

DEFAULT_ADMIN_SS_CAPTION_TEMPLATE = (
    "💎 𝗣𝗔𝗬𝗠𝗘𝗡𝗧 𝗩𝗘𝗥𝗜𝗙𝗜𝗖𝗔𝗧𝗜𝗢𝗡\n"
    "━━━━━━━━━━━━━━━━━━\n"
    "🧾 Order: {gateway_order_id}  ·  #{order_id}\n"
    "👤 Buyer: {buyer_name}\n"
    "🔗 Username: {buyer_handle}\n"
    "🆔 User ID: {user_id}\n"
    "📦 Product: {platform} · {plan}\n"
    "💰 Payable: ₹{amount}\n"
    "🏦 UPI: {upi_id}\n"
    "🕒 Submitted: {time}\n"
    "━━━━━━━━━━━━━━━━━━\n"
    "⚡ 𝗔𝗗𝗠𝗜𝗡 𝗔𝗖𝗧𝗜𝗢𝗡\n"
    "Review the payment proof, then approve or reject below.\n\n"
)

DEFAULT_ADMIN_APPROVAL_BUTTONS = {"approve": "✅ Approve", "reject": "❌ Reject"}
DEFAULT_GENERATED_KEYS_TEMPLATE = (
    "✨ LICENSE KEYS GENERATED SUCCESSFULLY\n"
    "━━━━━━━━━━━━━━━━━━\n"
    "📱 Platform: {platform}\n"
    "📦 Plan: {plan}\n"
    "🔢 Quantity: {quantity}\n"
    "📦 Remaining Stock: {stock}\n"
    "━━━━━━━━━━━━━━━━━━\n"
    "🔐 Your Keys:\n{keys}\n\n"
    "⚠️ Keep these keys private and share them only with the intended customer."
)

DEFAULT_BUYER_AFTER_SS_MSG = (
    "⏳ Screenshot received! Admin approval ka wait karein — approve hote hi key mil jayegi.\n"
    "Owner - @R2FSUNILYT"
)

DEFAULT_ANDROID_BUYER_RECEIPT_TEMPLATE = (
    "__CE_0_6282802379632938853__NEW VERIFIED PURCHASE\n"
    "__CE_1_5229064374403998351__Product: {platform} {plan} \n"
    "__CE_2_5325547803936572038__Category: {platform}\n"
    "__CE_3_5409048419211682843__Amount: {amount}\n"
    "__CE_4_5409048419211682843__Method: : {upi_id} : {utr}\n"
    "__CE_5_5325547803936572038__Buyer:{buyer_name}{user_id}\n"
    "__CE_6_6278215586489049525__Order ID: {order_id}\n"
    "__CE_7_6278036872899861253__License: {license_key}\n"
    "__CE_8_5325547803936572038__Time: {time}\n"
    "__CE_9_6282802379632938853__Status:DELIVERED INSTANTLY __CE_10_6098087497068187870__"
)

DEFAULT_IOS_BUYER_RECEIPT_TEMPLATE = (
    "__CE_0_6282802379632938853__NEW VERIFIED IOS PURCHASE\n"
    "__CE_1_5229064374403998351__Product: {platform} {plan} \n"
    "__CE_2_5325547803936572038__Category: {platform}\n"
    "__CE_3_5409048419211682843__Amount: {amount}\n"
    "__CE_4_5409048419211682843__Method: : {upi_id} : {utr}\n"
    "__CE_5_5325547803936572038__Buyer:{buyer_name}{user_id}\n"
    "__CE_6_6278215586489049525__Order ID: {order_id}\n"
    "__CE_7_6278036872899861253__License: {license_key}\n"
    "__CE_8_5325547803936572038__Time: {time}\n"
    "__CE_9_6282802379632938853__Status:DELIVERED INSTANTLY __CE_10_6098087497068187870__"
)

DEFAULT_RECEIPT_TEMPLATES = {
    "buyer": {
        "template": DEFAULT_ANDROID_BUYER_RECEIPT_TEMPLATE,
        "token_map": [],
        "quote_spans": [],
        "btn_text": "Copy Key",
        "btn_custom_emoji_id": None,
    },
    "buyer_ios": {
        "template": DEFAULT_IOS_BUYER_RECEIPT_TEMPLATE,
        "token_map": [],
        "quote_spans": [],
        "btn_text": "Copy Key",
        "btn_custom_emoji_id": None,
    },
    "admin": {
        "template": (
            "🔔 NEW VERIFIED SALE\n\n"
            "👤 Buyer: {buyer_name} ({buyer_handle} · {user_id})\n"
            "🛒 Plan: {plan} ×1\n"
            "📱 Platform: {platform}\n"
            "💰 Amount: {amount}\n"
            "💳 UPI: {upi_id} · UTR: {utr}\n"
            "🔑 Key: {license_key}\n"
            "🧾 Order: {order_id}\n"
            "🕒 Time: {time}\n"
            "✨ Status: {status}"
        ),
        "token_map": [],
        "quote_spans": [],
        "btn_text": "Open Buyer DM",
        "btn_custom_emoji_id": None,
    },
}

DEFAULT_ANDROID_PLANS = [
    {"id": "android_5h", "duration": "5 Hour", "amount": 25, "fkey": "dur_5h"},
    {"id": "android_1d", "duration": "1 Day", "amount": 100, "fkey": "dur_1d"},
    {"id": "android_2d", "duration": "2 Day", "amount": 180, "fkey": "dur_2d"},
    {"id": "android_7d", "duration": "7 Day", "amount": 399, "fkey": "dur_7d"},
    {"id": "android_30d", "duration": "30 Day", "amount": 799, "fkey": "dur_30d"},
]

DEFAULT_WIN_IOS_PLANS = [
    {"id": "win_ios_1d", "duration": "1 Day", "amount": 150, "fkey": "dur_1d"},
    {"id": "win_ios_7d", "duration": "7 Day", "amount": 800, "fkey": "dur_7d"},
    {"id": "win_ios_30d", "duration": "30 Day", "amount": 1500, "fkey": "dur_30d"},
]

DEFAULT_AURIX_IOS_PLANS = [
    {"id": "aurix_ios_1d", "duration": "1 Day", "amount": 250, "fkey": "dur_1d"},
    {"id": "aurix_ios_7d", "duration": "7 Day", "amount": 800, "fkey": "dur_7d"},
    {"id": "aurix_ios_30d", "duration": "30 Day", "amount": 1500, "fkey": "dur_30d"},
]

def _format_inr_exact(amount):
    if amount is None or amount == "":
        return "0"
    s = str(amount).strip().replace("₹", "").replace(",", "")
    try:
        val = float(s)
        if val.is_integer():
            return str(int(val))
        return f"{val:g}"
    except Exception:
        return s

def mask_value_edges(value):
    s = str(value or "").strip()
    if not s:
        return "••••"
    if len(s) <= 4:
        return f"{s[:1]}••{s[-1:]}" if len(s) >= 2 else "••"
    return f"{s[:2]}...{s[-2:]}"

def two_word_toast(msg):
    cleaned = re.sub(r"__CE_\d+_[^_]+__", "", str(msg or "")).strip()
    words = [w for w in cleaned.split() if w]
    if not words:
        return "Done Now"
    if len(words) == 1:
        return f"{words[0][:14]} Ok"
    return f"{words[0][:14]} {words[1][:14]}"

def get_raw_user_name(user_obj):
    if not user_obj:
        return "User"
    raw = user_obj.first_name or user_obj.username
    return raw if raw else "User"

# ============================================================
# ALL EDITABLE FEATURES, MESSAGES & TOASTS (SAFE EMOJI SYSTEM)
# ============================================================
DEFAULT_FEATURES = {
    "welcome_msg": {
        "label": (
            "🔥Welcome to R2F Digital Store, {name}🍼!\n\n"
            "• Browse products & instant license keys\n"
            "• Pay securely via UPI QR\n"
            "• Send payment screenshot for instant approval\n\n"
            "Tap a button below to begin:"
        ),
        "emoji": "",
        "custom_emoji_id": None,
        "token_map": [],
        "quote_spans": [],
    },
    "purchase_header": {"label": "Select Store For {name}", "emoji": "", "custom_emoji_id": None, "token_map": [], "quote_spans": []},
    "main_menu": {"label": "Main Menu", "emoji": "", "custom_emoji_id": None, "token_map": [], "quote_spans": []},

    "purchase": {"label": "Purchase Key", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "my_keys": {"label": "My Keys", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "how_to_buy": {"label": "How to Buy", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "setup": {"label": "Setup Videos", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "live_stock": {"label": "Live Stock", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "language": {"label": "Language", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "language_hi": {"label": "हिंदी", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "language_en": {"label": "English", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "support": {"label": "Customer Care", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "super_admin": {"label": "Super Admin", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "broadcast": {"label": "Broadcast", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "gen_key": {"label": "Generate Key", "emoji": "", "custom_emoji_id": None, "token_map": []},

    "android": {"label": "Android", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "ios": {"label": "Ios", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "win_ios": {"label": "Win Ios", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "aurix_ios": {"label": "Aurix Ios", "emoji": "", "custom_emoji_id": None, "token_map": []},

    "plan_btn_android": {"label": "{duration} - ₹{amount} ({stock})", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "plan_btn_ios": {"label": "{loader} • {duration} - ₹{amount} ({stock})", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "ios_loader_btn": {"label": "{loader} ({stock})", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "stock_label": {"label": "Stock: {count}", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "out_of_stock_label": {"label": "Out Of Stock", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "plan_title_android": {"label": "{android} - {purchase}", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "plan_title_ios": {"label": "{ios} - {purchase}", "emoji": "", "custom_emoji_id": None, "token_map": []},

    "dur_5h": {"label": "5 Hour", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "dur_1d": {"label": "1 Day", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "dur_2d": {"label": "2 Day", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "dur_7d": {"label": "7 Day", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "dur_30d": {"label": "30 Day", "emoji": "", "custom_emoji_id": None, "token_map": []},

    "qr": {"label": "Qr Manager", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "manager": {"label": "Loader Mgr", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "feature_editor": {"label": "Feature Edit", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "plan_editor": {"label": "Price Edit", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "upload_link": {"label": "Upload Link", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "add_key": {"label": "Add Key", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "delete_key": {"label": "Delete Key", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "stock_mgr": {"label": "Stock", "emoji": "", "custom_emoji_id": None, "token_map": []},

    "custom_qr": {"label": "Generate Qr", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "edit_qr_text": {"label": "Edit Qr Text", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "edit_qr_expiry": {"label": "Edit QR Expiry", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "reset_qr": {"label": "Reset Qr Text", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "add_single": {"label": "Single Key", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "add_bulk": {"label": "Bulk Keys", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "del_single": {"label": "Del Single", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "del_all": {"label": "Del Plan", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "del_platform": {"label": "Del All", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "contact_owner": {"label": "Owner Chat", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "order_cancel": {"label": "Order Cancel", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "checkout_qr_btn": {"label": "Checkout QR", "emoji": "🛒", "custom_emoji_id": None, "token_map": []},
    "receipt_card": {"label": "Receipt Editor", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "admin_ss_footer": {"label": DEFAULT_ADMIN_SS_FOOTER, "emoji": "", "custom_emoji_id": None, "token_map": [], "quote_spans": []},
    "buyer_after_ss_msg": {"label": DEFAULT_BUYER_AFTER_SS_MSG, "emoji": "", "custom_emoji_id": None, "token_map": [], "quote_spans": []},
    "back": {"label": "Back", "emoji": "", "custom_emoji_id": None, "token_map": []},

    "toast_store_opened": {"label": "Store Opened", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_setup_ready": {"label": "Setup Ready", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_plans_loaded": {"label": "Plans Loaded", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_qr_ready": {"label": "QR Ready", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_qr_expired": {"label": "Expired QR", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_out_stock": {"label": "Out Stock", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_gateway_error": {"label": "UPI Error", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_key_copied": {"label": "Key Copied", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_reset_sent": {"label": "Reset Sent", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_key_deleted": {"label": "Key Deleted", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_blocked_user": {"label": "Blocked User", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_admin_only": {"label": "Admin Only", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_back_menu": {"label": "Back Menu", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_select_plan": {"label": "Select Plan", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_enter_count": {"label": "Enter Count", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_keys_created": {"label": "Keys Claimed", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_plans_reset": {"label": "Plans Reset", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_section_opened": {"label": "Section Opened", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_plan_selected": {"label": "Plan Selected", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_send_price": {"label": "Send Price", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_send_time": {"label": "Send Time", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_editor_list": {"label": "Editor List", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_all_reset": {"label": "All Reset", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_send_text": {"label": "Send Text", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_send_emoji": {"label": "Send Emoji", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_emoji_cleared": {"label": "Emoji Cleared", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_edit_opened": {"label": "Edit Opened", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_choose_method": {"label": "Choose Method", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_no_stock": {"label": "No Stock", "emoji": "", "custom_emoji_id": None, "token_map": []},
    "toast_stock_loaded": {"label": "Stock Loaded", "emoji": "", "custom_emoji_id": None, "token_map": []},
}

FEATURE_EDITOR_HIDE_KEYS = {
    "main_menu",
    "plan_btn_android",
    "plan_btn_ios",
    "ios_loader_btn",
    "stock_label",
    "out_of_stock_label",
    "plan_title_android",
    "plan_title_ios",
}

FEATURE_CATEGORIES = {
    "welcome_msg": "Menu",
    "purchase_header": "Menu",
    "purchase": "Menu",
    "my_keys": "Menu",
    "how_to_buy": "Menu",
    "setup": "Menu",
    "live_stock": "Menu",
    "support": "Menu",
    "back": "Menu",
    "order_cancel": "Store",
    "receipt_card": "Store",
    "admin_ss_footer": "Store",
    "buyer_after_ss_msg": "Store",
    "super_admin": "Admin",
    "broadcast": "Admin",
    "gen_key": "Admin",
    "qr": "Admin",
    "manager": "Admin",
    "feature_editor": "Admin",
    "plan_editor": "Admin",
    "upload_link": "Admin",
    "add_key": "Admin",
    "delete_key": "Admin",
    "stock_mgr": "Admin",
    "custom_qr": "Admin",
    "edit_qr_text": "Admin",
    "edit_qr_expiry": "Admin",
    "reset_qr": "Admin",
    "add_single": "Admin",
    "add_bulk": "Admin",
    "del_single": "Admin",
    "del_all": "Admin",
    "del_platform": "Admin",
    "android": "Store",
    "ios": "Store",
    "win_ios": "Store",
    "aurix_ios": "Store",
    "dur_5h": "Plan",
    "dur_1d": "Plan",
    "dur_2d": "Plan",
    "dur_7d": "Plan",
    "dur_30d": "Plan",
}

FEATURE_EDITOR_GRID_KEYS = [
    "welcome_msg", "purchase_header",
    "back", "purchase",
    "my_keys", "how_to_buy",
    "setup", "live_stock",
    "support", "language_hi", "language_en",
    "order_cancel", "receipt_card",
    "admin_ss_footer", "buyer_after_ss_msg",
    "android", "ios",
    "win_ios", "aurix_ios",
    "dur_5h", "dur_1d",
    "dur_2d", "dur_7d",
    "dur_30d", "gen_key",
    "super_admin", "broadcast",
    "qr", "manager",
    "feature_editor", "plan_editor",
    "upload_link", "add_key",
    "delete_key", "stock_mgr",
    "custom_qr", "edit_qr_text", "edit_qr_expiry",
    "reset_qr", "checkout_qr_btn", "add_single",
    "add_bulk", "del_single",
    "del_all", "del_platform",
]

RELATED_FEATURE_GROUPS = {
    "welcome_msg": ["purchase_header", "main_menu", "back"],
    "back": ["welcome_msg", "main_menu", "purchase", "super_admin"],
    "purchase": ["purchase_header", "order_cancel", "receipt_card", "android", "ios", "win_ios", "aurix_ios", "dur_5h", "dur_1d", "dur_2d", "dur_7d", "dur_30d"],
    "purchase_header": ["purchase", "order_cancel", "receipt_card", "android", "ios", "win_ios", "aurix_ios"],
    "order_cancel": ["purchase", "qr", "edit_qr_text"],
    "receipt_card": ["purchase", "admin_ss_footer", "buyer_after_ss_msg", "android", "ios", "my_keys"],
    "admin_ss_footer": ["buyer_after_ss_msg", "receipt_card"],
    "buyer_after_ss_msg": ["admin_ss_footer", "receipt_card"],
    "live_stock": ["android", "ios", "win_ios", "aurix_ios", "dur_5h", "dur_1d", "dur_2d", "dur_7d", "dur_30d"],
    "android": ["dur_5h", "dur_1d", "dur_2d", "dur_7d", "dur_30d"],
    "ios": ["win_ios", "aurix_ios", "dur_1d", "dur_7d", "dur_30d"],
    "super_admin": ["qr", "manager", "feature_editor", "plan_editor", "broadcast"],
    "qr": ["custom_qr", "edit_qr_text", "reset_qr", "order_cancel"],
    "manager": ["upload_link", "add_key", "delete_key", "stock_mgr", "add_single", "add_bulk", "del_single", "del_all", "del_platform"],
}

DURATION_FEATURE_KEYS = {
    "5 Hour": "dur_5h",
    "1 Day": "dur_1d",
    "2 Day": "dur_2d",
    "7 Day": "dur_7d",
    "30 Day": "dur_30d",
}

IOS_LOADER_FEATURE_KEYS = {
    "win_ios": "win_ios",
    "aurix_ios": "aurix_ios",
}

bot = telebot.TeleBot(TOKEN, threaded=True, num_threads=8)

# ============================================================
# MONGODB DATABASE
# ============================================================
try:
    mongo_client = MongoClient(
        MONGODB_URI,
        serverSelectionTimeoutMS=6000,
        connectTimeoutMS=6000,
        socketTimeoutMS=6000,
        maxPoolSize=20,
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

    keys_collection.create_index([("license_key", ASCENDING)], unique=True, name="unique_license_key")
    keys_collection.create_index([("platform", ASCENDING), ("duration", ASCENDING), ("status", ASCENDING)])
    keys_collection.create_index([("assigned_to", ASCENDING), ("status", ASCENDING)])
    orders_collection.create_index([("user_id", ASCENDING)])
    orders_collection.create_index([("platform", ASCENDING), ("duration", ASCENDING), ("status", ASCENDING)])
    loaders_collection.create_index([("loader_key", ASCENDING)], unique=True, name="unique_loader_key")
    blocked_collection.create_index([("user_id", ASCENDING)], unique=True, name="unique_blocked_user")
    users_collection.create_index([("user_id", ASCENDING)], unique=True, name="unique_user_id")
    print("MONGODB CONNECTED SUCCESSFULLY!")
except Exception as e:
    raise RuntimeError(f"MONGODB CONNECTION FAILED: {e}")


# ============================================================
# USER LANGUAGE SETTINGS
# ============================================================
LANGUAGE_TEXT = {
    "en": {
        "purchase": "💎 Purchase Key", "my_keys": "🔑 My Keys",
        "how_to_buy": "📘 How to Buy", "setup": "🎥 Setup Videos",
        "language": "🌐 Language", "support": "🛟 Customer Care",
        "choose_language": "🌐 <b>Select your language</b>\nChoose the language for bot messages and buttons.",
        "language_saved": "✅ Language changed to English.",
        "no_keys": "You don't have any keys yet.",
        "care_message": "Need help? If you have any issue with your purchase, payment, or setup, contact our support team using the button below.",
        "care_button": "Contact Support (Online)",
        "how_to_buy_body": "📘 <b>How to Buy</b>\n\n1. Tap <b>Buy License</b>.\n2. Select your platform (Android or iOS).\n3. Choose your preferred plan.\n4. Scan the payment QR and pay the exact amount shown.\n5. Payment is verified automatically. Once confirmed, your license key is delivered automatically in this chat.\n\n📢 <b>Official Updates:</b> Join our channel using the link below.",
    },
    "hi": {
        "purchase": "💎 Purchase Key", "my_keys": "🔑 मेरी कीज़",
        "how_to_buy": "📘 खरीदने का तरीका", "setup": "🎥 सेटअप वीडियो",
        "language": "🌐 भाषा बदलें", "support": "🛟 कस्टमर केयर",
        "choose_language": "🌐 <b>अपनी भाषा चुनें</b>\nबॉट के मैसेज और बटन इसी भाषा में दिखेंगे।",
        "language_saved": "✅ भाषा हिंदी कर दी गई है।",
        "no_keys": "अभी आपके अकाउंट में कोई की उपलब्ध नहीं है।",
        "care_message": "मदद चाहिए? खरीदारी, पेमेंट या सेटअप में कोई समस्या हो तो नीचे दिए गए बटन से हमारी सपोर्ट टीम से संपर्क करें।",
        "care_button": "ऑनलाइन सपोर्ट से संपर्क करें",
        "how_to_buy_body": "📘 <b>खरीदने का तरीका</b>\n\n1. <b>लाइसेंस खरीदें</b> पर टैप करें।\n2. अपना प्लेटफॉर्म (Android या iOS) चुनें।\n3. अपनी पसंद का प्लान चुनें।\n4. पेमेंट QR स्कैन करके दिखाई गई सही राशि का भुगतान करें।\n5. पेमेंट अपने आप verify होगा। पुष्टि होते ही आपकी लाइसेंस की इसी चैट में अपने आप भेज दी जाएगी।\n\n📢 <b>आधिकारिक अपडेट:</b> नीचे दिए गए लिंक से हमारा चैनल जॉइन करें।",
    },
}

def get_user_language(user_id):
    try:
        doc = users_collection.find_one({"user_id": int(user_id)}, {"language": 1})
        return "hi" if doc and doc.get("language") == "hi" else "en"
    except Exception:
        return "en"

def set_user_language(user_id, language):
    language = "hi" if language == "hi" else "en"
    users_collection.update_one(
        {"user_id": int(user_id)},
        {"$set": {"language": language, "updated_at": time.time()}},
        upsert=True,
    )

def lang_text(user_id, key):
    return LANGUAGE_TEXT[get_user_language(user_id)].get(key, key)

def get_language_keyboard(user_id=None):
    markup = types.InlineKeyboardMarkup(row_width=2)
    hi_text = feat_plain_button_text("language_hi") or "हिंदी"
    en_text = feat_plain_button_text("language_en") or "English"
    markup.row(
        build_inline_button(hi_text, callback_data="set_language_hi", feat_key="language_hi"),
        build_inline_button(en_text, callback_data="set_language_en", feat_key="language_en"),
    )
    markup.add(build_inline_button(feat_plain_button_text("back") or "Back", callback_data="ui_back_home", feat_key="back"))
    return markup

# ============================================================
# RECEIPT TEMPLATES (BUYER ANDROID / BUYER IOS / ADMIN + BUTTONS)
# ============================================================
_RECEIPT_TPL_CACHE = {"data": None, "expires_at": 0.0}

def get_receipt_templates(force_refresh=False):
    now = time.time()
    if not force_refresh and _RECEIPT_TPL_CACHE["data"] is not None and now < _RECEIPT_TPL_CACHE["expires_at"]:
        return _RECEIPT_TPL_CACHE["data"]

    merged = {k: v.copy() for k, v in DEFAULT_RECEIPT_TEMPLATES.items()}
    try:
        doc = settings_collection.find_one({"_id": "receipt_templates"})
        if doc and isinstance(doc.get("targets"), dict):
            for target in ("buyer", "buyer_ios", "admin"):
                raw = doc["targets"].get(target)
                if isinstance(raw, dict):
                    base = merged[target].copy()
                    if isinstance(raw.get("template"), str) and raw["template"].strip():
                        base["template"] = raw["template"]
                    if isinstance(raw.get("token_map"), list):
                        base["token_map"] = raw["token_map"]
                    if isinstance(raw.get("quote_spans"), list):
                        base["quote_spans"] = raw["quote_spans"]
                    if isinstance(raw.get("btn_text"), str) and raw["btn_text"].strip():
                        base["btn_text"] = raw["btn_text"].strip()
                    ceid = raw.get("btn_custom_emoji_id")
                    base["btn_custom_emoji_id"] = str(ceid).strip() if ceid else None
                    merged[target] = base
    except Exception:
        pass

    _RECEIPT_TPL_CACHE["data"] = merged
    _RECEIPT_TPL_CACHE["expires_at"] = now + 60.0
    return merged

def update_receipt_template(target, template=None, token_map=None, quote_spans=None, btn_text=None, btn_custom_emoji_id=None, clear_btn_emoji=False):
    if target not in DEFAULT_RECEIPT_TEMPLATES:
        return False
    current = {k: v.copy() for k, v in get_receipt_templates(force_refresh=True).items()}
    cfg = current[target]
    if template is not None and template.strip():
        cfg["template"] = template
    if token_map is not None:
        cfg["token_map"] = token_map
    if quote_spans is not None:
        cfg["quote_spans"] = quote_spans
    if btn_text is not None and btn_text.strip():
        cfg["btn_text"] = btn_text.strip()
    if clear_btn_emoji:
        cfg["btn_custom_emoji_id"] = None
    elif btn_custom_emoji_id is not None:
        cleaned = str(btn_custom_emoji_id).strip()
        cfg["btn_custom_emoji_id"] = cleaned if cleaned else None

    current[target] = cfg
    _RECEIPT_TPL_CACHE["data"] = current
    _RECEIPT_TPL_CACHE["expires_at"] = time.time() + 60.0
    settings_collection.update_one(
        {"_id": "receipt_templates"},
        {"$set": {"targets": current}},
        upsert=True,
    )
    return True

def reset_receipt_templates():
    reset_map = {k: v.copy() for k, v in DEFAULT_RECEIPT_TEMPLATES.items()}
    _RECEIPT_TPL_CACHE["data"] = reset_map
    _RECEIPT_TPL_CACHE["expires_at"] = time.time() + 60.0
    settings_collection.update_one(
        {"_id": "receipt_templates"},
        {"$set": {"targets": reset_map}},
        upsert=True,
    )

# ============================================================
# DYNAMIC PLANS
# ============================================================
def get_default_plans_map():
    return {
        "android": [p.copy() for p in DEFAULT_ANDROID_PLANS],
        "win_ios": [p.copy() for p in DEFAULT_WIN_IOS_PLANS],
        "aurix_ios": [p.copy() for p in DEFAULT_AURIX_IOS_PLANS],
    }

def get_all_plans():
    plans_map = get_default_plans_map()
    try:
        doc = settings_collection.find_one({"_id": "custom_plans"})
        if doc and isinstance(doc.get("plans"), dict):
            for group_key in ["android", "win_ios", "aurix_ios"]:
                custom_list = doc["plans"].get(group_key)
                if isinstance(custom_list, list) and custom_list:
                    default_by_id = {item["id"]: item for item in plans_map[group_key]}
                    merged = []
                    for item in custom_list:
                        if isinstance(item, dict) and item.get("id"):
                            base = default_by_id.get(item["id"], {"id": item["id"], "duration": "1 Day", "amount": 100, "fkey": "dur_1d"}).copy()
                            dur = str(item.get("duration") or base["duration"]).strip()
                            amt = int(item.get("amount", base["amount"]))
                            if amt > 0 and dur:
                                base["duration"] = dur
                                base["amount"] = amt
                                merged.append(base)
                    if merged:
                        plans_map[group_key] = merged
    except Exception:
        pass
    return plans_map

def update_plan_config(group_key, plan_id, duration=None, amount=None):
    plans_map = get_all_plans()
    if group_key not in plans_map:
        return False
    updated = False
    for item in plans_map[group_key]:
        if item["id"] == plan_id:
            if duration is not None and str(duration).strip():
                item["duration"] = str(duration).strip()
            if amount is not None and int(amount) > 0:
                item["amount"] = int(amount)
            updated = True
            break
    if not updated:
        return False
    settings_collection.update_one(
        {"_id": "custom_plans"},
        {"$set": {"plans": plans_map}},
        upsert=True,
    )
    return True

def reset_all_plans():
    settings_collection.update_one(
        {"_id": "custom_plans"},
        {"$set": {"plans": get_default_plans_map()}},
        upsert=True,
    )

def get_android_plans_tuples():
    return [(f"{p['duration']} - ₹{p['amount']}", p["duration"], p["amount"]) for p in get_all_plans()["android"]]

def get_ios_loader_plans_map():
    pm = get_all_plans()
    return {
        "win_ios": ("Win Ios", [(f"{p['duration']} - ₹{p['amount']}", p["duration"], p["amount"]) for p in pm["win_ios"]]),
        "aurix_ios": ("Aurix Ios", [(f"{p['duration']} - ₹{p['amount']}", p["duration"], p["amount"]) for p in pm["aurix_ios"]]),
    }

def get_android_durations():
    return [p["duration"] for p in get_all_plans()["android"]]

def get_ios_durations():
    pm = get_all_plans()
    seen = []
    for g in ["win_ios", "aurix_ios"]:
        for p in pm[g]:
            if p["duration"] not in seen:
                seen.append(p["duration"])
    return seen or ["1 Day", "7 Day", "30 Day"]

# ============================================================
# STOCK KEY CLAIM HELPER
# ============================================================
def claim_keys_from_stock(platform, duration, count=1, assigned_to=None):
    target_count = max(1, min(int(count), 50))
    available = keys_collection.count_documents(
        {"platform": platform, "duration": duration, "status": "unused"}
    )
    if available < target_count:
        return [], available

    claimed = []
    for _ in range(target_count):
        doc = keys_collection.find_one_and_update(
            {"platform": platform, "duration": duration, "status": "unused"},
            {
                "$set": {
                    "status": "used",
                    "assigned_to": assigned_to if assigned_to is not None else ADMIN_ID,
                    "assigned_at": time.time(),
                }
            },
            return_document=True,
        )
        if not doc:
            break
        claimed.append(doc["license_key"])

    remaining = keys_collection.count_documents(
        {"platform": platform, "duration": duration, "status": "unused"}
    )
    return claimed, remaining

# ============================================================
# DYNAMIC FEATURE SYSTEM (SAFE MERGE)
# ============================================================
_FEATURES_CACHE = {"data": None, "expires_at": 0.0}

def get_features(force_refresh=False):
    now = time.time()
    if not force_refresh and _FEATURES_CACHE["data"] is not None and now < _FEATURES_CACHE["expires_at"]:
        return _FEATURES_CACHE["data"]

    features = {k: v.copy() for k, v in DEFAULT_FEATURES.items()}
    try:
        doc = settings_collection.find_one({"_id": "custom_features"})
        if doc and isinstance(doc.get("features"), dict):
            for k, v in doc["features"].items():
                if k not in DEFAULT_FEATURES or not isinstance(v, dict):
                    continue
                base = features.get(k, {"label": k.replace("_", " "), "emoji": "", "custom_emoji_id": None, "token_map": [], "quote_spans": []}).copy()
                if isinstance(v.get("label"), str) and v["label"].strip():
                    base["label"] = v["label"]
                if isinstance(v.get("emoji"), str):
                    base["emoji"] = v["emoji"]
                ceid = v.get("custom_emoji_id")
                if isinstance(ceid, str) and ceid.strip():
                    base["custom_emoji_id"] = ceid.strip()
                if isinstance(v.get("token_map"), list):
                    base["token_map"] = v["token_map"]
                if isinstance(v.get("quote_spans"), list):
                    base["quote_spans"] = v["quote_spans"]
                features[k] = base
    except Exception:
        pass

    _FEATURES_CACHE["data"] = features
    _FEATURES_CACHE["expires_at"] = now + 60.0
    return features

def update_feature_config(key, label=None, emoji=None, custom_emoji_id=None, clear_custom_emoji=False, token_map=None, quote_spans=None):
    features = {k: v.copy() for k, v in get_features(force_refresh=True).items()}
    base = features.get(key, {"label": key.replace("_", " "), "emoji": "", "custom_emoji_id": None, "token_map": [], "quote_spans": []}).copy()

    if label is not None and label.strip():
        base["label"] = label
    if token_map is not None:
        base["token_map"] = token_map
    if quote_spans is not None:
        base["quote_spans"] = quote_spans
    if emoji is not None:
        base["emoji"] = emoji
    if clear_custom_emoji:
        base["custom_emoji_id"] = None
        base["emoji"] = ""
        base["token_map"] = []
    elif custom_emoji_id is not None:
        cleaned_id = str(custom_emoji_id).strip()
        base["custom_emoji_id"] = cleaned_id if cleaned_id else base.get("custom_emoji_id")

    features[key] = base
    _FEATURES_CACHE["data"] = features
    _FEATURES_CACHE["expires_at"] = time.time() + 60.0

    settings_collection.update_one(
        {"_id": "custom_features"},
        {"$set": {"features": features}},
        upsert=True,
    )

def reset_single_feature(key):
    if key not in DEFAULT_FEATURES:
        return False
    features = {k: v.copy() for k, v in get_features(force_refresh=True).items()}
    features[key] = DEFAULT_FEATURES[key].copy()
    _FEATURES_CACHE["data"] = features
    _FEATURES_CACHE["expires_at"] = time.time() + 60.0
    settings_collection.update_one(
        {"_id": "custom_features"},
        {"$set": {"features": features}},
        upsert=True,
    )
    return True

def reset_all_features(force=False):
    if not force:
        return False
    reset_map = {k: v.copy() for k, v in DEFAULT_FEATURES.items()}
    _FEATURES_CACHE["data"] = reset_map
    _FEATURES_CACHE["expires_at"] = time.time() + 60.0
    settings_collection.update_one(
        {"_id": "custom_features"},
        {"$set": {"features": reset_map}},
        upsert=True,
    )
    return True

def feat_cfg(key):
    default_item = DEFAULT_FEATURES.get(key, {"label": key.replace("_", " "), "emoji": "", "custom_emoji_id": None, "token_map": [], "quote_spans": []})
    return get_features().get(key, default_item).copy()

def _normalise_pasted_template_text(value):
    value = html.unescape(str(value or ""))
    value = value.replace(r"\_", "_")
    return value

def _legacy_ce_tokens_from_text(value):
    found = []
    pattern = re.compile(r"__CE_(\d+)_([0-9]{5,})__")
    def replace_marker(match):
        idx = len(found)
        token = f"__R2FCE_{idx}_{match.group(2)}__"
        found.append((token, "✨", str(match.group(2))))
        return token
    return pattern.sub(replace_marker, value), found

def _strip_ce_markers_for_editor(value):
    return re.sub(r"__CE_\d+_[0-9]+__|__R2FCE_\d+_[0-9]+__", "", str(value or ""))

def _render_feature_raw(key, user_name=None, show_ce_ids=False):
    f = feat_cfg(key)
    raw_lbl = _normalise_pasted_template_text(f.get("label", ""))
    if user_name is not None:
        raw_lbl = raw_lbl.replace("{name}", str(user_name)).replace("{user}", str(user_name))
    raw_lbl, legacy_tokens = _legacy_ce_tokens_from_text(raw_lbl)
    token_map = list(f.get("token_map") or [])
    known_tokens = {str(item[0]) for item in token_map if isinstance(item, (list, tuple)) and len(item) >= 3}
    token_map.extend(item for item in legacy_tokens if item[0] not in known_tokens)
    rendered, ents = render_template_and_entities(
        raw_lbl,
        token_map=token_map,
        quote_spans=f.get("quote_spans") or [],
        show_ce_ids=show_ce_ids,
    )
    emo = (f.get("emoji") or "").strip()
    if emo and not (f.get("token_map") or []):
        if not rendered.startswith(emo):
            rendered = f"{emo} {rendered}".strip()
            emo_units = len(emo.encode("utf-16-le")) // 2
            shifted_ents = [
                types.MessageEntity(
                    type=e.type,
                    offset=e.offset + emo_units + 1,
                    length=e.length,
                    custom_emoji_id=e.custom_emoji_id,
                )
                for e in ents
            ]
            if f.get("custom_emoji_id"):
                shifted_ents.append(
                    types.MessageEntity(
                        type="custom_emoji",
                        offset=0,
                        length=emo_units,
                        custom_emoji_id=str(f["custom_emoji_id"]),
                    )
                )
            ents = shifted_ents
    return rendered, ents

def feat_text(key, user_name=None):
    rendered, _ = _render_feature_raw(key, user_name=user_name)
    return rendered

def feat_custom_id(key):
    ceid = feat_cfg(key).get("custom_emoji_id")
    if ceid:
        return str(ceid).strip()
    tmap = feat_cfg(key).get("token_map") or []
    for item in tmap:
        if isinstance(item, (list, tuple)) and len(item) >= 3 and item[2]:
            return str(item[2]).strip()
    return None

def feat_plain_button_text(key, user_name=None):
    f = feat_cfg(key)
    raw_lbl = f.get("label", "")
    if user_name is not None:
        raw_lbl = raw_lbl.replace("{name}", str(user_name)).replace("{user}", str(user_name))

    has_ceid = bool(feat_custom_id(key))
    for tok_item in (f.get("token_map") or []):
        if isinstance(tok_item, (list, tuple)) and len(tok_item) >= 2:
            raw_lbl = raw_lbl.replace(tok_item[0], "" if has_ceid else tok_item[1])

    raw_lbl = re.sub(r"__CE_\d+_[^_]+__|__R2FCE_\d+_[^_]+__", "", raw_lbl).strip()
    emo = (f.get("emoji") or "").strip()

    if has_ceid:
        if emo and raw_lbl.startswith(emo):
            raw_lbl = raw_lbl[len(emo):].strip()
        return raw_lbl.strip()

    if emo and not raw_lbl.startswith(emo):
        return f"{emo} {raw_lbl}".strip()
    return raw_lbl.strip()

def feat_emoji(key):
    return (feat_cfg(key).get("emoji") or "").strip()

def feat_label(key, user_name=None):
    f = feat_cfg(key)
    lbl = f.get("label", "")
    if user_name is not None:
        lbl = lbl.replace("{name}", str(user_name)).replace("{user}", str(user_name))

    has_ceid = bool(feat_custom_id(key))
    for tok_item in (f.get("token_map") or []):
        if isinstance(tok_item, (list, tuple)) and len(tok_item) >= 2:
            lbl = lbl.replace(tok_item[0], "" if has_ceid else tok_item[1])

    lbl = re.sub(r"__CE_\d+_[^_]+__|__R2FCE_\d+_[^_]+__", "", lbl).strip()
    emo = (f.get("emoji") or "").strip()
    if has_ceid and emo and lbl.startswith(emo):
        lbl = lbl[len(emo):].strip()
    return lbl.strip()

def format_feature_template(key, **kwargs):
    tpl = feat_label(key)
    for k, v in kwargs.items():
        tpl = tpl.replace(f"{{{k}}}", str(v))
    return tpl.strip()

def build_inline_button(text, callback_data=None, url=None, feat_key=None, extra_feat_keys=None):
    btn_kwargs = {"text": text}
    if callback_data is not None:
        btn_kwargs["callback_data"] = callback_data
    if url is not None:
        btn_kwargs["url"] = url

    ceid = feat_custom_id(feat_key) if feat_key else None
    if not ceid and extra_feat_keys:
        for fk in extra_feat_keys:
            cid = feat_custom_id(fk)
            if cid:
                ceid = cid
                break

    if ceid:
        try:
            btn_kwargs["icon_custom_emoji_id"] = str(ceid)
            return types.InlineKeyboardButton(**btn_kwargs)
        except TypeError:
            btn_kwargs.pop("icon_custom_emoji_id", None)
            btn = types.InlineKeyboardButton(**btn_kwargs)
            try:
                btn.icon_custom_emoji_id = str(ceid)
            except Exception:
                pass
            return btn

    return types.InlineKeyboardButton(**btn_kwargs)

def toast_ok(call, toast_key_or_text="Done Now"):
    if toast_key_or_text in DEFAULT_FEATURES:
        txt = feat_text(toast_key_or_text)
    else:
        txt = str(toast_key_or_text)
    try:
        bot.answer_callback_query(call.id)
    except Exception:
        pass

def dur_feat(duration_str):
    fkey = DURATION_FEATURE_KEYS.get(duration_str)
    if fkey:
        cfg = feat_cfg(fkey)
        cfg["label"] = feat_label(fkey, duration_str) or duration_str
        cfg["emoji"] = feat_emoji(fkey)
        cfg["custom_emoji_id"] = feat_custom_id(fkey)
        return cfg
    return {"label": duration_str, "emoji": "", "custom_emoji_id": None, "token_map": []}

def ios_loader_feat(loader_key):
    fkey = IOS_LOADER_FEATURE_KEYS.get(loader_key, "ios")
    cfg = feat_cfg(fkey)
    cfg["emoji"] = feat_emoji(fkey)
    cfg["custom_emoji_id"] = feat_custom_id(fkey)
    return cfg

def is_order_cancel_text(text):
    cleaned = (text or "").strip().lower()
    if not cleaned:
        return False
    if cleaned in {"order cancel", "cancel order"}:
        return True
    lbl = feat_plain_button_text("order_cancel").lower()
    raw_lbl = feat_label("order_cancel").lower()
    return cleaned in {x for x in (lbl, raw_lbl) if x}

def find_feature_key_by_button_text(text):
    cleaned = (text or "").strip()
    if not cleaned:
        return None
    for language_code in ("en", "hi"):
        for feature_key in ("purchase", "my_keys", "how_to_buy", "setup", "language", "support"):
            if cleaned == LANGUAGE_TEXT[language_code].get(feature_key):
                return feature_key
    if is_order_cancel_text(cleaned):
        return "order_cancel"
    # Match the actual visible menu text even when an admin edits a feature label.
    for key in ("purchase", "my_keys", "how_to_buy", "setup", "language", "support"):
        candidates = {feat_plain_button_text(key), feat_label(key)}
        candidates.update(LANGUAGE_TEXT[lc].get(key, "") for lc in ("en", "hi"))
        normalised = set()
        for candidate in candidates:
            candidate = str(candidate or "").strip()
            if candidate:
                normalised.add(candidate.casefold())
                normalised.add(re.sub(r"^[^A-Za-zА-Яа-яЁё\u0900-\u097F]+", "", candidate).strip().casefold())
        if cleaned.casefold() in normalised:
            return key
    features = get_features()
    for k in features.keys():
        if k.startswith("toast_") or k in ["welcome_msg", "purchase_header", "admin_ss_footer", "buyer_after_ss_msg"]:
            continue
        btn_txt = feat_plain_button_text(k)
        raw_lbl = feat_label(k)
        if cleaned.lower() in [btn_txt.lower(), raw_lbl.lower()]:
            return k
    return None

def extract_custom_emoji_ids_from_message(message):
    results = []
    text_source = message.text or message.caption or ""
    ents = list(message.entities or []) + list(message.caption_entities or [])
    for ent in ents:
        if ent.type == "custom_emoji" and ent.custom_emoji_id:
            utf16_bytes = text_source.encode("utf-16-le")
            start_byte = ent.offset * 2
            end_byte = (ent.offset + ent.length) * 2
            emo_char = utf16_bytes[start_byte:end_byte].decode("utf-16-le", errors="ignore")
            results.append((emo_char or "✦", str(ent.custom_emoji_id)))
    return results

def extract_quote_spans_from_message(message):
    text_source = message.text or message.caption or ""
    ents = list(message.entities or []) + list(message.caption_entities or [])
    utf16_bytes = text_source.encode("utf-16-le")
    spans = []
    for ent in ents:
        if ent.type in ("blockquote", "expandable_blockquote"):
            s_byte = ent.offset * 2
            e_byte = (ent.offset + ent.length) * 2
            if 0 <= s_byte <= e_byte <= len(utf16_bytes):
                q_text = utf16_bytes[s_byte:e_byte].decode("utf-16-le", errors="ignore")
                spans.append({
                    "type": ent.type,
                    "offset": ent.offset,
                    "length": ent.length,
                    "text": q_text,
                })
    return spans

def extract_custom_emoji_tokens_from_message(message):
    tokens = []
    text_source = message.text or message.caption or ""
    ents = list(message.entities or []) + list(message.caption_entities or [])
    sorted_ents = sorted(
        [e for e in ents if e.type == "custom_emoji" and e.custom_emoji_id],
        key=lambda e: e.offset,
    )
    utf16_bytes = text_source.encode("utf-16-le")
    for idx, ent in enumerate(sorted_ents):
        start_byte = ent.offset * 2
        end_byte = (ent.offset + ent.length) * 2
        emo_char = utf16_bytes[start_byte:end_byte].decode("utf-16-le", errors="ignore") or "✦"
        token_str = f"__CE_{idx}_{ent.custom_emoji_id}__"
        tokens.append({
            "index": idx,
            "emo_char": emo_char,
            "custom_emoji_id": str(ent.custom_emoji_id),
            "token": token_str,
            "offset": ent.offset,
            "length": ent.length,
        })
    return tokens

def build_template_from_message_with_tokens(message):
    text_source = _normalise_pasted_template_text(message.text or message.caption or "")
    tokens = extract_custom_emoji_tokens_from_message(message)
    quote_spans = extract_quote_spans_from_message(message)

    marker_pattern = re.compile(r"__CE_(\d+)_([0-9]{5,})__")
    marker_tokens = []
    marker_cursor = 0
    marker_output_units = 0
    def replace_marker(match):
        nonlocal marker_cursor, marker_output_units
        idx = len(marker_tokens)
        token = f"__R2FCE_{idx}_{match.group(2)}__"
        prefix = text_source[marker_cursor:match.start()]
        offset_units = marker_output_units + len(prefix.encode("utf-16-le")) // 2
        token_units = len(token.encode("utf-16-le")) // 2
        marker_tokens.append({
            "index": idx,
            "emo_char": "✨",
            "custom_emoji_id": str(match.group(2)),
            "token": token,
            "offset": offset_units,
            "length": token_units,
        })
        marker_cursor = match.end()
        marker_output_units = offset_units + token_units
        return token
    text_source = marker_pattern.sub(replace_marker, text_source)
    if marker_tokens:
        tokens.extend(marker_tokens)
    if not tokens:
        return text_source, [], quote_spans

    utf16_bytes = text_source.encode("utf-16-le")
    pieces = []
    last_byte = 0
    for tk in tokens:
        s_byte = tk["offset"] * 2
        e_byte = (tk["offset"] + tk["length"]) * 2
        if s_byte >= last_byte and e_byte <= len(utf16_bytes):
            pieces.append(utf16_bytes[last_byte:s_byte].decode("utf-16-le", errors="ignore"))
            pieces.append(tk["token"])
            last_byte = e_byte
    if last_byte < len(utf16_bytes):
        pieces.append(utf16_bytes[last_byte:].decode("utf-16-le", errors="ignore"))

    template_with_tokens = "".join(pieces)
    token_map = [(tk["token"], tk["emo_char"], tk["custom_emoji_id"]) for tk in tokens]
    return template_with_tokens, token_map, quote_spans

def render_template_and_entities(template_str, token_map=None, context_vars=None, quote_spans=None, show_ce_ids=False):
    rendered = template_str or ""
    if context_vars:
        for k, v in context_vars.items():
            rendered = rendered.replace(f"{{{k}}}", str(v))

    entities = []
    for tok_item in (token_map or []):
        if isinstance(tok_item, (list, tuple)) and len(tok_item) >= 3:
            tok_str, emo_char, ceid = tok_item[0], tok_item[1], str(tok_item[2])
            while tok_str in rendered:
                idx_char = rendered.find(tok_str)
                prefix_units = len(rendered[:idx_char].encode("utf-16-le")) // 2
                emo_units = len(emo_char.encode("utf-16-le")) // 2
                rendered = rendered[:idx_char] + emo_char + rendered[idx_char + len(tok_str):]
                entities.append(
                    types.MessageEntity(
                        type="custom_emoji",
                        offset=prefix_units,
                        length=emo_units,
                        custom_emoji_id=ceid,
                    )
                )

    if not show_ce_ids:
        rendered = _strip_ce_markers_for_editor(rendered)

    for qs in (quote_spans or []):
        if not isinstance(qs, dict):
            continue
        q_type = qs.get("type") or "blockquote"
        q_txt = qs.get("text") or ""
        if q_txt and q_txt in rendered:
            idx_char = rendered.find(q_txt)
            offset_u = len(rendered[:idx_char].encode("utf-16-le")) // 2
            length_u = len(q_txt.encode("utf-16-le")) // 2
            entities.append(types.MessageEntity(type=q_type, offset=offset_u, length=length_u))
        elif isinstance(qs.get("offset"), int) and isinstance(qs.get("length"), int):
            max_u = len(rendered.encode("utf-16-le")) // 2
            if 0 <= qs["offset"] < max_u and qs["offset"] + qs["length"] <= max_u:
                entities.append(types.MessageEntity(type=q_type, offset=qs["offset"], length=qs["length"]))

    return rendered, entities

def collect_all_feature_bindings(extra_bindings=None):
    bindings = []
    seen = set()
    feats = get_features()
    for _, cfg in feats.items():
        emo = cfg.get("emoji")
        ceid = cfg.get("custom_emoji_id")
        if emo and ceid and (emo, str(ceid)) not in seen:
            seen.add((emo, str(ceid)))
            bindings.append((emo, str(ceid)))
        for tk in (cfg.get("token_map") or []):
            if isinstance(tk, (list, tuple)) and len(tk) >= 3 and tk[1] and tk[2]:
                pair = (tk[1], str(tk[2]))
                if pair not in seen:
                    seen.add(pair)
                    bindings.append(pair)
    for emo, ceid in (extra_bindings or []):
        if emo and ceid and (emo, str(ceid)) not in seen:
            seen.add((emo, str(ceid)))
            bindings.append((emo, str(ceid)))
    return bindings

def _build_entities_from_bindings(text, emoji_bindings):
    entities = []
    if not text or not emoji_bindings:
        return entities
    utf16_text = text.encode("utf-16-le")
    seen_spans = set()
    for emo_str, ceid in emoji_bindings:
        if not emo_str or not ceid:
            continue
        emo_utf16 = emo_str.encode("utf-16-le")
        emo_units = len(emo_utf16) // 2
        pos = 0
        while True:
            idx = utf16_text.find(emo_utf16, pos)
            if idx == -1:
                break
            if idx % 2 == 0:
                offset = idx // 2
                span = (offset, emo_units)
                if span not in seen_spans:
                    seen_spans.add(span)
                    entities.append(
                        types.MessageEntity(
                            type="custom_emoji",
                            offset=offset,
                            length=emo_units,
                            custom_emoji_id=str(ceid),
                        )
                    )
            pos = idx + len(emo_utf16)
    return entities

def _append_mono_entity(text, entities_list, target_value):
    if not target_value or target_value == "HIDDEN" or not text:
        return
    idx = text.find(target_value)
    if idx == -1:
        return
    offset = len(text[:idx].encode("utf-16-le")) // 2
    length = len(target_value.encode("utf-16-le")) // 2
    if offset + length <= len(text.encode("utf-16-le")) // 2:
        entities_list.append(types.MessageEntity(type="code", offset=offset, length=length))

def _apply_full_bold_entities(text, entities_list):
    if not text:
        return
    total_units = len(text.encode("utf-16-le")) // 2
    if total_units <= 0:
        return
    has_bold = any(getattr(e, "type", None) == "bold" and e.offset == 0 and e.length == total_units for e in entities_list)
    if not has_bold:
        entities_list.insert(0, types.MessageEntity(type="bold", offset=0, length=total_units))

def _clean_markup_and_shift_entities(source_text, entities):
    source_text = source_text or ""
    out = []
    unit_map = [0]
    old_units = 0
    new_units = 0
    for ch in source_text:
        units = len(ch.encode("utf-16-le")) // 2
        keep = ch not in ("*", "`")
        if keep:
            out.append(ch)
            new_units += units
        for step in range(units):
            old_units += 1
            unit_map.append(new_units)
    shifted = []
    for ent in (entities or []):
        start = max(0, min(int(getattr(ent, "offset", 0)), old_units))
        end = max(start, min(start + int(getattr(ent, "length", 0)), old_units))
        new_start = unit_map[start]
        new_end = unit_map[end]
        if new_end <= new_start:
            continue
        kwargs = {"type": ent.type, "offset": new_start, "length": new_end - new_start}
        if getattr(ent, "custom_emoji_id", None):
            kwargs["custom_emoji_id"] = ent.custom_emoji_id
        shifted.append(types.MessageEntity(**kwargs))
    return "".join(out), shifted

def send_formatted_with_custom_emojis(chat_id, text, emoji_bindings=None, extra_entities=None, reply_markup=None, parse_mode=None, mono_key=None):
    clean_text, shifted_extra_entities = _clean_markup_and_shift_entities(text or "", extra_entities)
    all_bindings = list(emoji_bindings or []) if extra_entities else collect_all_feature_bindings(emoji_bindings)
    if not clean_text:
        return bot.send_message(chat_id, " ", reply_markup=reply_markup)

    rebuilt_entities = []
    seen_spans = set()
    max_units = len(clean_text.encode("utf-16-le")) // 2
    for ent in (shifted_extra_entities or []):
        etype = getattr(ent, "type", None)
        if etype in ("custom_emoji", "code", "bold", "blockquote", "expandable_blockquote"):
            span = (etype, ent.offset, ent.length)
            if span not in seen_spans and ent.offset + ent.length <= max_units:
                seen_spans.add(span)
                rebuilt_entities.append(ent)
    if all_bindings:
        for ent in _build_entities_from_bindings(clean_text, all_bindings):
            span = ("custom_emoji", ent.offset, ent.length)
            if span not in seen_spans:
                seen_spans.add(span)
                rebuilt_entities.append(ent)
    _append_mono_entity(clean_text, rebuilt_entities, mono_key)
    _apply_full_bold_entities(clean_text, rebuilt_entities)
    return bot.send_message(
        chat_id,
        clean_text,
        entities=rebuilt_entities,
        reply_markup=reply_markup,
    )

def send_photo_with_custom_emojis(chat_id, photo, caption="", emoji_bindings=None, extra_entities=None, reply_markup=None, mono_key=None):
    clean_caption, shifted_extra_entities = _clean_markup_and_shift_entities(caption or "", extra_entities)
    clean_caption = clean_caption[:1024]
    rebuilt_entities = []
    seen_spans = set()
    max_units = len(clean_caption.encode("utf-16-le")) // 2

    for ent in (shifted_extra_entities or []):
        etype = getattr(ent, "type", None)
        if etype in ("custom_emoji", "code", "bold", "blockquote", "expandable_blockquote"):
            span = (etype, ent.offset, ent.length)
            if span not in seen_spans and ent.offset + ent.length <= max_units:
                seen_spans.add(span)
                rebuilt_entities.append(ent)

    all_bindings = list(emoji_bindings or []) if extra_entities else collect_all_feature_bindings(emoji_bindings)
    if all_bindings and clean_caption:
        for ent in _build_entities_from_bindings(clean_caption, all_bindings):
            span = ("custom_emoji", ent.offset, ent.length)
            if span not in seen_spans:
                seen_spans.add(span)
                rebuilt_entities.append(ent)

    _append_mono_entity(clean_caption, rebuilt_entities, mono_key)
    _apply_full_bold_entities(clean_caption, rebuilt_entities)

    return bot.send_photo(
        chat_id=chat_id,
        photo=photo,
        caption=clean_caption,
        caption_entities=rebuilt_entities if rebuilt_entities else None,
        reply_markup=reply_markup,
    )

def replace_ui_message(chat_id, text, emoji_bindings=None, extra_entities=None, reply_markup=None, parse_mode=None, anchor_msg_id=None):
    return send_formatted_with_custom_emojis(
        chat_id,
        text,
        emoji_bindings=emoji_bindings,
        extra_entities=extra_entities,
        reply_markup=reply_markup,
        parse_mode=parse_mode,
    )

def replace_feature_ui_message(chat_id, feature_key, user_name=None, reply_markup=None):
    rendered, entities = _render_feature_raw(feature_key, user_name=user_name)
    return send_formatted_with_custom_emojis(
        chat_id,
        rendered,
        emoji_bindings=[],
        extra_entities=entities,
        reply_markup=reply_markup,
    )

# ============================================================
# CUSTOM QR TEXT + MULTIPLE PREMIUM EMOJIS CONFIG HELPERS
# ============================================================
def get_qr_config():
    cfg = {
        "text_template": DEFAULT_QR_TEXT_TEMPLATE,
        "token_map": [],
        "quote_spans": [],
    }
    try:
        doc = loaders_collection.find_one({"loader_key": "qr_custom_config"})
        if doc:
            if isinstance(doc.get("text_template"), str) and doc["text_template"].strip():
                cfg["text_template"] = doc["text_template"]
            if isinstance(doc.get("token_map"), list):
                cfg["token_map"] = doc["token_map"]
            if isinstance(doc.get("quote_spans"), list):
                cfg["quote_spans"] = doc["quote_spans"]
    except Exception:
        pass
    return cfg

def set_qr_text_and_emojis(template_str, token_map=None, quote_spans=None):
    loaders_collection.update_one(
        {"loader_key": "qr_custom_config"},
        {
            "$set": {
                "text_template": template_str,
                "token_map": token_map or [],
                "quote_spans": quote_spans or [],
            }
        },
        upsert=True,
    )

def reset_qr_customization():
    loaders_collection.delete_one({"loader_key": "qr_custom_config"})

def build_qr_caption(amount, platform, plan_display, order_ref="", upi_vpa=UPI_ID):
    qcfg = get_qr_config()
    amt_str = _format_inr_exact(amount)
    ctx = {
        "amount": amt_str,
        "platform": platform,
        "plan": plan_display,
        "upi_id": upi_vpa or UPI_ID,
        "upi_name": UPI_NAME,
        "owner": OWNER_USERNAME,
        "order_id": order_ref,
    }
    rendered, custom_ents = render_template_and_entities(
        qcfg["text_template"],
        token_map=qcfg.get("token_map") or [],
        context_vars=ctx,
        quote_spans=qcfg.get("quote_spans") or [],
    )
    if PAYMENT_SCREENSHOT_PROMPT.lower() not in rendered.lower():
        rendered = f"{rendered}\n\n{PAYMENT_SCREENSHOT_PROMPT}"
    bindings = []
    for item in (qcfg.get("token_map") or []):
        if isinstance(item, (list, tuple)) and len(item) >= 3:
            bindings.append((item[1], str(item[2])))
    return rendered, bindings, custom_ents

def _make_styled_btn(text, ceid=None, callback_data=None, url=None, copy_text=None):
    kwargs = {"text": text}
    if callback_data is not None:
        kwargs["callback_data"] = callback_data
    elif url is not None:
        kwargs["url"] = url
    elif copy_text is not None:
        try:
            kwargs["copy_text"] = types.CopyTextButton(text=copy_text)
        except Exception:
            kwargs["callback_data"] = f"copykey_{copy_text}"

    if ceid:
        try:
            kwargs["icon_custom_emoji_id"] = str(ceid)
            return types.InlineKeyboardButton(**kwargs)
        except TypeError:
            kwargs.pop("icon_custom_emoji_id", None)
            btn = types.InlineKeyboardButton(**kwargs)
            try:
                btn.icon_custom_emoji_id = str(ceid)
            except Exception:
                pass
            return btn
    return types.InlineKeyboardButton(**kwargs)

def resolve_buyer_receipt_target(platform_str="android"):
    return "buyer_ios" if "ios" in str(platform_str or "").lower() else "buyer"

def build_copy_key_button(license_key, platform_str="android"):
    target = resolve_buyer_receipt_target(platform_str)
    tpls = get_receipt_templates()
    cfg = tpls.get(target) or tpls["buyer"]
    return _make_styled_btn(
        text=cfg.get("btn_text") or "Copy Key",
        ceid=cfg.get("btn_custom_emoji_id"),
        copy_text=license_key,
    )

def build_upi_intent(amount, order_ref="", upi_id=UPI_ID, upi_name=UPI_NAME):
    amt = _format_inr_exact(amount)
    params = {
        "pa": upi_id or UPI_ID,
        "pn": upi_name or UPI_NAME,
        "am": amt,
        "cu": "INR",
        "tn": f"R2F-{order_ref}" if order_ref else STORE_TITLE,
    }
    return "upi://pay?" + urllib.parse.urlencode(params)

def get_qr_inline_keyboard(order_id, upi_intent=None, checkout_url=None):
    markup = types.InlineKeyboardMarkup(row_width=1)
    checkout_link = checkout_url or upi_intent
    if checkout_link and str(checkout_link).startswith(("https://", "http://")):
        checkout_label = feat_plain_button_text("checkout_qr_btn") or "Checkout QR"
        markup.add(build_inline_button(checkout_label, url=checkout_link, feat_key="checkout_qr_btn"))
    cancel_lbl = feat_plain_button_text("order_cancel") or "Cancel Order"
    markup.add(build_inline_button(cancel_lbl, callback_data=f"cancel_order_{order_id}", feat_key="order_cancel"))
    return markup
def get_admin_approval_button_config():
    cfg = dict(DEFAULT_ADMIN_APPROVAL_BUTTONS)
    try:
        doc = settings_collection.find_one({"_id": "admin_approval_buttons"}) or {}
        for key in ("approve", "reject"):
            if isinstance(doc.get(key), str) and doc[key].strip():
                cfg[key] = doc[key].strip()[:64]
    except Exception as exc:
        print(f"APPROVAL BUTTON CONFIG ERROR: {exc}")
    return cfg

def save_admin_approval_button_config(approve, reject):
    settings_collection.update_one(
        {"_id": "admin_approval_buttons"},
        {"$set": {"approve": str(approve or DEFAULT_ADMIN_APPROVAL_BUTTONS["approve"])[:64],
                  "reject": str(reject or DEFAULT_ADMIN_APPROVAL_BUTTONS["reject"])[:64]}},
        upsert=True,
    )

def get_generated_keys_template_config():
    cfg = {"template": DEFAULT_GENERATED_KEYS_TEMPLATE, "token_map": [], "quote_spans": []}
    try:
        doc = settings_collection.find_one({"_id": "generated_keys_template"}) or {}
        if isinstance(doc.get("template"), str) and doc["template"].strip():
            cfg["template"] = doc["template"]
        if isinstance(doc.get("token_map"), list):
            cfg["token_map"] = doc["token_map"]
        if isinstance(doc.get("quote_spans"), list):
            cfg["quote_spans"] = doc["quote_spans"]
    except Exception as exc:
        print(f"GENERATED KEY TEMPLATE CONFIG ERROR: {exc}")
    return cfg

def save_generated_keys_template(template, token_map=None, quote_spans=None):
    settings_collection.update_one(
        {"_id": "generated_keys_template"},
        {"$set": {"template": template, "token_map": token_map or [], "quote_spans": quote_spans or []}},
        upsert=True,
    )

def render_generated_keys_message(platform, plan, quantity, stock, keys):
    cfg = get_generated_keys_template_config()
    return render_template_and_entities(
        cfg["template"], token_map=cfg.get("token_map") or [],
        context_vars={"platform": str(platform).title(), "plan": str(plan),
                      "quantity": str(quantity), "stock": str(stock), "keys": str(keys)},
        quote_spans=cfg.get("quote_spans") or [],
    )

def get_admin_approval_keyboard(order_id, user_id):
    markup = types.InlineKeyboardMarkup(row_width=2)
    labels = get_admin_approval_button_config()
    markup.row(
        types.InlineKeyboardButton(labels["approve"], callback_data=f"pay_approve_{order_id}"),
        types.InlineKeyboardButton(labels["reject"], callback_data=f"pay_reject_{order_id}"),
    )
    u_doc = users_collection.find_one({"user_id": user_id}, {"username": 1}) or {}
    username = u_doc.get("username")
    dm_url = f"https://t.me/{str(username).lstrip('@')}" if username else f"tg://user?id={user_id}"
    try:
        markup.add(types.InlineKeyboardButton("Open Buyer DM", url=dm_url))
    except Exception:
        pass
    return markup

def get_buyer_proof_inline_keyboard(license_key, platform_str="android"):
    markup = types.InlineKeyboardMarkup(row_width=1)
    if license_key and license_key != "QUEUED (WAIT FOR STOCK)":
        markup.add(build_copy_key_button(license_key, platform_str=platform_str))
    return markup

def get_admin_proof_inline_keyboard(user_id, username=None):
    cfg = get_receipt_templates()["admin"]
    label = cfg.get("btn_text") or "Open Buyer DM"
    ceid = cfg.get("btn_custom_emoji_id")
    dm_url = f"https://t.me/{str(username).lstrip('@')}" if username else f"tg://user?id={user_id}"
    markup = types.InlineKeyboardMarkup(row_width=1)
    try:
        markup.add(_make_styled_btn(text=label, ceid=ceid, url=dm_url))
    except Exception:
        markup.add(_make_styled_btn(text=label, ceid=ceid, callback_data=f"noop_{user_id}"))
    return markup

def get_how_to_buy_text(user_id=None):
    lang = get_user_language(user_id) if user_id is not None else "en"
    if lang == "hi":
        return (
            "खरीदने का तरीका\n\n"
            "1. मुख्य मेन्यू में Purchase Key दबाएँ।\n"
            "2. Android या iOS प्लेटफॉर्म चुनें।\n"
            "3. उपलब्ध प्लान चुनें और दिखाई गई कीमत जाँचें।\n"
            "4. QR को PhonePe, Google Pay या किसी UPI ऐप से स्कैन करें।\n"
            "5. स्क्रीन पर दिखाई गई पूरी राशि का भुगतान करें।\n"
            "6. भुगतान की पुष्टि अपने आप होगी। पुष्टि होने के बाद लाइसेंस की इसी बॉट चैट में भेज दी जाएगी।\n\n"
            "अपडेट और घोषणाओं के लिए नीचे Official Channel बटन दबाएँ।"
        )
    return (
        "HOW TO BUY\n\n"
        "1. Tap Purchase Key in the main menu.\n"
        "2. Select your platform: Android or iOS.\n"
        "3. Choose an available plan and check the displayed price.\n"
        "4. Scan the QR using PhonePe, Google Pay, or another UPI app.\n"
        "5. Pay the exact amount shown on the screen.\n"
        "6. Payment is checked automatically. After confirmation, your license key is delivered in this bot chat.\n\n"
        "Tap Official Channel below for updates and announcements."
    )

def get_how_to_buy_keyboard(user_id=None):
    lang = get_user_language(user_id) if user_id else "en"
    markup = types.InlineKeyboardMarkup(row_width=1)
    channel_label = "आधिकारिक चैनल" if lang == "hi" else "Official Channel"
    markup.add(build_inline_button(channel_label, url=CHANNEL_LINK, feat_key="how_to_buy"))
    markup.add(build_inline_button(feat_plain_button_text("back") or ("वापस" if lang == "hi" else "Back"), callback_data="ui_back_home", feat_key="back"))
    return markup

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
# HELPER: FORMAT IDENTITY & CUSTOM RECEIPT CAPTIONS
# ============================================================
def format_buyer_display(name, username=None, user_id=None, hide_user=False):
    clean_name = (name or "User").strip()
    handle = f"@{str(username).lstrip('@')}" if username else "USER"
    if hide_user:
        m_name = mask_value_edges(clean_name)
        m_handle = f"@{mask_value_edges(str(username).lstrip('@'))}" if username else "••••"
        m_uid = mask_value_edges(str(user_id)) if user_id else "••••"
        return f"{m_name} ({m_handle} · {m_uid})"
    if user_id:
        return f"{clean_name} ({handle} · {user_id})"
    return f"{clean_name} ({handle})"

def format_ist_timestamp(ts=None):
    val = float(ts) if ts else time.time()
    return time.strftime("%d %b %Y, %I:%M %p IST", time.localtime(val + 19800))

def render_receipt_target_caption(
    target,
    order_id_str,
    amount,
    platform_str,
    plan_str,
    buyer_name,
    buyer_username,
    user_id,
    license_key,
    utr="",
    status_text="DELIVERED INSTANTLY ✅",
    ts=None,
    upi_id=UPI_ID,
):
    tpls = get_receipt_templates()
    t_cfg = tpls.get(target) or tpls.get("buyer") or DEFAULT_RECEIPT_TEMPLATES["buyer"]
    plat_upper = f"{str(platform_str or 'android').upper()} / INSTANT VAULT"
    amt_str = f"₹{_format_inr_exact(amount)}"

    ref_src = str(utr or order_id_str or "0000")
    ref_tail = ref_src[-4:]
    handle = f"@{str(buyer_username).lstrip('@')}" if buyer_username else "NO USERNAME"
    time_str = format_ist_timestamp(ts)

    ctx = {
        "order_id": str(order_id_str or ""),
        "amount": amt_str,
        "platform": plat_upper,
        "plan": plan_str,
        "upi_id": upi_id or UPI_ID,
        "utr": str(utr or "SS_APPROVED"),
        "ref_tail": ref_tail,
        "buyer_name": str(buyer_name or "User"),
        "buyer_handle": handle,
        "user_id": str(user_id or ""),
        "license_key": str(license_key or ""),
        "time": time_str,
        "status": status_text,
    }

    raw_template, legacy_tokens = _legacy_ce_tokens_from_text(t_cfg.get("template", ""))
    receipt_token_map = list(t_cfg.get("token_map") or [])
    known_receipt_tokens = {str(item[0]) for item in receipt_token_map if isinstance(item, (list, tuple)) and len(item) >= 3}
    receipt_token_map.extend(item for item in legacy_tokens if item[0] not in known_receipt_tokens)
    rendered, custom_ents = render_template_and_entities(
        raw_template,
        token_map=receipt_token_map,
        context_vars=ctx,
        quote_spans=t_cfg.get("quote_spans") or [],
    )
    bindings = [
        (item[1], str(item[2]))
        for item in receipt_token_map
        if isinstance(item, (list, tuple)) and len(item) >= 3
    ]
    return rendered, bindings, custom_ents

def collect_receipt_emoji_bindings(duration=""):
    bindings = []
    seen = set()
    for fk in ["receipt_card", "purchase", "android", "ios", "win_ios", "aurix_ios", DURATION_FEATURE_KEYS.get(duration, "")]:
        if not fk:
            continue
        cfg = feat_cfg(fk)
        emo = cfg.get("emoji")
        ceid = cfg.get("custom_emoji_id")
        if emo and ceid and (emo, str(ceid)) not in seen:
            seen.add((emo, str(ceid)))
            bindings.append((emo, str(ceid)))
        for tk in (cfg.get("token_map") or []):
            if isinstance(tk, (list, tuple)) and len(tk) >= 3 and tk[1] and tk[2]:
                pair = (tk[1], str(tk[2]))
                if pair not in seen:
                    seen.add(pair)
                    bindings.append(pair)
    return bindings

# ============================================================
# HELPER: BUILD R2F VERIFIED RECEIPT CARD
# ============================================================
def _load_font(size):
    if not HAS_PIL:
        return None
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/system/fonts/Roboto-Bold.ttf",
        "/system/fonts/Roboto-Regular.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()

def _fit_font_to_width(draw, text, start_size, min_size, max_width):
    if not HAS_PIL:
        return None
    for sz in range(start_size, min_size - 1, -2):
        font = _load_font(sz)
        bbox = draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return font
    return _load_font(min_size)

def build_verified_receipt_card(
    order_id_str,
    amount,
    platform_str,
    plan_str,
    buyer_name,
    buyer_username,
    license_key,
    utr="",
    user_id=None,
    queued_stock=False,
    hide_user=False,
    hide_key=False,
):
    if not HAS_PIL:
        return None

    w, h = 900, 1080
    bg = Image.new("RGBA", (w, h), (225, 236, 248, 255))
    draw = ImageDraw.Draw(bg)

    card_x0, card_y0, card_x1, card_y1 = 44, 34, w - 44, h - 34
    draw.rounded_rectangle([card_x0, card_y0, card_x1, card_y1], radius=28, fill=(252, 253, 255, 255), outline=(202, 216, 234, 255), width=2)

    accent_color = (245, 158, 11, 255) if queued_stock else (16, 185, 129, 255)
    draw.rounded_rectangle([card_x0 + 18, card_y0 + 10, card_x1 - 18, card_y0 + 22], radius=6, fill=accent_color)

    f_title = _load_font(38)
    f_sub = _load_font(19)
    f_badge = _load_font(20)
    f_label = _load_font(16)
    f_amt = _load_font(68)
    f_stamp = _load_font(26)
    f_foot = _load_font(18)

    title_txt = f"⚡ {STORE_TITLE}"
    bbox = draw.textbbox((0, 0), title_txt, font=f_title)
    draw.text(((w - (bbox[2] - bbox[0])) // 2, 74), title_txt, fill=(18, 34, 62, 255), font=f_title)

    sub_txt = "PAYMENT CONFIRMED • WAITING FOR STOCK" if queued_stock else "OFFICIAL SALES RECEIPT & DELIVERY PROOF"
    bbox = draw.textbbox((0, 0), sub_txt, font=f_sub)
    draw.text(((w - (bbox[2] - bbox[0])) // 2, 128), sub_txt, fill=(92, 108, 134, 255), font=f_sub)

    if queued_stock:
        badge_txt = "⏳ PAID — WAIT FOR STOCK"
        badge_bg = (254, 243, 199, 255)
        badge_outline = (245, 158, 11, 255)
        badge_fg = (146, 64, 14, 255)
    else:
        badge_txt = f"✓ {OWNER_USERNAME} VERIFIED"
        badge_bg = (224, 247, 236, 255)
        badge_outline = (145, 218, 184, 255)
        badge_fg = (15, 138, 92, 255)

    bbox = draw.textbbox((0, 0), badge_txt, font=f_badge)
    bw = (bbox[2] - bbox[0]) + 46
    bh = 44
    bx0 = (w - bw) // 2
    by0 = 168
    draw.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=22, fill=badge_bg, outline=badge_outline, width=2)
    draw.text((bx0 + 23, by0 + 10), badge_txt, fill=badge_fg, font=f_badge)

    lbl_amt = "TOTAL AMOUNT PAID"
    bbox = draw.textbbox((0, 0), lbl_amt, font=f_label)
    draw.text(((w - (bbox[2] - bbox[0])) // 2, 252), lbl_amt, fill=(108, 124, 150, 255), font=f_label)

    amt_disp = f"₹{_format_inr_exact(amount)}"
    bbox = draw.textbbox((0, 0), amt_disp, font=f_amt)
    draw.text(((w - (bbox[2] - bbox[0])) // 2, 284), amt_disp, fill=(15, 102, 214, 255), font=f_amt)

    ref_src = str(utr or order_id_str or "0000")
    ref_disp = mask_value_edges(ref_src) if hide_user else f"••••{ref_src[-4:]}"
    upi_disp = mask_value_edges(UPI_ID) if hide_user else UPI_ID
    meta_txt = f"UPI: {upi_disp}  •  Ref: {ref_disp}"
    bbox = draw.textbbox((0, 0), meta_txt, font=f_sub)
    draw.text(((w - (bbox[2] - bbox[0])) // 2, 376), meta_txt, fill=(92, 108, 134, 255), font=f_sub)

    dash_y = 432
    for x in range(card_x0 + 36, card_x1 - 36, 22):
        draw.line([(x, dash_y), (x + 12, dash_y)], fill=(195, 208, 226, 255), width=2)

    now_ist = format_ist_timestamp()
    buyer_full = format_buyer_display(buyer_name, buyer_username, user_id, hide_user=hide_user)
    plat_upper = f"{str(platform_str or 'android').upper()} / INSTANT VAULT"
    order_disp = f"#{mask_value_edges(order_id_str)}" if hide_user else f"#{order_id_str}"

    rows = [
        (("ORDER ID", order_disp), ("PURCHASE DATE", now_ist)),
        (("PRODUCT & PLAN", f"{plan_str} (x1)"), ("CATEGORY", plat_upper)),
        (("BUYER DETAILS", buyer_full), ("VERIFIED BY", f"@{OWNER_USERNAME}")),
    ]
    y_cursor = 468
    left_x = card_x0 + 48
    right_x = w // 2 + 12
    col_max_w = (card_x1 - card_x0) // 2 - 64

    for (k1, v1), (k2, v2) in rows:
        draw.text((left_x, y_cursor), k1, fill=(116, 132, 158, 255), font=f_label)
        font_v1 = _fit_font_to_width(draw, str(v1), 22, 15, col_max_w)
        draw.text((left_x, y_cursor + 26), str(v1), fill=(20, 34, 58, 255), font=font_v1)

        draw.text((right_x, y_cursor), k2, fill=(116, 132, 158, 255), font=f_label)
        font_v2 = _fit_font_to_width(draw, str(v2), 22, 15, col_max_w)
        draw.text((right_x, y_cursor + 26), str(v2), fill=(20, 34, 58, 255), font=font_v2)
        y_cursor += 102

    if queued_stock:
        key_lbl = "STOCK STATUS"
        key_disp = "WAIT FOR STOCK (NO REFUND)"
        box_fill = (255, 251, 235, 255)
        box_outline = (245, 158, 11, 255)
        stamp_txt = "STOCK QUEUED"
        stamp_sub = "AUTO-DELIVERY ON REFILL"
        stamp_color = (180, 83, 9, 225)
    else:
        key_lbl = "DIGITAL LICENSE KEY (MASKED)" if hide_key else "DIGITAL LICENSE KEY (FULL)"
        key_disp = mask_value_edges(license_key) if hide_key else str(license_key)
        box_fill = (242, 247, 255, 255)
        box_outline = (92, 158, 242, 255)
        stamp_txt = "OFFICIAL VERIFIED"
        stamp_sub = f"{STORE_TITLE} • 100% GENUINE"
        stamp_color = (28, 150, 96, 225)

    draw.text((left_x, y_cursor + 6), key_lbl, fill=(15, 102, 214, 255), font=f_label)
    box_y0 = y_cursor + 38
    box_y1 = box_y0 + 128
    draw.rounded_rectangle([left_x, box_y0, card_x1 - 48, box_y1], radius=16, fill=box_fill, outline=box_outline, width=2)

    key_max_w = (card_x1 - 48) - (left_x + 26) - 26
    font_key = _fit_font_to_width(draw, key_disp, 30, 17, key_max_w)
    draw.text((left_x + 26, box_y0 + 46), key_disp, fill=(18, 34, 62, 255), font=font_key)

    stamp_layer = Image.new("RGBA", (360, 124), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(stamp_layer)
    sdraw.rounded_rectangle([6, 6, 352, 116], radius=12, outline=stamp_color, width=5)
    sdraw.text((28, 22), stamp_txt, fill=stamp_color, font=f_stamp)
    sdraw.text((28, 68), stamp_sub, fill=stamp_color, font=f_label)
    rotated = stamp_layer.rotate(8, expand=True)
    bg.alpha_composite(rotated, (w - 420, box_y1 + 14))

    foot_txt = f"100% Genuine Digital Delivery  •  @{OWNER_USERNAME}"
    bbox = draw.textbbox((0, 0), foot_txt, font=f_foot)
    draw.text(((w - (bbox[2] - bbox[0])) // 2, card_y1 - 58), foot_txt, fill=(104, 120, 146, 255), font=f_foot)

    out_rgb = bg.convert("RGB")
    bio = io.BytesIO()
    out_rgb.save(bio, format="PNG")
    bio.seek(0)
    bio.name = "r2f_verified_receipt.png"
    return bio

def _publish_proof_to_channel(
    gateway_order_id,
    amount,
    platform_str,
    plan_str,
    duration_str,
    utr="",
    queued_stock=False,
    buyer_name="",
    buyer_username="",
    user_id=None,
    license_key="",
    upi_id=UPI_ID,
):
    return

# ============================================================
# HELPER: LOCAL UPI QR CARD IMAGE (NO API)
# ============================================================
def _build_local_upi_qr_pil(upi_intent, size=420):
    if not HAS_PIL:
        return None
    if HAS_QRCODE:
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=2,
        )
        qr.add_data(upi_intent)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
        return img.resize((size, size))

    img = Image.new("RGB", (size, size), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([16, 16, size - 16, size - 16], outline=(0, 0, 0), width=6)
    draw.text((48, size // 2 - 12), f"UPI: {UPI_ID}", fill=(0, 0, 0))
    return img

def build_styled_qr_card(platform_title, plan_title, amount, order_ref="", qr_url=None):
    if not qr_url:
        raise RuntimeError("FamGateway API QR URL is missing")
    if not HAS_PIL:
        return qr_url
    qr_pil = _fetch_qr_pil_image(qr_url=qr_url)

    card_w, card_h = 640, 820
    card = Image.new("RGB", (card_w, card_h), (15, 18, 28))
    draw = ImageDraw.Draw(card)

    draw.rectangle([0, 0, card_w, 12], fill=(0, 200, 150))
    draw.rounded_rectangle([24, 24, card_w - 24, card_h - 24], radius=24, outline=(45, 55, 78), width=2)

    font_lg = ImageFont.load_default()
    font_md = ImageFont.load_default()

    amt_str = f"₹{_format_inr_exact(amount)}"
    plat_lbl = str(platform_title).upper()
    plan_lbl = f"{plan_title}  •  {amt_str}"

    draw.text((48, 52), OWNER_USERNAME, fill=(0, 220, 165), font=font_lg)
    draw.text((48, 86), f"PLATFORM: {plat_lbl}", fill=(240, 244, 255), font=font_lg)
    draw.text((48, 122), f"PLAN & PRICE: {plan_lbl}", fill=(255, 212, 85), font=font_lg)

    qr_box_size = 420
    qr_resized = qr_pil.resize((qr_box_size, qr_box_size))
    qr_x = (card_w - qr_box_size) // 2
    qr_y = 180
    draw.rounded_rectangle([qr_x - 18, qr_y - 18, qr_x + qr_box_size + 18, qr_y + qr_box_size + 18], radius=20, fill=(255, 255, 255))
    card.paste(qr_resized, (qr_x, qr_y))

    if order_ref:
        draw.text((48, 650), f"ORDER: {order_ref}", fill=(175, 188, 215), font=font_md)
    draw.text((48, 686), "UPI INSTANT PAY  •  AUTO VERIFY", fill=(120, 235, 190), font=font_md)
    draw.text((48, 722), "VALID FOR 10 MINUTES", fill=(255, 130, 130), font=font_md)

    bio = io.BytesIO()
    card.save(bio, format="PNG")
    bio.seek(0)
    bio.name = "qr_card.png"
    return bio

def _fetch_qr_pil_image(qr_url=None):
    if not qr_url:
        raise RuntimeError("FamGateway API did not return qr_url")
    if not HAS_PIL:
        return None
    try:
        r = http_session.get(qr_url, timeout=15)
        r.raise_for_status()
        if not r.content:
            raise RuntimeError("Empty QR image from FamGateway")
        return Image.open(io.BytesIO(r.content)).convert("RGB")
    except Exception as exc:
        raise RuntimeError(f"Could not load API QR image: {exc}") from exc

# ============================================================
# FAMGATEWAY API CLIENT
# ============================================================
def _fam_headers():
    return {
        "Content-Type": "application/json",
        "X-Api-Key": FAM_API_KEY,
        "Authorization": f"Bearer {FAM_API_KEY}",
    }

def famgateway_create_order(amount, customer_name="User"):
    if not FAM_API_KEY or FAM_API_KEY == "FAMPE API KEY":
        raise RuntimeError("FAM_API_KEY missing")

    url = f"{FAMGATEWAY_BASE_URL}/api/create-order.php"
    payload = {
        "amount": float(amount),
        "customer_name": str(customer_name or "User"),
    }
    resp = http_session.post(url, headers=_fam_headers(), json=payload, timeout=15)
    resp.raise_for_status()

    body = resp.json()
    d = body.get("data") if isinstance(body.get("data"), dict) else {}
    if body.get("status") != "success" or not d.get("order_id"):
        raise RuntimeError(f"Invalid response: {body}")

    return {
        "gateway_order_id": str(d["order_id"]),
        "qr_url": d.get("qr_url"),
        "checkout_url": d.get("checkout_url"),
        "upi_intent": d.get("upi_intent"),
        "payable_amount": d.get("payable_amount", amount),
        "upi_id": d.get("upi_id"),
        "expires_at_ist": d.get("expires_at_ist"),
    }

def famgateway_verify_order(gateway_order_id):
    if not gateway_order_id or not FAM_API_KEY or FAM_API_KEY == "FAMPE API KEY":
        return None

    url = f"{FAMGATEWAY_BASE_URL}/api/verify-order.php"
    try:
        resp = http_session.get(
            url,
            headers={"X-Api-Key": FAM_API_KEY, "Authorization": f"Bearer {FAM_API_KEY}"},
            params={"order_id": str(gateway_order_id)},
            timeout=5,
        )
        if resp.status_code != 200:
            return None

        body = resp.json()
        d = body.get("data") if isinstance(body.get("data"), dict) else body
        status_val = str(body.get("status") or d.get("status") or "").strip().lower()
        if status_val == "success":
            ss_url = (
                d.get("screenshot_url")
                or d.get("payment_screenshot")
                or d.get("screenshot")
                or d.get("proof_url")
                or d.get("image_url")
                or body.get("screenshot_url")
                or body.get("screenshot")
                or ""
            )
            return {
                "utr": d.get("utr") or body.get("utr") or "",
                "sender_name": d.get("sender_name") or body.get("sender_name") or "",
                "amount": d.get("amount") or body.get("amount") or "",
                "screenshot_url": str(ss_url).strip(),
            }
        return None
    except Exception:
        return None

# ============================================================
# HELPER: SETUP LINKS
# ============================================================
def get_setup_link(platform):
    plat_key = f"setup_link_{(platform or 'android').strip().lower()}"
    doc = loaders_collection.find_one({"loader_key": plat_key}, {"setup_link": 1})
    if doc and doc.get("setup_link"):
        link_val = str(doc["setup_link"]).strip()
        if link_val:
            return link_val
    return ""

def normalize_url(url_str):
    cleaned = (url_str or "").strip()
    if not cleaned:
        return ""
    if cleaned.startswith("http://") or cleaned.startswith("https://"):
        return cleaned
    if "." in cleaned and " " not in cleaned:
        return f"https://{cleaned}"
    return cleaned

# ============================================================
# USER STATE & TRACKING
# ============================================================
user_states = {}
admin_reply_map = {}
user_last_notif = {}

def is_blocked(user_id):
    if user_id == ADMIN_ID:
        return False
    return blocked_collection.find_one({"user_id": user_id}, {"_id": 1}) is not None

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
            first_name = get_raw_user_name(user)
            info_text = (
                f"{feat_text('support')}\n"
                f"├ Name: {first_name}\n"
                f"├ Id: `{user_id}`\n"
                f"└ Handle: {username}"
            )
            sent_info = send_formatted_with_custom_emojis(ADMIN_ID, info_text, parse_mode="Markdown")
            admin_reply_map[sent_info.message_id] = user_id

        sent_forward = bot.forward_message(ADMIN_ID, message.chat.id, message.id)
        admin_reply_map[sent_forward.message_id] = user_id
    except Exception as e:
        print(f"ERROR FORWARDING MESSAGE TO ADMIN: {e}")

# ============================================================
# QUEUE DELIVERY & AUTO-FLUSH HELPERS
# ============================================================
def deliver_key_to_order(order_doc, license_key, admin_chat_id=None):
    order_id = order_doc["id"]
    user_id = order_doc["user_id"]
    platform = order_doc.get("platform", "android")
    duration = order_doc.get("duration", "1 Day")
    plan_display = order_doc.get("plan_display", duration)
    gw_order_id = order_doc.get("gateway_order_id") or str(order_id)
    amount_val = order_doc.get("paid_amount") or order_doc.get("payable_amount") or order_doc.get("amount") or ""
    utr_val = order_doc.get("utr") or "SS_APPROVED"

    orders_collection.update_one(
        {"id": order_id},
        {"$set": {"status": "approved", "delivered_key": license_key, "delivered_at": time.time()}},
    )

    u_doc = users_collection.find_one({"user_id": user_id}, {"username": 1, "first_name": 1}) or {}
    buyer_name = u_doc.get("first_name") or "User"
    buyer_username = u_doc.get("username") or ""
    buyer_target = resolve_buyer_receipt_target(platform)

    user_caption, b_bind, b_ents = render_receipt_target_caption(
        target=buyer_target,
        order_id_str=gw_order_id,
        amount=amount_val,
        platform_str=platform,
        plan_str=plan_display,
        buyer_name=buyer_name,
        buyer_username=buyer_username,
        user_id=user_id,
        license_key=license_key,
        utr=utr_val,
        status_text="DELIVERED INSTANTLY ✅",
    )

    receipt_bindings = collect_receipt_emoji_bindings(duration) + b_bind
    receipt_user = build_verified_receipt_card(
        order_id_str=gw_order_id,
        amount=amount_val,
        platform_str=platform,
        plan_str=plan_display,
        buyer_name=buyer_name,
        buyer_username=buyer_username,
        license_key=license_key,
        utr=utr_val,
        user_id=user_id,
        queued_stock=False,
        hide_user=False,
        hide_key=False,
    )

    user_markup = get_buyer_proof_inline_keyboard(license_key, platform_str=platform)
    if receipt_user:
        send_photo_with_custom_emojis(
            user_id,
            photo=receipt_user,
            caption=user_caption,
            emoji_bindings=receipt_bindings,
            extra_entities=b_ents,
            reply_markup=user_markup,
            mono_key=license_key,
        )
    else:
        send_formatted_with_custom_emojis(
            user_id,
            user_caption,
            emoji_bindings=receipt_bindings,
            extra_entities=b_ents,
            reply_markup=user_markup,
            mono_key=license_key,
        )

    _notify_admin_payment_success(order_doc, license_key, gw_order_id, {"utr": utr_val, "amount": amount_val})
    if admin_chat_id:
        replace_ui_message(admin_chat_id, f"Auto-Sent Order `#{order_id}` → `{user_id}`", parse_mode="Markdown")

def flush_queued_orders_for_stock(platform, duration, admin_chat_id=None):
    queued_orders = list(
        orders_collection.find(
            {"platform": platform, "duration": duration, "status": "paid_no_stock"}
        ).sort("id", ASCENDING)
    )
    for order_doc in queued_orders:
        claimed = keys_collection.find_one_and_update(
            {"platform": platform, "duration": duration, "status": "unused"},
            {
                "$set": {
                    "status": "used",
                    "assigned_to": order_doc["user_id"],
                    "assigned_at": time.time(),
                }
            },
            return_document=True,
        )
        if not claimed:
            break
        locked = orders_collection.find_one_and_update(
            {"id": order_doc["id"], "status": "paid_no_stock"},
            {"$set": {"status": "processing"}},
            return_document=True,
        )
        if not locked:
            keys_collection.update_one(
                {"id": claimed["id"]},
                {"$set": {"status": "unused", "assigned_to": None, "assigned_at": None}},
            )
            continue
        deliver_key_to_order(locked, claimed["license_key"], admin_chat_id=admin_chat_id)

# ============================================================
# ADMIN SCREENSHOT APPROVAL & REJECTION FLOW
# ============================================================
def _is_payment_screenshot_message(message):
    if message.content_type == "photo":
        return True
    if message.content_type == "document" and message.document:
        mime = (message.document.mime_type or "").lower()
        return mime.startswith("image/")
    return False

def get_admin_ss_caption_config():
    cfg = {"template": DEFAULT_ADMIN_SS_CAPTION_TEMPLATE, "token_map": [], "quote_spans": []}
    try:
        doc = settings_collection.find_one({"_id": "admin_ss_caption_template"}) or {}
        if isinstance(doc.get("template"), str) and doc["template"].strip():
            cfg["template"] = doc["template"]
        if isinstance(doc.get("token_map"), list):
            cfg["token_map"] = doc["token_map"]
        if isinstance(doc.get("quote_spans"), list):
            cfg["quote_spans"] = doc["quote_spans"]
    except Exception as exc:
        print(f"ADMIN SS CAPTION CONFIG ERROR: {exc}")
    return cfg

def save_admin_ss_caption_template(template, token_map=None, quote_spans=None):
    settings_collection.update_one(
        {"_id": "admin_ss_caption_template"},
        {"$set": {"template": template, "token_map": token_map or [], "quote_spans": quote_spans or []}},
        upsert=True,
    )

def render_admin_ss_caption(message, order_doc):
    user = message.from_user
    u_name = get_raw_user_name(user)
    handle = f"@{user.username}" if user.username else "No username"
    cfg = get_admin_ss_caption_config()
    context = {
        "gateway_order_id": str(order_doc.get("gateway_order_id") or order_doc.get("id") or ""),
        "order_id": str(order_doc.get("id") or ""),
        "buyer_name": str(u_name or "User"),
        "buyer_handle": handle,
        "user_id": str(user.id),
        "platform": str(order_doc.get("platform") or "Android").upper(),
        "plan": str(order_doc.get("plan_display") or order_doc.get("duration") or ""),
        "amount": _format_inr_exact(order_doc.get("payable_amount") or order_doc.get("amount") or ""),
        "upi_id": UPI_ID,
        "time": format_ist_timestamp(),
    }
    return render_template_and_entities(
        cfg["template"], token_map=cfg.get("token_map") or [],
        context_vars=context, quote_spans=cfg.get("quote_spans") or [],
    )

def _send_screenshot_to_admin_for_approval(message, order_doc):
    user = message.from_user
    user_id = user.id
    order_id = order_doc["id"]
    gw_order_id = order_doc.get("gateway_order_id") or str(order_id)
    amount_val = order_doc.get("payable_amount") or order_doc.get("amount") or ""
    plan_display = order_doc.get("plan_display") or order_doc.get("duration") or ""
    platform_str = order_doc.get("platform") or "android"
    buyer_name = get_raw_user_name(user)
    buyer_handle = f"@{user.username}" if user.username else "NO USERNAME"

    # Only the first screenshot for an order gets the payment-approval card.
    # The atomic condition prevents duplicate approval cards from concurrent updates.
    claimed = orders_collection.update_one(
        {
            "id": order_id,
            "user_id": user_id,
            "status": "pending",
            "first_ss_submitted": {"$ne": True},
        },
        {
            "$set": {
                "status": "awaiting_approval",
                "first_ss_submitted": True,
                "ss_submitted_at": time.time(),
                "ss_chat_id": message.chat.id,
                "ss_message_id": message.message_id,
            }
        },
    )
    if claimed.modified_count != 1:
        return False

    full_caption, caption_ents = render_admin_ss_caption(message, order_doc)
    full_caption = full_caption[:1024]
    max_units = len(full_caption.encode("utf-16-le")) // 2
    caption_ents = [e for e in caption_ents if getattr(e, "offset", 0) + getattr(e, "length", 0) <= max_units]
    markup = get_admin_approval_keyboard(order_id, user_id)

    try:
        if message.content_type == "photo" and message.photo:
            file_id = message.photo[-1].file_id
            sent = bot.send_photo(
                ADMIN_ID,
                photo=file_id,
                caption=full_caption,
                caption_entities=caption_ents if caption_ents else None,
                reply_markup=markup,
            )
        else:
            file_id = message.document.file_id
            sent = bot.send_document(
                ADMIN_ID,
                document=file_id,
                caption=full_caption,
                caption_entities=caption_ents if caption_ents else None,
                reply_markup=markup,
            )
        orders_collection.update_one(
            {"id": order_id},
            {"$set": {"admin_ss_msg_id": sent.message_id}},
        )
    except Exception as exc:
        print(f"ADMIN SS FORWARD ERROR: {exc}")
        replace_ui_message(ADMIN_ID, full_caption, extra_entities=caption_ents, reply_markup=markup)

    buyer_after_txt, buyer_after_ents = _render_feature_raw("buyer_after_ss_msg", user_name=buyer_name)
    send_formatted_with_custom_emojis(
        user_id,
        buyer_after_txt,
        emoji_bindings=[],
        extra_entities=buyer_after_ents,
        reply_markup=get_main_menu_keyboard(user_id),
    )
    return True

def approve_order_by_admin(order_id, admin_chat_id=None, admin_msg_id=None):
    order_doc = orders_collection.find_one_and_update(
        {"id": order_id, "status": {"$in": ["pending", "awaiting_approval", "paid_no_stock"]}},
        {"$set": {"status": "processing", "approved_at": time.time()}},
        return_document=True,
    )
    if not order_doc:
        return False, "Order already handled or not found."

    user_id = order_doc["user_id"]
    platform = order_doc.get("platform", "android")
    duration = order_doc.get("duration", "1 Day")
    plan_display = order_doc.get("plan_display", duration)
    gw_order_id = order_doc.get("gateway_order_id") or str(order_id)
    amount_val = order_doc.get("payable_amount") or order_doc.get("amount") or ""

    assigned_key = keys_collection.find_one_and_update(
        {"platform": platform, "duration": duration, "status": "unused"},
        {"$set": {"status": "used", "assigned_to": user_id, "assigned_at": time.time()}},
        return_document=True,
    )

    st = user_states.get(user_id)
    if st and st.get("order_id") == order_id:
        user_states.pop(user_id, None)
    for mid in [order_doc.get("qr_msg_id"), order_doc.get("text_msg_id")]:
        if mid:
            try:
                bot.delete_message(user_id, mid)
            except Exception:
                pass

    u_doc = users_collection.find_one({"user_id": user_id}, {"username": 1, "first_name": 1}) or {}
    buyer_name = u_doc.get("first_name") or "User"
    buyer_username = u_doc.get("username") or ""
    buyer_target = resolve_buyer_receipt_target(platform)

    if not assigned_key:
        orders_collection.update_one(
            {"id": order_id},
            {"$set": {"status": "paid_no_stock", "paid_at": time.time(), "paid_amount": amount_val}},
        )
        user_msg, b_bind, b_ents = render_receipt_target_caption(
            target=buyer_target,
            order_id_str=gw_order_id,
            amount=amount_val,
            platform_str=platform,
            plan_str=plan_display,
            buyer_name=buyer_name,
            buyer_username=buyer_username,
            user_id=user_id,
            license_key="QUEUED (WAIT FOR STOCK)",
            utr="SS_APPROVED",
            status_text="APPROVED — WAIT FOR STOCK ⏳",
        )
        receipt_bindings = collect_receipt_emoji_bindings(duration) + b_bind
        receipt_user = build_verified_receipt_card(
            order_id_str=gw_order_id,
            amount=amount_val,
            platform_str=platform,
            plan_str=plan_display,
            buyer_name=buyer_name,
            buyer_username=buyer_username,
            license_key="QUEUED",
            utr="SS_APPROVED",
            user_id=user_id,
            queued_stock=True,
        )
        if receipt_user:
            send_photo_with_custom_emojis(user_id, photo=receipt_user, caption=user_msg, emoji_bindings=receipt_bindings, extra_entities=b_ents)
        else:
            send_formatted_with_custom_emojis(user_id, user_msg, emoji_bindings=receipt_bindings, extra_entities=b_ents)

        if admin_chat_id and admin_msg_id:
            try:
                bot.edit_message_caption(
                    chat_id=admin_chat_id,
                    message_id=admin_msg_id,
                    caption=f"✅ APPROVED (QUEUED FOR STOCK) — Order #{order_id} → User {user_id}",
                )
            except Exception:
                pass
        return True, "Approved & queued (no stock)."

    license_key = assigned_key["license_key"]
    orders_collection.update_one(
        {"id": order_id},
        {"$set": {"status": "approved", "utr": "SS_APPROVED", "paid_amount": amount_val, "delivered_key": license_key}},
    )

    user_caption, b_bind, b_ents = render_receipt_target_caption(
        target=buyer_target,
        order_id_str=gw_order_id,
        amount=amount_val,
        platform_str=platform,
        plan_str=plan_display,
        buyer_name=buyer_name,
        buyer_username=buyer_username,
        user_id=user_id,
        license_key=license_key,
        utr="SS_APPROVED",
        status_text="DELIVERED INSTANTLY ✅",
    )
    receipt_bindings = collect_receipt_emoji_bindings(duration) + b_bind
    receipt_user = build_verified_receipt_card(
        order_id_str=gw_order_id,
        amount=amount_val,
        platform_str=platform,
        plan_str=plan_display,
        buyer_name=buyer_name,
        buyer_username=buyer_username,
        license_key=license_key,
        utr="SS_APPROVED",
        user_id=user_id,
        queued_stock=False,
    )
    user_markup = get_buyer_proof_inline_keyboard(license_key, platform_str=platform)
    if receipt_user:
        send_photo_with_custom_emojis(
            user_id,
            photo=receipt_user,
            caption=user_caption,
            emoji_bindings=receipt_bindings,
            extra_entities=b_ents,
            reply_markup=user_markup,
            mono_key=license_key,
        )
    else:
        send_formatted_with_custom_emojis(
            user_id,
            user_caption,
            emoji_bindings=receipt_bindings,
            extra_entities=b_ents,
            reply_markup=user_markup,
            mono_key=license_key,
        )

    _notify_admin_payment_success(order_doc, license_key, gw_order_id, {"utr": "SS_APPROVED", "amount": amount_val})

    if admin_chat_id and admin_msg_id:
        try:
            bot.edit_message_caption(
                chat_id=admin_chat_id,
                message_id=admin_msg_id,
                caption=f"✅ APPROVED — Order #{order_id} | Key: {license_key}",
            )
        except Exception:
            pass
    return True, f"Key delivered: {license_key}"

def reject_order_by_admin(order_id, admin_chat_id=None, admin_msg_id=None):
    order_doc = orders_collection.find_one({"id": order_id})
    if not order_doc:
        return False, "Order not found."
    if order_doc.get("status") == "approved":
        return False, "Order already approved."

    user_id = order_doc["user_id"]
    gw_order_id = order_doc.get("gateway_order_id") or str(order_id)
    amount_val = order_doc.get("payable_amount") or order_doc.get("amount") or ""

    orders_collection.update_one(
        {"id": order_id},
        {"$set": {"status": "pending", "rejected_at": time.time()}},
    )

    reject_msg = (
        f"❌ Payment Screenshot Rejected\n\n"
        f"🧾 Order ID: {gw_order_id}\n"
        f"💵 Amount: ₹{_format_inr_exact(amount_val)}\n"
        f"💳 UPI: {UPI_ID}\n\n"
        f"Kripya sahi payment karein aur valid/clear payment screenshot dobara bhejein."
    )
    send_formatted_with_custom_emojis(user_id, reject_msg)

    if admin_chat_id and admin_msg_id:
        try:
            bot.edit_message_caption(
                chat_id=admin_chat_id,
                message_id=admin_msg_id,
                caption=f"❌ REJECTED — Order #{order_id} → User {user_id} ko dobara pay/SS ka message bhej diya gaya.",
            )
        except Exception:
            pass
    return True, "Rejected & notified user."

@bot.callback_query_handler(func=lambda call: call.data.startswith("pay_approve_"))
def handle_admin_approve_callback(call):
    if call.from_user.id != ADMIN_ID:
        toast_ok(call, "toast_admin_only")
        return
    raw_id = call.data.replace("pay_approve_", "", 1)
    if not raw_id.isdigit():
        return
    ok, msg = approve_order_by_admin(
        int(raw_id),
        admin_chat_id=call.message.chat.id if call.message else None,
        admin_msg_id=call.message.message_id if call.message else None,
    )
    try:
        bot.answer_callback_query(call.id, text=two_word_toast(msg), show_alert=not ok)
    except Exception:
        pass

@bot.callback_query_handler(func=lambda call: call.data.startswith("pay_reject_"))
def handle_admin_reject_callback(call):
    if call.from_user.id != ADMIN_ID:
        toast_ok(call, "toast_admin_only")
        return
    raw_id = call.data.replace("pay_reject_", "", 1)
    if not raw_id.isdigit():
        return
    ok, msg = reject_order_by_admin(
        int(raw_id),
        admin_chat_id=call.message.chat.id if call.message else None,
        admin_msg_id=call.message.message_id if call.message else None,
    )
    try:
        bot.answer_callback_query(call.id, text=two_word_toast(msg), show_alert=not ok)
    except Exception:
        pass

def _notify_admin_payment_success(order_doc, license_key, gateway_order_id, payment_info):
    user_id = order_doc.get("user_id")
    u_doc = users_collection.find_one({"user_id": user_id}, {"username": 1, "first_name": 1}) or {}
    buyer_username = u_doc.get("username") or ""
    first_name = u_doc.get("first_name") or "User"
    amount = (payment_info or {}).get("amount") or order_doc.get("payable_amount") or order_doc.get("amount") or ""
    utr = (payment_info or {}).get("utr") or "SS_APPROVED"
    plan_str = order_doc.get("plan_display", order_doc.get("duration", ""))
    platform_str = order_doc.get("platform", "android")
    duration_str = order_doc.get("duration", "")

    admin_caption, a_bind, a_ents = render_receipt_target_caption(
        target="admin",
        order_id_str=gateway_order_id,
        amount=amount,
        platform_str=platform_str,
        plan_str=plan_str,
        buyer_name=first_name,
        buyer_username=buyer_username,
        user_id=user_id,
        license_key=license_key,
        utr=utr,
        status_text="DELIVERED INSTANTLY ✅",
    )
    receipt_bindings = collect_receipt_emoji_bindings(duration_str) + a_bind
    admin_markup = get_admin_proof_inline_keyboard(user_id, buyer_username)

    receipt_admin = build_verified_receipt_card(
        order_id_str=gateway_order_id,
        amount=amount,
        platform_str=platform_str,
        plan_str=plan_str,
        buyer_name=first_name,
        buyer_username=buyer_username,
        license_key=license_key,
        utr=utr,
        user_id=user_id,
        queued_stock=False,
    )
    if receipt_admin:
        try:
            send_photo_with_custom_emojis(
                ADMIN_ID,
                photo=receipt_admin,
                caption=admin_caption,
                emoji_bindings=receipt_bindings,
                extra_entities=a_ents,
                reply_markup=admin_markup,
                mono_key=license_key,
            )
            return
        except Exception:
            pass
    send_formatted_with_custom_emojis(ADMIN_ID, admin_caption, emoji_bindings=receipt_bindings, extra_entities=a_ents, reply_markup=admin_markup, mono_key=license_key)

def auto_fulfill_order(order_id, chat_id=None, qr_msg_id=None, text_msg_id=None, payment_info=None):
    locked_order = orders_collection.find_one_and_update(
        {"id": order_id, "status": "pending"},
        {"$set": {"status": "processing"}},
        return_document=True,
    )
    if not locked_order:
        return False, "already_handled", None

    user_id = locked_order["user_id"]
    qr_msg_id = qr_msg_id or locked_order.get("qr_msg_id")
    text_msg_id = text_msg_id or locked_order.get("text_msg_id")
    chat_id = chat_id or locked_order.get("chat_id") or user_id
    platform = locked_order.get("platform", "android")
    duration = locked_order["duration"]
    plan_display = locked_order.get("plan_display", duration)
    gw_order_id = locked_order.get("gateway_order_id") or str(order_id)
    utr_val = (payment_info or {}).get("utr") or ""
    amount_val = (payment_info or {}).get("amount") or locked_order.get("payable_amount") or locked_order.get("amount") or ""

    assigned_key = keys_collection.find_one_and_update(
        {"platform": platform, "duration": duration, "status": "unused"},
        {"$set": {"status": "used", "assigned_to": user_id, "assigned_at": time.time()}},
        return_document=True,
    )
    if not assigned_key:
        orders_collection.update_one(
            {"id": order_id, "status": {"$nin": ["paid_no_stock", "approved"]}},
            {
                "$set": {
                    "status": "paid_no_stock",
                    "paid_at": time.time(),
                    "utr": utr_val,
                    "paid_amount": amount_val,
                }
            },
        )

        st = user_states.get(user_id)
        target_qr_id = qr_msg_id or (st.get("qr_msg_id") if st and st.get("order_id") == order_id else None)
        target_txt_id = text_msg_id or (st.get("text_msg_id") if st and st.get("order_id") == order_id else None)
        target_chat_id = chat_id or user_id
        if st and st.get("order_id") == order_id:
            user_states.pop(user_id, None)
        for mid in [target_qr_id, target_txt_id]:
            if mid:
                try:
                    bot.delete_message(target_chat_id, mid)
                except Exception:
                    pass

        u_doc = users_collection.find_one({"user_id": user_id}, {"username": 1, "first_name": 1}) or {}
        buyer_name = u_doc.get("first_name") or "User"
        buyer_username = u_doc.get("username") or ""

        user_msg, b_bind, b_ents = render_receipt_target_caption(
            target="buyer",
            order_id_str=gw_order_id,
            amount=amount_val,
            platform_str=platform,
            plan_str=plan_display,
            buyer_name=buyer_name,
            buyer_username=buyer_username,
            user_id=user_id,
            license_key="QUEUED (WAIT FOR STOCK)",
            utr=utr_val,
            status_text="WAIT FOR STOCK (NO REFUND) ⏳",
        )
        receipt_bindings = collect_receipt_emoji_bindings(duration) + b_bind
        receipt_user = build_verified_receipt_card(
            order_id_str=gw_order_id,
            amount=amount_val,
            platform_str=platform,
            plan_str=plan_display,
            buyer_name=buyer_name,
            buyer_username=buyer_username,
            license_key="QUEUED",
            utr=utr_val,
            user_id=user_id,
            queued_stock=True,
            hide_user=False,
            hide_key=False,
        )
        user_markup = get_buyer_proof_inline_keyboard("QUEUED (WAIT FOR STOCK)")
        if receipt_user:
            send_photo_with_custom_emojis(user_id, photo=receipt_user, caption=user_msg, emoji_bindings=receipt_bindings, extra_entities=b_ents, reply_markup=user_markup)
        else:
            send_formatted_with_custom_emojis(user_id, user_msg, emoji_bindings=receipt_bindings, extra_entities=b_ents, reply_markup=user_markup)

        admin_alert, a_bind, a_ents = render_receipt_target_caption(
            target="admin",
            order_id_str=gw_order_id,
            amount=amount_val,
            platform_str=platform,
            plan_str=plan_display,
            buyer_name=buyer_name,
            buyer_username=buyer_username,
            user_id=user_id,
            license_key="QUEUED (STOCK EMPTY)",
            utr=utr_val,
            status_text="PAID — STOCK EMPTY (AUTO-QUEUE) ⚠️",
        )
        alert_markup = get_admin_proof_inline_keyboard(user_id, buyer_username)
        receipt_admin = build_verified_receipt_card(
            order_id_str=gw_order_id,
            amount=amount_val,
            platform_str=platform,
            plan_str=plan_display,
            buyer_name=buyer_name,
            buyer_username=buyer_username,
            license_key="QUEUED",
            utr=utr_val,
            user_id=user_id,
            queued_stock=True,
            hide_user=False,
            hide_key=False,
        )
        if receipt_admin:
            send_photo_with_custom_emojis(ADMIN_ID, photo=receipt_admin, caption=admin_alert, emoji_bindings=receipt_bindings + a_bind, extra_entities=a_ents, reply_markup=alert_markup)
        else:
            send_formatted_with_custom_emojis(ADMIN_ID, admin_alert, emoji_bindings=receipt_bindings + a_bind, extra_entities=a_ents, reply_markup=alert_markup)

        _publish_proof_to_channel(
            gateway_order_id=gw_order_id,
            amount=amount_val,
            platform_str=platform,
            plan_str=plan_display,
            duration_str=duration,
            utr=utr_val,
            queued_stock=True,
            buyer_name=buyer_name,
            buyer_username=buyer_username,
            user_id=user_id,
            license_key="QUEUED",
        )
        return False, "paid_no_stock", locked_order

    orders_collection.update_one({"id": order_id}, {"$set": {"status": "approved", "utr": utr_val}})

    st = user_states.get(user_id)
    target_qr_id = qr_msg_id or (st.get("qr_msg_id") if st and st.get("order_id") == order_id else None)
    target_txt_id = text_msg_id or (st.get("text_msg_id") if st and st.get("order_id") == order_id else None)
    target_chat_id = chat_id or user_id
    if st and st.get("order_id") == order_id:
        user_states.pop(user_id, None)

    for mid in [target_qr_id, target_txt_id]:
        if mid:
            try:
                bot.delete_message(target_chat_id, mid)
            except Exception:
                pass

    license_key = assigned_key["license_key"]
    u_doc = users_collection.find_one({"user_id": user_id}, {"username": 1, "first_name": 1}) or {}
    buyer_name = u_doc.get("first_name") or "User"
    buyer_username = u_doc.get("username") or ""

    user_caption, b_bind, b_ents = render_receipt_target_caption(
        target="buyer",
        order_id_str=gw_order_id,
        amount=amount_val,
        platform_str=platform,
        plan_str=plan_display,
        buyer_name=buyer_name,
        buyer_username=buyer_username,
        user_id=user_id,
        license_key=license_key,
        utr=utr_val,
        status_text="DELIVERED INSTANTLY ✅",
    )
    receipt_bindings = collect_receipt_emoji_bindings(duration) + b_bind
    receipt_user = build_verified_receipt_card(
        order_id_str=gw_order_id,
        amount=amount_val,
        platform_str=platform,
        plan_str=plan_display,
        buyer_name=buyer_name,
        buyer_username=buyer_username,
        license_key=license_key,
        utr=utr_val,
        user_id=user_id,
        queued_stock=False,
        hide_user=False,
        hide_key=False,
    )
    user_markup = get_buyer_proof_inline_keyboard(license_key)
    if receipt_user:
        send_photo_with_custom_emojis(
            user_id,
            photo=receipt_user,
            caption=user_caption,
            emoji_bindings=receipt_bindings,
            extra_entities=b_ents,
            reply_markup=user_markup,
            mono_key=license_key,
        )
    else:
        send_formatted_with_custom_emojis(
            user_id,
            user_caption,
            emoji_bindings=receipt_bindings,
            extra_entities=b_ents,
            reply_markup=user_markup,
            mono_key=license_key,
        )

    return True, license_key, locked_order

def auto_payment_poller(chat_id, user_id, order_id, gateway_order_id, qr_msg_id=None, text_msg_id=None):
    deadline = time.time() + QR_EXPIRE_SECONDS
    while time.time() < deadline:
        time.sleep(5)
        try:
            row = orders_collection.find_one(
                {"id": order_id},
                {"status": 1, "qr_msg_id": 1, "chat_id": 1},
            )
            if not row or row.get("status") != "pending":
                return
            paid_info = famgateway_verify_order(gateway_order_id)
            if not paid_info:
                continue
            qr_msg_id = qr_msg_id or row.get("qr_msg_id")
            chat_id = row.get("chat_id") or chat_id
            ok, result, order_doc = auto_fulfill_order(
                order_id, chat_id=chat_id, qr_msg_id=qr_msg_id,
                text_msg_id=text_msg_id, payment_info=paid_info,
            )
            if ok and order_doc:
                u_doc = users_collection.find_one(
                    {"user_id": user_id}, {"username": 1, "first_name": 1}
                ) or {}
                _notify_admin_payment_success(order_doc, result, gateway_order_id, paid_info)
                _publish_proof_to_channel(
                    gateway_order_id=gateway_order_id,
                    amount=(paid_info or {}).get("amount") or order_doc.get("payable_amount") or order_doc.get("amount") or "",
                    platform_str=order_doc.get("platform", "android"),
                    plan_str=order_doc.get("plan_display", order_doc.get("duration", "")),
                    duration_str=order_doc.get("duration", ""),
                    utr=(paid_info or {}).get("utr") or "",
                    queued_stock=False,
                    buyer_name=u_doc.get("first_name") or "User",
                    buyer_username=u_doc.get("username") or "",
                    user_id=user_id,
                    license_key=result,
                )
            return
        except Exception as exc:
            # Avoid blindly retrying: a license may already have been claimed.
            try:
                orders_collection.update_one(
                    {"id": order_id, "status": "processing"},
                    {"$set": {"status": "fulfillment_error", "fulfillment_error": str(exc)[:500], "updated_at": time.time()}},
                )
                bot.send_message(
                    ADMIN_ID,
                    f"⚠️ Payment fulfillment needs manual review\nOrder: {order_id}\nGateway: {gateway_order_id}\nError: {str(exc)[:700]}",
                )
            except Exception as notify_exc:
                print(f"PAYMENT REVIEW ALERT FAILED [{order_id}]: {notify_exc}")
            print(f"PAYMENT POLLER ERROR [{order_id}]: {exc}")
            return

# ============================================================
# EDITABLE QR EXPIRY MESSAGE (CUSTOM EMOJIS + TELEGRAM QUOTE)
# ============================================================
DEFAULT_QR_EXPIRY_TEMPLATE = (
    "⌛ Payment Session Expired\n\n"
    "Your payment QR is no longer active, and this order has been closed automatically.\n\n"
    "To continue, please return to the store and create a new order.\n\n"
    "No payment was confirmed for this order."
)

def get_qr_expiry_config():
    cfg = {"template": DEFAULT_QR_EXPIRY_TEMPLATE, "token_map": [], "quote_spans": []}
    try:
        doc = settings_collection.find_one({"_id": "qr_expiry_message"})
        if doc:
            if isinstance(doc.get("template"), str) and doc["template"].strip():
                cfg["template"] = doc["template"]
            if isinstance(doc.get("token_map"), list):
                cfg["token_map"] = doc["token_map"]
            if isinstance(doc.get("quote_spans"), list):
                cfg["quote_spans"] = doc["quote_spans"]
    except Exception as exc:
        print(f"QR EXPIRY CONFIG LOAD ERROR: {exc}")
    return cfg

def set_qr_expiry_message(template, token_map=None, quote_spans=None):
    settings_collection.update_one(
        {"_id": "qr_expiry_message"},
        {"$set": {"template": template, "token_map": token_map or [], "quote_spans": quote_spans or []}},
        upsert=True,
    )

def reset_qr_expiry_message():
    settings_collection.delete_one({"_id": "qr_expiry_message"})

def render_qr_expiry_message(order_id=""):
    cfg = get_qr_expiry_config()
    rendered, entities = render_template_and_entities(
        cfg["template"], token_map=cfg.get("token_map") or [],
        context_vars={"order_id": order_id or ""}, quote_spans=cfg.get("quote_spans") or [],
    )
    return rendered, entities

# ============================================================
# BACKGROUND WORKER (EXPIRED QR TOAST + CLEAN MESSAGE)
# ============================================================
def send_timeout_failed_message(chat_id, user_id, order_id, qr_msg_id=None, text_msg_id=None):
    """Expire only still-pending orders; never race a confirmed payment."""
    time.sleep(QR_EXPIRE_SECONDS)
    try:
        expired = orders_collection.find_one_and_update(
            {"id": order_id, "status": "pending"},
            {"$set": {"status": "expired", "expired_at": time.time()}},
            return_document=False,
        )
        if not expired:
            return
        target_chat_id = expired.get("chat_id") or chat_id or user_id
        target_qr_id = qr_msg_id or expired.get("qr_msg_id")
        target_txt_id = text_msg_id or expired.get("text_msg_id")
        st = user_states.get(user_id)
        if st and st.get("order_id") == order_id:
            target_qr_id = st.get("qr_msg_id") or target_qr_id
            target_txt_id = st.get("text_msg_id") or target_txt_id
            user_states[user_id] = {"type": "home", "nav_stack": ["home"]}
        for mid in (target_qr_id, target_txt_id):
            if mid:
                try:
                    bot.delete_message(target_chat_id, int(mid))
                except Exception:
                    pass
        try:
            expiry_message, expiry_entities = render_qr_expiry_message(order_id)
            send_formatted_with_custom_emojis(
                target_chat_id, expiry_message, emoji_bindings=[],
                extra_entities=expiry_entities,
                reply_markup=get_main_menu_keyboard(user_id),
            )
        except Exception as exc:
            print(f"QR EXPIRY MESSAGE ERROR [{order_id}]: {exc}")
    except Exception as exc:
        print(f"TIMEOUT WORKER ERROR [{order_id}]: {exc}")

# ============================================================
# KEYBOARDS
# ============================================================
def build_reply_keyboard_button(feat_key, pad_to=0, display_text=None):
    # Keep localized button text while preserving the configured Telegram premium icon.
    if display_text is None:
        display_text = feat_plain_button_text(feat_key)
    if pad_to and len(display_text) < pad_to:
        display_text = display_text.ljust(pad_to)
    custom_id = feat_custom_id(feat_key)
    if custom_id:
        try:
            return types.KeyboardButton(text=display_text, icon_custom_emoji_id=str(custom_id))
        except TypeError:
            btn = types.KeyboardButton(text=display_text)
            try:
                btn.icon_custom_emoji_id = str(custom_id)
            except Exception:
                pass
            return btn
    return types.KeyboardButton(text=display_text)

def add_line_by_line_rows(markup, keys_list, pad_width=14):
    for i in range(0, len(keys_list), 2):
        pair = keys_list[i:i + 2]
        if len(pair) == 2:
            buttons = [build_reply_keyboard_button(k, pad_to=pad_width) for k in pair]
        else:
            buttons = [build_reply_keyboard_button(pair[0], pad_to=0)]
        markup.row(*buttons)

def get_main_menu_keyboard(user_id=None):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    main_keys = ["purchase", "my_keys", "how_to_buy", "setup", "language", "support"]
    if user_id == ADMIN_ID:
        main_keys.extend(["super_admin", "broadcast", "gen_key"])
    if user_id:
        lang = get_user_language(user_id)
        localized = []
        for k in main_keys:
            display = LANGUAGE_TEXT[lang].get(k, feat_plain_button_text(k))
            # Custom Telegram emoji is rendered as the button icon; never keep a fallback emoji in its text.
            if feat_custom_id(k):
                display = re.sub(r"^[^\w\u0900-\u097F]+", "", display).strip()
            localized.append(build_reply_keyboard_button(k, display_text=display))
        for i in range(0, len(localized), 2):
            markup.row(*localized[i:i + 2])
    else:
        add_line_by_line_rows(markup, main_keys, pad_width=15)
    return markup

def get_purchase_platform_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(
        build_inline_button(feat_plain_button_text("android"), callback_data="shop_android", feat_key="android"),
        build_inline_button(feat_plain_button_text("ios"), callback_data="shop_ios", feat_key="ios"),
    )
    markup.add(build_inline_button(feat_plain_button_text("back"), callback_data="ui_back_home", feat_key="back"))
    return markup

def get_setup_platform_keyboard():
    android_url = get_setup_link("android") or CHANNEL_LINK
    ios_url = get_setup_link("ios") or CHANNEL_LINK
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(
        build_inline_button(feat_plain_button_text("android"), url=android_url, feat_key="android"),
        build_inline_button(feat_plain_button_text("ios"), url=ios_url, feat_key="ios"),
    )
    markup.add(build_inline_button(feat_plain_button_text("back"), callback_data="ui_back_home", feat_key="back"))
    return markup

def get_super_admin_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["qr", "manager", "feature_editor", "plan_editor", "back"], pad_width=14)
    return markup

def get_unified_loader_manager_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["upload_link", "add_key", "delete_key", "stock_mgr", "back"], pad_width=14)
    return markup

def get_manager_platform_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["android", "ios", "back"], pad_width=12)
    return markup

def get_qr_manager_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["custom_qr", "edit_qr_text", "checkout_qr_btn", "edit_qr_expiry", "reset_qr", "back"], pad_width=14)
    return markup

def get_delete_options_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["del_single", "del_all", "del_platform", "back"], pad_width=12)
    return markup

def get_durations_reply_keyboard(durations):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    d_keys = [DURATION_FEATURE_KEYS[d] for d in durations if d in DURATION_FEATURE_KEYS]
    add_line_by_line_rows(markup, d_keys + ["back"], pad_width=10)
    return markup

def get_key_method_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["add_single", "add_bulk", "back"], pad_width=12)
    return markup

def get_support_reply_keyboard(user_id=None):
    # One clear online support button that opens the owner's Telegram DM.
    lang = get_user_language(user_id) if user_id else "en"
    markup = types.InlineKeyboardMarkup(row_width=1)
    label = LANGUAGE_TEXT[lang]["care_button"]
    telegram_url = f"https://t.me/{OWNER_USERNAME.lstrip('@')}"
    markup.add(build_inline_button(label, url=telegram_url, feat_key="support"))
    markup.add(build_inline_button(feat_plain_button_text("back") or ("Back" if lang == "en" else "वापस"), callback_data="ui_back_home", feat_key="back"))
    return markup

def get_contact_owner_inline_keyboard():
    # Compatibility alias for any older internal call sites.
    return get_support_reply_keyboard()

def get_back_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["back"], pad_width=0)
    return markup

# ============================================================
# ORDER CANCEL
# ============================================================
def _cancel_pending_order(chat_id, user_id, order_id=None, qr_msg_id=None):
    state = user_states.get(user_id) or {}
    target_order_id = order_id if order_id is not None else state.get("order_id")
    target_qr_id = qr_msg_id or (state.get("qr_msg_id") if state.get("order_id") == target_order_id else None)
    target_txt_id = state.get("text_msg_id") if state.get("order_id") == target_order_id else None

    if state.get("order_id") == target_order_id or order_id is None:
        user_states.pop(user_id, None)

    for mid in [target_qr_id, target_txt_id]:
        if mid:
            try:
                bot.delete_message(chat_id, mid)
            except Exception:
                pass

    if target_order_id is not None:
        try:
            orders_collection.delete_one({"id": int(target_order_id), "user_id": user_id, "status": {"$in": ["pending", "awaiting_approval"]}})
        except Exception:
            pass
    else:
        try:
            orders_collection.delete_many({"user_id": user_id, "status": {"$in": ["pending", "awaiting_approval"]}})
        except Exception:
            pass

@bot.callback_query_handler(func=lambda call: call.data.startswith("cancel_order_"))
def handle_cancel_order_callback(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        toast_ok(call, "toast_blocked_user")
        return
    raw_id = call.data.replace("cancel_order_", "", 1)
    order_id = int(raw_id) if raw_id.isdigit() else None
    qr_msg_id = call.message.message_id if call.message else None
    _cancel_pending_order(call.message.chat.id, user_id, order_id=order_id, qr_msg_id=qr_msg_id)
    toast_ok(call, "order_cancel")
    replace_ui_message(
        call.message.chat.id,
        feat_text("order_cancel"),
        parse_mode="Markdown",
        reply_markup=get_main_menu_keyboard(user_id),
    )

@bot.message_handler(
    func=lambda message: is_order_cancel_text(message.text),
    content_types=["text"],
)
def handle_cancel_button(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return
    _cancel_pending_order(message.chat.id, user_id)
    replace_ui_message(
        message.chat.id,
        feat_text("order_cancel"),
        parse_mode="Markdown",
        reply_markup=get_main_menu_keyboard(user_id),
    )

# ============================================================
# INLINE PLAN SENDERS & LIVE STOCK / PRICE LIST
# ============================================================
def build_duration_emoji_bindings(duration_str):
    bindings = []
    seen = set()
    fkey = DURATION_FEATURE_KEYS.get(duration_str)
    candidates = [fkey, "dur_5h", "dur_1d", "dur_2d", "dur_7d", "dur_30d"]
    for ck in candidates:
        if not ck:
            continue
        cf = feat_cfg(ck)
        emo = cf.get("emoji")
        ceid = cf.get("custom_emoji_id")
        if emo and ceid and (emo, str(ceid)) not in seen:
            seen.add((emo, str(ceid)))
            bindings.append((emo, str(ceid)))
        for tk in (cf.get("token_map") or []):
            if isinstance(tk, (list, tuple)) and len(tk) >= 3 and tk[1] and tk[2]:
                pair = (tk[1], str(tk[2]))
                if pair not in seen:
                    seen.add(pair)
                    bindings.append(pair)
    return bindings

def build_all_plan_emoji_bindings(durations_list=None):
    bindings = []
    seen = set()
    durs = list(durations_list or []) + list(DURATION_FEATURE_KEYS.keys())
    for d in durs:
        for emo, ceid in build_duration_emoji_bindings(d):
            if (emo, ceid) not in seen:
                seen.add((emo, ceid))
                bindings.append((emo, ceid))
    return bindings

def format_inline_plan_prefix(df):
    if df.get("custom_emoji_id"):
        return ""
    emo = (df.get("emoji") or "").strip()
    return f"{emo} " if emo else ""

def send_android_plans_inline(chat_id, anchor_msg_id=None):
    markup = types.InlineKeyboardMarkup(row_width=1)
    plan_tuples = get_android_plans_tuples()
    extra_bindings = build_all_plan_emoji_bindings([dur for _, dur, _ in plan_tuples])
    for _, duration, amount in plan_tuples:
        df = dur_feat(duration)
        df_key = DURATION_FEATURE_KEYS.get(duration)
        stock_count = keys_collection.count_documents({"platform": "android", "duration": duration, "status": "unused"})
        stock_tag = format_feature_template("stock_label", count=stock_count) if stock_count > 0 else feat_label("out_of_stock_label")
        dur_lbl = feat_label(df_key, duration) if df_key else df["label"]
        button_title = format_feature_template("plan_btn_android", duration=dur_lbl, amount=amount, stock=stock_tag)
        cb_duration = duration.replace(" ", "_")
        markup.add(build_inline_button(button_title, callback_data=f"plan_android_{cb_duration}_{amount}", feat_key=df_key))
    markup.add(build_inline_button(feat_plain_button_text("back"), callback_data="shop_back_platform", feat_key="back"))
    title_txt = format_feature_template("plan_title_android", android=feat_text("android"), purchase=feat_text("purchase"))
    replace_ui_message(chat_id, title_txt, emoji_bindings=extra_bindings, reply_markup=markup, parse_mode="Markdown")

def send_ios_loaders_inline(chat_id, anchor_msg_id=None):
    markup = types.InlineKeyboardMarkup(row_width=1)
    extra_bindings = []
    ios_map = get_ios_loader_plans_map()
    for loader_key, (loader_name, plans) in ios_map.items():
        lf = ios_loader_feat(loader_key)
        if lf.get("emoji") and lf.get("custom_emoji_id"):
            extra_bindings.append((lf["emoji"], lf["custom_emoji_id"]))
        for _, dur, _ in plans:
            for emo, ceid in build_duration_emoji_bindings(dur):
                if (emo, ceid) not in extra_bindings:
                    extra_bindings.append((emo, ceid))
        total_stock = sum(keys_collection.count_documents({"platform": "ios", "duration": dur, "status": "unused"}) for _, dur, _ in plans)
        stock_tag = format_feature_template("stock_label", count=total_stock) if total_stock > 0 else feat_label("out_of_stock_label")
        l_lbl = feat_label(loader_key) or loader_name
        btn_txt = format_feature_template("ios_loader_btn", loader=l_lbl, stock=stock_tag)
        markup.add(build_inline_button(btn_txt, callback_data=f"ios_plan_{loader_key}", feat_key=loader_key))
    markup.add(build_inline_button(feat_plain_button_text("back"), callback_data="shop_back_platform", feat_key="back"))
    title_txt = format_feature_template("plan_title_ios", ios=feat_text("ios"), purchase=feat_text("purchase"))
    replace_ui_message(chat_id, title_txt, emoji_bindings=extra_bindings, reply_markup=markup, parse_mode="Markdown")

def send_live_stock_and_prices(chat_id):
    extra_bindings = []
    lines = [f"{feat_text('live_stock')}\n", f"{feat_text('android')}"]
    for _, duration, amount in get_android_plans_tuples():
        df = dur_feat(duration)
        if df.get("emoji") and df.get("custom_emoji_id"):
            extra_bindings.append((df["emoji"], df["custom_emoji_id"]))
        cnt = keys_collection.count_documents({"platform": "android", "duration": duration, "status": "unused"})
        status_txt = format_feature_template("stock_label", count=cnt) if cnt > 0 else feat_label("out_of_stock_label")
        prefix = f"{df['emoji']} " if df.get("emoji") else ""
        lines.append(f"{prefix}{df['label']} - ₹{amount} ({status_txt})")

    lines.append(f"\n{feat_text('ios')}")
    ios_map = get_ios_loader_plans_map()
    for loader_key, (loader_name, plans) in ios_map.items():
        lf = ios_loader_feat(loader_key)
        if lf.get("emoji") and lf.get("custom_emoji_id"):
            extra_bindings.append((lf["emoji"], lf["custom_emoji_id"]))
        l_pref = f"{lf['emoji']} " if lf.get("emoji") else ""
        l_lbl = feat_label(loader_key) or loader_name
        lines.append(f"{l_pref}{l_lbl}")
        for _, duration, amount in plans:
            df = dur_feat(duration)
            if df.get("emoji") and df.get("custom_emoji_id"):
                extra_bindings.append((df["emoji"], df["custom_emoji_id"]))
            cnt = keys_collection.count_documents({"platform": "ios", "duration": duration, "status": "unused"})
            status_txt = format_feature_template("stock_label", count=cnt) if cnt > 0 else feat_label("out_of_stock_label")
            d_pref = f"{df['emoji']} " if df.get("emoji") else ""
            lines.append(f"  {d_pref}{df['label']} - ₹{amount} ({status_txt})")

    replace_ui_message(chat_id, "\n".join(lines), emoji_bindings=extra_bindings, parse_mode="Markdown")

# ============================================================
# SHARED CHECKOUT HELPER (LOCAL UPI QR + SCREENSHOT APPROVAL)
# ============================================================
def start_plan_checkout(chat_id, user_obj, platform, duration, amount, platform_label=None):
    user_id = user_obj.id
    plat = "ios" if "ios" in str(platform or "").lower() else "android"
    plat_lbl = platform_label or (feat_label("ios") if plat == "ios" else feat_label("android")) or plat.capitalize()
    plan_display = dur_feat(duration)["label"]

    unused_cnt = keys_collection.count_documents({"platform": plat, "duration": duration, "status": "unused"})
    if unused_cnt <= 0:
        replace_ui_message(chat_id, f"Out Of Stock ({plat_lbl} • {plan_display})", parse_mode="Markdown")
        if plat == "android":
            send_android_plans_inline(chat_id)
        else:
            send_ios_loaders_inline(chat_id)
        return

    try:
        fg_order = famgateway_create_order(amount=amount, customer_name=get_raw_user_name(user_obj))
    except Exception as e:
        replace_ui_message(chat_id, f"`{e}`", parse_mode="Markdown")
        return

    gateway_order_id = fg_order["gateway_order_id"]
    payable_amount = fg_order["payable_amount"]
    qr_url = fg_order.get("qr_url")
    checkout_url = fg_order.get("checkout_url")
    gw_upi_id = fg_order.get("upi_id") or "Gateway"

    current_time = time.time()
    order_id = get_next_id("orders")
    orders_collection.insert_one({
        "id": order_id,
        "gateway_order_id": gateway_order_id,
        "user_id": user_id,
        "platform": plat,
        "duration": duration,
        "plan_display": f"{plat_lbl} · {plan_display}",
        "amount": amount,
        "payable_amount": payable_amount,
        "created_at": current_time,
        "status": "pending",
    })

    if not qr_url:
        orders_collection.update_one({"id": order_id}, {"$set": {"status": "qr_error"}})
        replace_ui_message(chat_id, "Payment QR is temporarily unavailable. Please try again shortly.")
        return

    caption_text, qr_bindings, custom_ents = build_qr_caption(
        payable_amount, plat_lbl, plan_display, order_ref=gateway_order_id, upi_vpa=gw_upi_id
    )
    try:
        qr_card = build_styled_qr_card(plat_lbl, plan_display, payable_amount, order_ref=gateway_order_id, qr_url=qr_url)
    except Exception as exc:
        orders_collection.update_one({"id": order_id}, {"$set": {"status": "qr_error"}})
        replace_ui_message(chat_id, "Payment QR is temporarily unavailable. Please try again shortly.")
        print(f"FAMGATEWAY QR BUILD FAILED: {exc}")
        return

    qr_msg_id = None
    try:
        qr_bindings = list(qr_bindings or []) + build_duration_emoji_bindings(duration)
        qr_msg = send_photo_with_custom_emojis(
            chat_id=chat_id,
            photo=qr_card,
            caption=caption_text,
            emoji_bindings=qr_bindings,
            extra_entities=custom_ents,
            reply_markup=get_qr_inline_keyboard(order_id, checkout_url=checkout_url),
        )
        qr_msg_id = qr_msg.message_id if qr_msg else None
        if not qr_msg_id:
            raise RuntimeError("Telegram did not confirm QR message delivery")
        orders_collection.update_one(
            {"id": order_id, "status": "pending"},
            {"$set": {"qr_msg_id": int(qr_msg_id), "chat_id": int(chat_id)}},
        )
    except Exception as exc:
        orders_collection.update_one({"id": order_id}, {"$set": {"status": "qr_error"}})
        replace_ui_message(chat_id, "Could not send the payment QR. Please try again shortly.")
        print(f"FAMGATEWAY QR SEND FAILED: {exc}")
        return

    user_states[user_id] = {
        "type": "plan",
        "order_id": order_id,
        "gateway_order_id": gateway_order_id,
        "platform": plat,
        "duration": duration,
        "plan_display": f"{plat_lbl} · {plan_display}",
        "amount": amount,
        "timestamp": current_time,
        "qr_msg_id": qr_msg_id,
    }
    threading.Thread(target=auto_payment_poller, args=(chat_id, user_id, order_id, gateway_order_id, qr_msg_id, None), daemon=True).start()
    threading.Thread(target=send_timeout_failed_message, args=(chat_id, user_id, order_id, qr_msg_id, None), daemon=True).start()

# ============================================================
# COMMANDS (/start, /block, /unblock, /deliver)
# ============================================================
@bot.message_handler(commands=["start"])
def send_welcome(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return
    users_collection.update_one(
        {"user_id": user_id},
        {"$set": {"user_id": user_id, "username": message.from_user.username, "first_name": message.from_user.first_name}},
        upsert=True,
    )
    user_name = get_raw_user_name(message.from_user)
    user_states[user_id] = {"type": "home", "nav_stack": ["home"]}
    w_txt, w_ents = _render_feature_raw("welcome_msg", user_name=user_name)
    replace_ui_message(message.chat.id, w_txt, extra_entities=w_ents, reply_markup=get_main_menu_keyboard(user_id))

@bot.message_handler(commands=["block"])
def cmd_block_user(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").strip().split()
    if len(parts) < 2 or not parts[1].isdigit():
        replace_ui_message(message.chat.id, "/block <id>", parse_mode="Markdown")
        return
    target_id = int(parts[1])
    if target_id == ADMIN_ID:
        replace_ui_message(message.chat.id, "Admin Protected", parse_mode="Markdown")
        return
    blocked_collection.update_one({"user_id": target_id}, {"$set": {"user_id": target_id}}, upsert=True)
    replace_ui_message(message.chat.id, "User Blocked", parse_mode="Markdown")

@bot.message_handler(commands=["unblock"])
def cmd_unblock_user(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").strip().split()
    if len(parts) < 2 or not parts[1].isdigit():
        replace_ui_message(message.chat.id, "/unblock <id>", parse_mode="Markdown")
        return
    target_id = int(parts[1])
    res = blocked_collection.delete_one({"user_id": target_id})
    replace_ui_message(message.chat.id, "User Unblocked" if res.deleted_count > 0 else "Not Found", parse_mode="Markdown")

@bot.message_handler(commands=["deliver"])
def cmd_deliver_queued_key(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").strip().split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        replace_ui_message(message.chat.id, "Use: `/deliver <order_id> <KEY>`", parse_mode="Markdown")
        return
    order_id = int(parts[1])
    license_key = parts[2].strip()
    order_doc = orders_collection.find_one({"id": order_id})
    if not order_doc:
        replace_ui_message(message.chat.id, "Order Not Found", parse_mode="Markdown")
        return
    deliver_key_to_order(order_doc, license_key, admin_chat_id=message.chat.id)

# ============================================================
# QUEUED ORDER ADD-STOCK CALLBACK
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("qadd_"))
def handle_queued_add_stock_callback(call):
    if call.from_user.id != ADMIN_ID:
        toast_ok(call, "toast_admin_only")
        return
    rest = call.data.replace("qadd_", "", 1)
    mode = "single" if rest.startswith("single_") else "bulk"
    tail = rest[len(mode) + 1:]
    parts = tail.split("_")
    order_id = int(parts[0])
    platform = parts[1]
    duration = "_".join(parts[2:]).replace("_", " ")

    state_type = "waiting_single_key" if mode == "single" else "waiting_bulk_keys"
    user_states[ADMIN_ID] = {
        "type": state_type,
        "platform": platform,
        "duration": duration,
        "queue_order_id": order_id,
    }
    toast_ok(call, "toast_send_text")
    replace_ui_message(
        call.message.chat.id,
        f"Add {mode.title()} Key for Order `#{order_id}` (`{platform}` • `{duration}`)",
        parse_mode="Markdown",
        reply_markup=get_back_reply_keyboard(),
    )

# ============================================================
# OPEN PURCHASE KEY INLINE BUTTON
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data == "open_purchase_key")
def handle_open_purchase_key_callback(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        toast_ok(call, "toast_blocked_user")
        return
    toast_ok(call, "toast_store_opened")
    user_states[user_id] = {"type": "purchase_platform", "nav_stack": ["home", "purchase_platform"]}
    u_name = get_raw_user_name(call.from_user)
    replace_feature_ui_message(
        call.message.chat.id,
        "purchase_header",
        user_name=u_name,
        reply_markup=get_purchase_platform_keyboard(),
    )

# ============================================================
# INLINE BACK FOR STORE & SETUP
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data in ["ui_back_home", "shop_back_platform"])
def handle_inline_back(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        toast_ok(call, "toast_blocked_user")
        return
    toast_ok(call, "toast_back_menu")
    if call.data == "shop_back_platform":
        u_name = get_raw_user_name(call.from_user)
        user_states[user_id] = {"type": "purchase_platform", "nav_stack": ["home", "purchase_platform"]}
        replace_feature_ui_message(call.message.chat.id, "purchase_header", user_name=u_name, reply_markup=get_purchase_platform_keyboard())
        return
    user_states[user_id] = {"type": "home", "nav_stack": ["home"]}
    replace_ui_message(call.message.chat.id, feat_text("main_menu"), parse_mode="Markdown", reply_markup=get_main_menu_keyboard(user_id))

# ============================================================
# BACK BUTTON HANDLER
# ============================================================
@bot.message_handler(func=lambda message: find_feature_key_by_button_text(message.text) == "back")
def handle_platform_back(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return
    state = user_states.get(user_id) or {}
    st_type = state.get("type")

    if user_id == ADMIN_ID:
        if st_type in ["waiting_custom_qr_amount", "waiting_qr_text_input", "waiting_qr_expiry_input"]:
            user_states[ADMIN_ID] = {"type": "qr_manager", "nav_stack": ["home", "super_admin", "qr_manager"]}
            replace_ui_message(message.chat.id, feat_text("qr"), parse_mode="Markdown", reply_markup=get_qr_manager_reply_keyboard())
            return
        if st_type in ["receipt_editor_home", "waiting_rcpt_template", "waiting_rcpt_btn", "waiting_admin_ss_caption", "waiting_approval_button_labels", "waiting_generated_keys_template"]:
            user_states[ADMIN_ID] = {"type": "feature_editor", "nav_stack": ["home", "super_admin", "feature_editor"]}
            send_feature_editor_list(message.chat.id)
            return
        if st_type in ["waiting_feat_edit_choice", "waiting_feat_new_name", "waiting_feat_new_emoji", "waiting_feat_custom_emoji_id"]:
            user_states[ADMIN_ID] = {"type": "feature_editor", "nav_stack": ["home", "super_admin", "feature_editor"]}
            send_feature_editor_list(message.chat.id)
            return
        if st_type in ["waiting_plan_new_price", "waiting_plan_new_duration"]:
            group_key = state.get("group_key", "android")
            send_plan_group_panel(message.chat.id, group_key)
            return
        if st_type in ["waiting_gen_key_count"]:
            send_generate_key_home(message.chat.id)
            return
        if st_type in ["gen_key_menu"]:
            user_states[ADMIN_ID] = {"type": "home", "nav_stack": ["home"]}
            replace_ui_message(message.chat.id, feat_text("main_menu"), parse_mode="Markdown", reply_markup=get_main_menu_keyboard(user_id))
            return
        if st_type in [
            "waiting_loader_action_platform", "waiting_setup_link_input", "delete_menu_choice",
            "waiting_delete_single_key", "waiting_delete_all_select_dur", "view_stock_select_dur",
            "waiting_single_key", "waiting_bulk_keys", "waiting_key_method", "waiting_select_key_dur",
        ]:
            user_states[ADMIN_ID] = {"type": "loader_manager", "nav_stack": ["home", "super_admin", "loader_manager"]}
            replace_ui_message(message.chat.id, feat_text("manager"), parse_mode="Markdown", reply_markup=get_unified_loader_manager_keyboard())
            return
        if st_type in ["qr_manager", "loader_manager", "feature_editor", "plan_editor"]:
            user_states[ADMIN_ID] = {"type": "super_admin", "nav_stack": ["home", "super_admin"]}
            sa_txt, sa_ents = _render_feature_raw("super_admin")
            replace_ui_message(message.chat.id, sa_txt, extra_entities=sa_ents, parse_mode="Markdown", reply_markup=get_super_admin_reply_keyboard())
            return

    if st_type == "purchase_plans":
        u_name = get_raw_user_name(message.from_user)
        user_states[user_id] = {"type": "purchase_platform", "nav_stack": ["home", "purchase_platform"]}
        replace_feature_ui_message(message.chat.id, "purchase_header", user_name=u_name, reply_markup=get_purchase_platform_keyboard())
        return

    user_states[user_id] = {"type": "home", "nav_stack": ["home"]}
    replace_ui_message(message.chat.id, feat_text("main_menu"), parse_mode="Markdown", reply_markup=get_main_menu_keyboard(user_id))

# ============================================================
# INLINE STORE + SETUP CALLBACKS
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data in ["shop_android", "shop_ios"])
def handle_store_platform_callback(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        toast_ok(call, "toast_blocked_user")
        return
    toast_ok(call, "toast_store_opened")
    plat = "android" if call.data == "shop_android" else "ios"
    user_states[user_id] = {"type": "purchase_plans", "platform": plat, "nav_stack": ["home", "purchase_platform", "purchase_plans"]}
    if plat == "android":
        send_android_plans_inline(call.message.chat.id)
    else:
        send_ios_loaders_inline(call.message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data in ["setup_android", "setup_ios"])
def handle_setup_platform_callback(call):
    if is_blocked(call.from_user.id):
        toast_ok(call, "toast_blocked_user")
        return
    platform = "android" if call.data == "setup_android" else "ios"
    target_link = get_setup_link(platform) or CHANNEL_LINK
    title = feat_text("android") if platform == "android" else feat_text("ios")
    toast_ok(call, "toast_setup_ready")
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(build_inline_button(f"{feat_plain_button_text('setup')} - {feat_plain_button_text(platform)}", url=target_link, feat_key="setup", extra_feat_keys=[platform]))
    markup.add(build_inline_button(feat_plain_button_text("back"), callback_data="ui_back_home", feat_key="back"))
    replace_ui_message(call.message.chat.id, f"{title}\n{target_link}", reply_markup=markup, parse_mode="Markdown")

# ============================================================
# BROADCAST & GENERATE KEY
# ============================================================
@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "broadcast")
def broadcast_prompt(message):
    user_states[ADMIN_ID] = {"type": "waiting_broadcast_message", "nav_stack": ["home", "broadcast"]}
    replace_ui_message(message.chat.id, feat_text("broadcast"), parse_mode="Markdown", reply_markup=get_back_reply_keyboard())

def send_generate_key_home(chat_id, anchor_msg_id=None):
    user_states[ADMIN_ID] = {"type": "gen_key_menu", "nav_stack": ["home", "gen_key_menu"]}
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        build_inline_button(feat_plain_button_text("android"), callback_data="genkey_plat_android", feat_key="android"),
        build_inline_button(feat_plain_button_text("ios"), callback_data="genkey_plat_ios", feat_key="ios"),
    )
    replace_ui_message(chat_id, feat_text("gen_key"), parse_mode="Markdown", reply_markup=markup)

@bot.message_handler(func=lambda message: find_feature_key_by_button_text(message.text) == "gen_key")
def sa_generate_key_handler(message):
    if message.from_user.id != ADMIN_ID:
        return
    send_generate_key_home(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("genkey_"))
def handle_generate_key_callback(call):
    if call.from_user.id != ADMIN_ID:
        toast_ok(call, "toast_admin_only")
        return
    payload = call.data.replace("genkey_", "", 1)
    if payload == "home":
        toast_ok(call, "toast_back_menu")
        send_generate_key_home(call.message.chat.id)
        return
    if payload.startswith("plat_"):
        toast_ok(call, "toast_select_plan")
        plat = payload.replace("plat_", "", 1)
        durs = get_android_durations() if plat == "android" else get_ios_durations()
        markup = types.InlineKeyboardMarkup(row_width=2)
        for d in durs:
            df = dur_feat(d)
            df_key = DURATION_FEATURE_KEYS.get(d)
            cb_d = d.replace(" ", "_")
            pref = format_inline_plan_prefix(df)
            d_lbl = feat_label(df_key, d) if df_key else df["label"]
            stock_cnt = keys_collection.count_documents({"platform": plat, "duration": d, "status": "unused"})
            markup.add(
                build_inline_button(f"{pref}{d_lbl} (1 • {stock_cnt})", callback_data=f"genkey_make_{plat}_{cb_d}_1", feat_key=df_key),
                build_inline_button(f"{pref}{d_lbl} (Count)", callback_data=f"genkey_askcnt_{plat}_{cb_d}", feat_key=df_key),
            )
        markup.add(build_inline_button(feat_plain_button_text("back"), callback_data="genkey_home", feat_key="back"))
        replace_ui_message(call.message.chat.id, feat_text("gen_key"), emoji_bindings=build_all_plan_emoji_bindings(durs), parse_mode="Markdown", reply_markup=markup)
        return
    if payload.startswith("askcnt_"):
        toast_ok(call, "toast_enter_count")
        rest = payload.replace("askcnt_", "", 1)
        plat = "android" if rest.startswith("android_") else "ios"
        dur = rest[len(plat) + 1:].replace("_", " ")
        stock_cnt = keys_collection.count_documents({"platform": plat, "duration": dur, "status": "unused"})
        user_states[ADMIN_ID] = {"type": "waiting_gen_key_count", "platform": plat, "duration": dur}
        replace_ui_message(call.message.chat.id, f"{feat_text('gen_key')} ({dur}) — Stock: `{stock_cnt}`", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        return
    if payload.startswith("make_"):
        rest = payload.replace("make_", "", 1)
        plat = "android" if rest.startswith("android_") else "ios"
        tail = rest[len(plat) + 1:]
        last_us = tail.rfind("_")
        dur = tail[:last_us].replace("_", " ")
        cnt = int(tail[last_us + 1:])
        claimed_keys, remaining_stock = claim_keys_from_stock(plat, dur, cnt, assigned_to=ADMIN_ID)
        df = dur_feat(dur)
        if not claimed_keys:
            toast_ok(call, "toast_no_stock")
            replace_ui_message(call.message.chat.id, f"Out Of Stock ({plat} • {df['label']}) — Available: `{remaining_stock}`", emoji_bindings=build_duration_emoji_bindings(dur), parse_mode="Markdown", reply_markup=get_main_menu_keyboard(ADMIN_ID))
            return
        toast_ok(call, "toast_keys_created")
        keys_markup = types.InlineKeyboardMarkup(row_width=1)
        for k in claimed_keys:
            keys_markup.add(build_copy_key_button(k, platform_str=plat))
        generated_message, generated_entities = render_generated_keys_message(
            plat, df["label"], len(claimed_keys), remaining_stock, "\n".join(claimed_keys)
        )
        send_formatted_with_custom_emojis(
            call.message.chat.id, generated_message, extra_entities=generated_entities,
            reply_markup=keys_markup,
        )

# ============================================================
# SUPER ADMIN PANEL, MANAGERS, RECEIPT EDITOR & PLAN EDITOR
# ============================================================
@bot.message_handler(func=lambda message: find_feature_key_by_button_text(message.text) == "super_admin")
def super_admin_panel(message):
    if message.from_user.id != ADMIN_ID:
        replace_ui_message(message.chat.id, "Access Denied", parse_mode="Markdown")
        return
    user_states[ADMIN_ID] = {"type": "super_admin", "nav_stack": ["home", "super_admin"]}
    sa_txt, sa_ents = _render_feature_raw("super_admin")
    replace_ui_message(message.chat.id, sa_txt, extra_entities=sa_ents, parse_mode="Markdown", reply_markup=get_super_admin_reply_keyboard())

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "qr")
def sa_qr_manager_handler(message):
    user_states[ADMIN_ID] = {"type": "qr_manager", "nav_stack": ["home", "super_admin", "qr_manager"]}
    replace_ui_message(message.chat.id, feat_text("qr"), parse_mode="Markdown", reply_markup=get_qr_manager_reply_keyboard())

@bot.message_handler(
    func=lambda message: (
        message.from_user.id == ADMIN_ID
        and (user_states.get(ADMIN_ID) or {}).get("type") == "qr_manager"
        and find_feature_key_by_button_text(message.text) in ["custom_qr", "edit_qr_text", "edit_qr_expiry", "reset_qr", "checkout_qr_btn"]
    ),
    content_types=["text"],
)
def sa_qr_manager_actions(message):
    qr_act = find_feature_key_by_button_text(message.text)
    if qr_act == "custom_qr":
        user_states[ADMIN_ID] = {"type": "waiting_custom_qr_amount"}
        replace_ui_message(message.chat.id, feat_text("custom_qr"), parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
    elif qr_act == "edit_qr_text":
        qcfg = get_qr_config()
        preview_text, preview_entities = render_template_and_entities(
            qcfg["text_template"], token_map=qcfg.get("token_map") or [],
            context_vars={"amount": "25", "platform": "Android", "plan": "5 Hour", "upi_id": UPI_ID, "upi_name": UPI_NAME, "owner": OWNER_USERNAME, "order_id": "ORDER_ID"},
            quote_spans=qcfg.get("quote_spans") or [],
        )
        user_states[ADMIN_ID] = {"type": "waiting_qr_text_input"}
        preview_msg = preview_text or "(QR caption is currently empty)"
        replace_ui_message(
            message.chat.id, preview_msg,
            extra_entities=preview_entities,
            reply_markup=get_back_reply_keyboard()
        )
    elif qr_act == "edit_qr_expiry":
        cfg = get_qr_expiry_config()
        preview, preview_entities = render_qr_expiry_message("ORD-2501")
        user_states[ADMIN_ID] = {"type": "waiting_qr_expiry_input"}
        replace_ui_message(
            message.chat.id,
            "QR Expiry Message Editor\n\n"
            "Variable available: {order_id}\n"
            "Telegram Quote + custom emojis supported.\n\n"
            f"Current preview:\n{preview}\n\n"
            "Send the new expiry message exactly as you want it:",
            extra_entities=preview_entities, reply_markup=get_back_reply_keyboard(),
        )
    elif qr_act == "checkout_qr_btn":
        send_feature_edit_panel(message.chat.id, "checkout_qr_btn")
    elif qr_act == "reset_qr":
        reset_qr_customization()
        user_states[ADMIN_ID] = {"type": "qr_manager"}
        replace_ui_message(message.chat.id, feat_text("reset_qr"), parse_mode="Markdown", reply_markup=get_qr_manager_reply_keyboard())

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "manager")
def sa_loader_manager_handler(message):
    user_states[ADMIN_ID] = {"type": "loader_manager", "nav_stack": ["home", "super_admin", "loader_manager"]}
    replace_ui_message(message.chat.id, feat_text("manager"), parse_mode="Markdown", reply_markup=get_unified_loader_manager_keyboard())

@bot.message_handler(
    func=lambda message: (
        message.from_user.id == ADMIN_ID
        and (user_states.get(ADMIN_ID) or {}).get("type") == "loader_manager"
        and find_feature_key_by_button_text(message.text) in ["upload_link", "add_key", "delete_key", "stock_mgr"]
    ),
    content_types=["text"],
)
def sa_loader_manager_actions(message):
    act = find_feature_key_by_button_text(message.text)
    sub_map = {"upload_link": "upload_setup_link", "add_key": "add_key", "delete_key": "delete_key", "stock_mgr": "stock"}
    user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": sub_map[act]}
    replace_ui_message(message.chat.id, f"{feat_text(act)} — Select Platform", parse_mode="Markdown", reply_markup=get_manager_platform_keyboard())

def send_plan_editor_home(chat_id, anchor_msg_id=None):
    user_states[ADMIN_ID] = {"type": "plan_editor"}
    pm = get_all_plans()
    lines = [f"{feat_text('plan_editor')}\n"]
    for gk, title in [("android", feat_text("android")), ("win_ios", feat_text("win_ios")), ("aurix_ios", feat_text("aurix_ios"))]:
        lines.append(f"{title}:")
        for p in pm[gk]:
            lines.append(f"  {p['duration']} — ₹{p['amount']}")
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        build_inline_button(feat_plain_button_text("android"), callback_data="planedit_group_android", feat_key="android"),
        build_inline_button(feat_plain_button_text("win_ios"), callback_data="planedit_group_win_ios", feat_key="win_ios"),
        build_inline_button(feat_plain_button_text("aurix_ios"), callback_data="planedit_group_aurix_ios", feat_key="aurix_ios"),
        types.InlineKeyboardButton("Reset Plans", callback_data="planedit_reset_all"),
    )
    replace_ui_message(chat_id, "\n".join(lines), parse_mode="Markdown", reply_markup=markup)

def send_plan_group_panel(chat_id, group_key, anchor_msg_id=None):
    pm = get_all_plans()
    if group_key not in pm:
        return
    user_states[ADMIN_ID] = {"type": "plan_editor", "group_key": group_key}
    markup = types.InlineKeyboardMarkup(row_width=1)
    for p in pm[group_key]:
        df_key = DURATION_FEATURE_KEYS.get(p["duration"])
        markup.add(build_inline_button(f"{p['duration']} — ₹{p['amount']}", callback_data=f"planedit_item_{group_key}_{p['id']}", feat_key=df_key))
    markup.add(build_inline_button(feat_plain_button_text("back"), callback_data="planedit_home", feat_key="back"))
    replace_ui_message(chat_id, feat_text("plan_editor"), parse_mode="Markdown", reply_markup=markup)

def send_plan_item_panel(chat_id, group_key, plan_id, anchor_msg_id=None):
    pm = get_all_plans()
    target = next((x for x in pm.get(group_key, []) if x["id"] == plan_id), None)
    if not target:
        return
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("Edit Price", callback_data=f"planedit_setprice_{group_key}_{plan_id}"),
        types.InlineKeyboardButton("Edit Time", callback_data=f"planedit_setdur_{group_key}_{plan_id}"),
    )
    markup.add(build_inline_button(feat_plain_button_text("back"), callback_data=f"planedit_group_{group_key}", feat_key="back"))
    replace_ui_message(chat_id, f"{feat_text('plan_editor')}\n├ {target['duration']}\n└ ₹{target['amount']}", parse_mode="Markdown", reply_markup=markup)

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "plan_editor")
def sa_plan_editor_handler(message):
    send_plan_editor_home(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("planedit_"))
def handle_plan_editor_callback(call):
    if call.from_user.id != ADMIN_ID:
        toast_ok(call, "toast_admin_only")
        return
    payload = call.data.replace("planedit_", "", 1)
    if payload == "home":
        toast_ok(call, "toast_back_menu")
        send_plan_editor_home(call.message.chat.id)
        return
    if payload == "reset_all":
        reset_all_plans()
        toast_ok(call, "toast_plans_reset")
        send_plan_editor_home(call.message.chat.id)
        return
    if payload.startswith("group_"):
        toast_ok(call, "toast_section_opened")
        send_plan_group_panel(call.message.chat.id, payload.replace("group_", "", 1))
        return
    if payload.startswith("item_"):
        toast_ok(call, "toast_plan_selected")
        rest = payload.replace("item_", "", 1)
        gk = "win_ios" if rest.startswith("win_ios_") else ("aurix_ios" if rest.startswith("aurix_ios_") else rest.split("_")[0])
        send_plan_item_panel(call.message.chat.id, gk, rest[len(gk) + 1:])
        return
    if payload.startswith("setprice_"):
        toast_ok(call, "toast_send_price")
        rest = payload.replace("setprice_", "", 1)
        gk = "win_ios" if rest.startswith("win_ios_") else ("aurix_ios" if rest.startswith("aurix_ios_") else rest.split("_")[0])
        user_states[ADMIN_ID] = {"type": "waiting_plan_new_price", "group_key": gk, "plan_id": rest[len(gk) + 1:]}
        replace_ui_message(call.message.chat.id, "₹", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        return
    if payload.startswith("setdur_"):
        toast_ok(call, "toast_send_time")
        rest = payload.replace("setdur_", "", 1)
        gk = "win_ios" if rest.startswith("win_ios_") else ("aurix_ios" if rest.startswith("aurix_ios_") else rest.split("_")[0])
        user_states[ADMIN_ID] = {"type": "waiting_plan_new_duration", "group_key": gk, "plan_id": rest[len(gk) + 1:]}
        replace_ui_message(call.message.chat.id, "Time", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())

def send_receipt_preview(chat_id, target):
    is_ios = target == "buyer_ios"
    preview_txt, p_bind, p_ents = render_receipt_target_caption(
        target=target,
        order_id_str="ORD-2501",
        amount=250 if is_ios else 25,
        platform_str="ios" if is_ios else "android",
        plan_str="IOS · 1 Day" if is_ios else "ANDROID · 5 Hour",
        buyer_name="Sample Buyer",
        buyer_username="buyer_demo",
        user_id=123456789,
        license_key="R2F-IOS-KEY-250" if is_ios else "R2F-AND-KEY-25",
        utr="SS_APPROVED",
        status_text="DELIVERED INSTANTLY ✅",
    )
    prefix = f"PREVIEW ({target.upper()} — BOLD):\n\n"
    prefix_units = len(prefix.encode("utf-16-le")) // 2
    send_formatted_with_custom_emojis(
        chat_id,
        f"{prefix}{preview_txt}",
        emoji_bindings=p_bind,
        extra_entities=[
            types.MessageEntity(
                type=e.type,
                offset=e.offset + prefix_units,
                length=e.length,
                custom_emoji_id=e.custom_emoji_id,
            )
            for e in p_ents
        ],
    )

def send_receipt_editor_panel(chat_id):
    user_states[ADMIN_ID] = {"type": "receipt_editor_home"}
    tpls = get_receipt_templates(force_refresh=True)
    lines = [
        "Receipt Card Editor (Android Buyer / iOS Buyer / Admin)\n",
        "Vars: {plan} {platform} {amount} {upi_id} {utr} {ref_tail} {license_key} {order_id} {buyer_name} {buyer_handle} {user_id} {time} {status}\n",
        "Quote: Telegram Quote (blockquote) + custom emojis supported.\n",
    ]
    for key, title in [("buyer", "Android Buyer"), ("buyer_ios", "iOS Buyer"), ("admin", "Admin")]:
        c = tpls[key]
        lines.append(f"• {title} — Btn: {c['btn_text']} | Emoji: {'Set' if c.get('btn_custom_emoji_id') else 'None'}")

    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.row(
        types.InlineKeyboardButton("Android Text", callback_data="rcpt_edit_txt_buyer"),
        types.InlineKeyboardButton("Android Btn", callback_data="rcpt_edit_btn_buyer"),
    )
    markup.row(
        types.InlineKeyboardButton("iOS Text", callback_data="rcpt_edit_txt_buyer_ios"),
        types.InlineKeyboardButton("iOS Btn", callback_data="rcpt_edit_btn_buyer_ios"),
    )
    markup.row(
        types.InlineKeyboardButton("Admin Text", callback_data="rcpt_edit_txt_admin"),
        types.InlineKeyboardButton("Admin Btn", callback_data="rcpt_edit_btn_admin"),
    )
    markup.row(
        types.InlineKeyboardButton("Preview Android", callback_data="rcpt_prev_buyer"),
        types.InlineKeyboardButton("Preview iOS", callback_data="rcpt_prev_buyer_ios"),
        types.InlineKeyboardButton("Preview Admin", callback_data="rcpt_prev_admin"),
    )
    markup.add(types.InlineKeyboardButton("Reset All Receipts", callback_data="rcpt_reset_all"))
    markup.add(types.InlineKeyboardButton("💎 Payment Screenshot Caption", callback_data="rcpt_edit_payment_ss"))
    approval_cfg = get_admin_approval_button_config()
    markup.add(types.InlineKeyboardButton("🛡️ Approve / Reject Buttons", callback_data="rcpt_edit_approval_btns"))
    markup.add(types.InlineKeyboardButton("🔐 Generate Key Message", callback_data="rcpt_edit_generated_keys"))
    lines.append(f"\nApproval Buttons — {approval_cfg['approve']}  |  {approval_cfg['reject']}")
    markup.add(build_inline_button(feat_plain_button_text("back") or "Back", callback_data="editfeat_back_list", feat_key="back"))
    replace_ui_message(chat_id, "\n".join(lines), reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("rcpt_"))
def handle_receipt_editor_callback(call):
    if call.from_user.id != ADMIN_ID:
        toast_ok(call, "toast_admin_only")
        return
    data = call.data
    if data == "rcpt_edit_approval_btns":
        cfg = get_admin_approval_button_config()
        user_states[ADMIN_ID] = {"type": "waiting_approval_button_labels"}
        replace_ui_message(
            call.message.chat.id,
            "🛡️ APPROVE / REJECT BUTTON EDITOR\n\n"
            "Send exactly two lines:\n"
            "Line 1 = Approve button text\nLine 2 = Reject button text\n\n"
            f"Current: {cfg['approve']}\n{cfg['reject']}\n\n"
            "Example:\n✅ PAYMENT VERIFIED\n❌ PAYMENT REJECTED\n\n"
            "Button labels are editable text. The key-generation message supports premium custom emojis and quote formatting.",
            reply_markup=get_back_reply_keyboard(),
        )
        return
    if data == "rcpt_edit_generated_keys":
        cfg = get_generated_keys_template_config()
        preview, preview_ents = render_template_and_entities(
            cfg["template"], token_map=cfg.get("token_map") or [],
            context_vars={"platform": "Android", "plan": "5 Hour", "quantity": "2",
                          "stock": "18", "keys": "R2F-XXXX-1111\nR2F-XXXX-2222"},
            quote_spans=cfg.get("quote_spans") or [],
        )
        user_states[ADMIN_ID] = {"type": "waiting_generated_keys_template"}
        replace_ui_message(
            call.message.chat.id,
            "🔐 GENERATE KEY MESSAGE EDITOR\n\n"
            "Vars: {platform} {plan} {quantity} {stock} {keys}\n"
            "{keys} will be replaced by the generated keys.\n"
            "Telegram premium custom emojis and quote formatting are supported.\n\n"
            f"Preview:\n{preview}\n\nSend the new message template:",
            extra_entities=preview_ents, reply_markup=get_back_reply_keyboard(),
        )
        return
    if data == "rcpt_edit_payment_ss":
        cfg = get_admin_ss_caption_config()
        preview, preview_ents = render_template_and_entities(
            cfg["template"], token_map=cfg.get("token_map") or [],
            context_vars={"gateway_order_id": "R2F-2501", "order_id": "2501", "buyer_name": "Sample Buyer",
                          "buyer_handle": "@buyer_demo", "user_id": "123456789", "platform": "ANDROID",
                          "plan": "5 Hour", "amount": "25", "upi_id": UPI_ID, "time": format_ist_timestamp()},
            quote_spans=cfg.get("quote_spans") or [],
        )
        user_states[ADMIN_ID] = {"type": "waiting_admin_ss_caption"}
        replace_ui_message(call.message.chat.id,
            "💎 PAYMENT SCREENSHOT CAPTION EDITOR\n\n"
            "Vars: {gateway_order_id} {order_id} {buyer_name} {buyer_handle} {user_id} {platform} {plan} {amount} {upi_id} {time}\n"
            "Send your new caption. Telegram premium custom emojis and quote formatting are supported.\n\n"
            f"Preview:\n{preview}", extra_entities=preview_ents, reply_markup=get_back_reply_keyboard())
        return
    if data == "rcpt_reset_all":
        reset_receipt_templates()
        toast_ok(call, "toast_all_reset")
        send_receipt_editor_panel(call.message.chat.id)
        return
    if data.startswith("rcpt_prev_"):
        target = data.replace("rcpt_prev_", "", 1)
        toast_ok(call, "toast_edit_opened")
        send_receipt_preview(call.message.chat.id, target)
        return
    if data.startswith("rcpt_edit_txt_"):
        target = data.replace("rcpt_edit_txt_", "", 1)
        cur = _strip_ce_markers_for_editor(get_receipt_templates()[target]["template"])
        user_states[ADMIN_ID] = {"type": "waiting_rcpt_template", "target": target}
        replace_ui_message(
            call.message.chat.id,
            f"Send custom paragraph + Telegram Quote + custom emojis for {target.upper()}:\n\n{cur}",
            reply_markup=get_back_reply_keyboard(),
        )
        return
    if data.startswith("rcpt_edit_btn_"):
        target = data.replace("rcpt_edit_btn_", "", 1)
        cur_btn = get_receipt_templates()[target]["btn_text"]
        user_states[ADMIN_ID] = {"type": "waiting_rcpt_btn", "target": target}
        replace_ui_message(
            call.message.chat.id,
            f"Send custom button text (or custom emoji) for {target.upper()} (current: {cur_btn}):",
            reply_markup=get_back_reply_keyboard(),
        )

def get_feature_category(fkey):
    return "Toast" if fkey.startswith("toast_") else FEATURE_CATEGORIES.get(fkey, "Other")

def get_visible_feature_keys():
    feats = get_features()
    ordered = [k for k in FEATURE_EDITOR_GRID_KEYS if k in feats and k not in FEATURE_EDITOR_HIDE_KEYS]
    extras = [k for k in feats.keys() if k not in FEATURE_EDITOR_GRID_KEYS and k not in FEATURE_EDITOR_HIDE_KEYS and not k.startswith("toast_")]
    return ordered + extras

def send_feature_edit_panel(chat_id, fkey, anchor_msg_id=None):
    if fkey not in DEFAULT_FEATURES or fkey in FEATURE_EDITOR_HIDE_KEYS:
        return
    if fkey == "receipt_card":
        send_receipt_editor_panel(chat_id)
        return
    user_states[ADMIN_ID] = {"type": "waiting_feat_custom_emoji_id", "feat_key": fkey}
    related_keys = [rk for rk in RELATED_FEATURE_GROUPS.get(fkey, []) if rk not in FEATURE_EDITOR_HIDE_KEYS]
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(
        types.InlineKeyboardButton("Edit Text & Emojis", callback_data=f"editfeat_mode_name_{fkey}"),
        types.InlineKeyboardButton("Clear Emoji", callback_data=f"editfeat_clear_ceid_{fkey}"),
    )
    if fkey == "welcome_msg":
        markup.add(types.InlineKeyboardButton("Edit Welcome Message", callback_data=f"editfeat_mode_name_{fkey}"))
        markup.add(types.InlineKeyboardButton("Reset Welcome", callback_data="editfeat_reset_welcome"))
    for i in range(0, len(related_keys), 2):
        pair = related_keys[i:i + 2]
        markup.row(*[build_inline_button(feat_plain_button_text(rk) or rk, callback_data=f"editfeat_mode_ceid_{rk}", feat_key=rk) for rk in pair])
    markup.add(build_inline_button(feat_plain_button_text("back") or "Back", callback_data="editfeat_back_list", feat_key="back"))
    rendered_curr, curr_ents = _render_feature_raw(fkey, user_name="User" if fkey in ("welcome_msg", "purchase_header") else None, show_ce_ids=False)
    header_prefix = f"{feat_text('feature_editor')}\n├ Key: `{fkey}`\n├ Text: "
    prefix_units = len(header_prefix.encode("utf-16-le")) // 2
    shifted_ents = [
        types.MessageEntity(
            type=e.type,
            offset=e.offset + prefix_units,
            length=e.length,
            custom_emoji_id=e.custom_emoji_id,
        )
        for e in curr_ents
    ]
    replace_ui_message(
        chat_id,
        f"{header_prefix}{rendered_curr}",
        extra_entities=shifted_ents,
        parse_mode="Markdown",
        reply_markup=markup,
    )

def send_feature_editor_list(chat_id):
    user_states[ADMIN_ID] = {"type": "feature_editor"}
    feats = get_features(force_refresh=True)
    ordered_keys = get_visible_feature_keys()
    markup = types.InlineKeyboardMarkup(row_width=2)
    for i in range(0, len(ordered_keys), 2):
        pair = ordered_keys[i:i + 2]
        row_btns = []
        for k in pair:
            cat_tag = get_feature_category(k)[0]
            btn_lbl = f"[{cat_tag}] {feat_plain_button_text(k) or k}"
            if len(btn_lbl) > 36:
                btn_lbl = btn_lbl[:33] + "..."
            row_btns.append(build_inline_button(btn_lbl, callback_data=f"editfeat_{k}", feat_key=k))
        markup.row(*row_btns)
    markup.add(types.InlineKeyboardButton("Reset All", callback_data="editfeat_reset_all"))
    lines = [f"{feat_text('feature_editor')}\n"]
    for k in ["welcome_msg", "back", "purchase_header", "how_to_buy", "purchase", "order_cancel", "receipt_card", "admin_ss_footer", "buyer_after_ss_msg", "android", "ios", "win_ios", "aurix_ios"]:
        if k in feats:
            lines.append(f"• `{k}`: {feat_label(k)}")
    replace_ui_message(chat_id, "\n".join(lines), parse_mode="Markdown", reply_markup=markup)

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "feature_editor")
def sa_feature_editor_handler(message):
    send_feature_editor_list(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("editfeat_"))
def handle_edit_feature_callback(call):
    if call.from_user.id != ADMIN_ID:
        toast_ok(call, "toast_admin_only")
        return
    payload = call.data.replace("editfeat_", "", 1)
    if payload == "back_list":
        toast_ok(call, "toast_editor_list")
        send_feature_editor_list(call.message.chat.id)
        return
    if payload == "reset_welcome":
        reset_single_feature("welcome_msg")
        toast_ok(call, "toast_reset_sent")
        send_feature_edit_panel(call.message.chat.id, "welcome_msg")
        return
    if payload == "reset_all":
        reset_all_features(force=True)
        reset_receipt_templates()
        toast_ok(call, "toast_all_reset")
        send_feature_editor_list(call.message.chat.id)
        return
    if payload.startswith("mode_name_"):
        fkey = payload.replace("mode_name_", "", 1)
        user_states[ADMIN_ID] = {"type": "waiting_feat_new_name", "feat_key": fkey}
        replace_ui_message(call.message.chat.id, f"Send text / Telegram Quote / emojis for `{fkey}`", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        return
    if payload.startswith("mode_ceid_"):
        fkey = payload.replace("mode_ceid_", "", 1)
        user_states[ADMIN_ID] = {"type": "waiting_feat_custom_emoji_id", "feat_key": fkey}
        replace_ui_message(call.message.chat.id, f"Emoji for `{fkey}`", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        return
    if payload.startswith("clear_ceid_"):
        fkey = payload.replace("clear_ceid_", "", 1)
        update_feature_config(fkey, clear_custom_emoji=True)
        toast_ok(call, "toast_emoji_cleared")
        send_feature_edit_panel(call.message.chat.id, fkey)
        return
    send_feature_edit_panel(call.message.chat.id, payload)

# ============================================================
# ADMIN STATE INPUT
# ============================================================
@bot.message_handler(
    func=lambda message:
        message.from_user.id == ADMIN_ID
        and message.from_user.id in user_states
        and user_states[message.from_user.id].get("type") not in ["home", "super_admin", "qr_manager", "loader_manager", "feature_editor", "receipt_editor_home", "plan_editor", "gen_key_menu"],
    content_types=["text", "document", "photo", "video", "audio", "voice", "animation"],
)
def handle_admin_state_input(message):
    user_id = message.from_user.id
    state = user_states[user_id]
    action_type = state["type"]
    text = (message.text or "").strip()

    if find_feature_key_by_button_text(text) == "back":
        handle_platform_back(message)
        return

    if action_type == "waiting_approval_button_labels":
        raw_lines = [line.strip() for line in (message.text or message.caption or "").splitlines() if line.strip()]
        if len(raw_lines) != 2:
            replace_ui_message(message.chat.id, "Please send exactly two non-empty lines: first Approve, second Reject.", reply_markup=get_back_reply_keyboard())
            return
        save_admin_approval_button_config(raw_lines[0], raw_lines[1])
        send_receipt_editor_panel(message.chat.id)
        return

    if action_type == "waiting_generated_keys_template":
        tmpl_str, t_map, q_spans = build_template_from_message_with_tokens(message)
        if not tmpl_str.strip():
            replace_ui_message(message.chat.id, "Message template cannot be empty. Send it again.", reply_markup=get_back_reply_keyboard())
            return
        save_generated_keys_template(tmpl_str, token_map=t_map, quote_spans=q_spans)
        send_receipt_editor_panel(message.chat.id)
        return

    if action_type == "waiting_admin_ss_caption":
        tmpl_str, t_map, q_spans = build_template_from_message_with_tokens(message)
        if not tmpl_str.strip():
            replace_ui_message(message.chat.id, "Caption cannot be empty. Send the caption again.", reply_markup=get_back_reply_keyboard())
            return
        save_admin_ss_caption_template(tmpl_str, token_map=t_map, quote_spans=q_spans)
        send_receipt_editor_panel(message.chat.id)
        return

    if action_type == "waiting_rcpt_template":
        target = state["target"]
        tmpl_str, t_map, q_spans = build_template_from_message_with_tokens(message)
        update_receipt_template(target, template=tmpl_str, token_map=t_map, quote_spans=q_spans)
        send_receipt_preview(message.chat.id, target)
        send_receipt_editor_panel(message.chat.id)
        return

    if action_type == "waiting_rcpt_btn":
        target = state["target"]
        extracted = extract_custom_emoji_ids_from_message(message)
        ceid = extracted[0][1] if extracted else None
        clean_label = re.sub(r"__CE_\d+_[^_]+__|__R2FCE_\d+_[^_]+__", "", text).strip() or None
        update_receipt_template(target, btn_text=clean_label, btn_custom_emoji_id=ceid)
        send_receipt_editor_panel(message.chat.id)
        return

    if action_type == "waiting_gen_key_count":
        digits = re.sub(r"[^\d]", "", text)
        if not digits or int(digits) <= 0:
            replace_ui_message(message.chat.id, "Invalid Number", parse_mode="Markdown")
            return
        cnt = min(int(digits), 50)
        plat, dur = state["platform"], state["duration"]
        user_states[ADMIN_ID] = {"type": "home"}
        claimed_keys, remaining_stock = claim_keys_from_stock(plat, dur, cnt, assigned_to=ADMIN_ID)
        if not claimed_keys:
            replace_ui_message(message.chat.id, f"Out Of Stock — Available: `{remaining_stock}`", parse_mode="Markdown", reply_markup=get_main_menu_keyboard(ADMIN_ID))
            return
        keys_markup = types.InlineKeyboardMarkup(row_width=1)
        for k in claimed_keys:
            keys_markup.add(build_copy_key_button(k, platform_str=plat))
        replace_ui_message(
            message.chat.id,
            "<b>✅ License Keys Generated</b>\n\n"
            f"<b>Platform:</b> {plat.title()}\n"
            f"<b>Plan:</b> {dur}\n"
            f"<b>Quantity:</b> {len(claimed_keys)}\n"
            f"<b>Available Stock:</b> {remaining_stock}\n\n"
            + "\n".join(f"<code>{k}</code>" for k in claimed_keys)
            + "\n\n<i>Keep your license keys private and share them only with the intended customer.</i>",
            parse_mode="HTML", reply_markup=keys_markup
        )
        return

    if action_type == "waiting_plan_new_price":
        digits = re.sub(r"[^\d]", "", text)
        if digits and int(digits) > 0:
            update_plan_config(state["group_key"], state["plan_id"], amount=int(digits))
        send_plan_group_panel(message.chat.id, state["group_key"])
        return

    if action_type == "waiting_plan_new_duration":
        if text:
            update_plan_config(state["group_key"], state["plan_id"], duration=" ".join(text.split()))
        send_plan_group_panel(message.chat.id, state["group_key"])
        return

    if action_type == "waiting_feat_new_name":
        fkey = state["feat_key"]
        tmpl_str, t_map, q_spans = build_template_from_message_with_tokens(message)
        update_feature_config(
            fkey,
            label=tmpl_str,
            emoji=t_map[0][1] if t_map else "",
            custom_emoji_id=t_map[0][2] if t_map else None,
            token_map=t_map,
            quote_spans=q_spans,
        )
        user_states[ADMIN_ID] = {"type": "feature_editor"}
        send_feature_edit_panel(message.chat.id, fkey)
        return

    if action_type in ["waiting_feat_custom_emoji_id", "waiting_feat_new_emoji"]:
        fkey = state["feat_key"]
        extracted = extract_custom_emoji_ids_from_message(message)
        if extracted:
            emo_char, ceid = extracted[0]
            update_feature_config(fkey, emoji=emo_char, custom_emoji_id=ceid, token_map=[(f"__CE_0_{ceid}__", emo_char, ceid)])
        elif text.isdigit():
            update_feature_config(fkey, custom_emoji_id=text)
        elif text:
            update_feature_config(fkey, emoji=text, custom_emoji_id=None, token_map=[])
        user_states[ADMIN_ID] = {"type": "feature_editor"}
        replace_ui_message(message.chat.id, f"Saved `{fkey}`", reply_markup=get_super_admin_reply_keyboard())
        return

    if action_type == "waiting_qr_text_input":
        tmpl_with_tokens, token_map, quote_spans = build_template_from_message_with_tokens(message)
        if not tmpl_with_tokens.strip():
            replace_ui_message(message.chat.id, "QR caption cannot be empty. Please send the text again.", reply_markup=get_back_reply_keyboard())
            return
        set_qr_text_and_emojis(tmpl_with_tokens, token_map=token_map, quote_spans=quote_spans)
        user_states[ADMIN_ID] = {"type": "qr_manager"}
        qcfg = get_qr_config()
        saved_preview, saved_entities = render_template_and_entities(
            qcfg["text_template"], token_map=qcfg.get("token_map") or [],
            context_vars={
                "amount": "25.00", "platform": "Android", "plan": "5 Hour",
                "upi_id": UPI_ID, "upi_name": UPI_NAME, "owner": OWNER_USERNAME,
                "order_id": "SAMPLE-ORDER",
            },
            quote_spans=qcfg.get("quote_spans") or [],
        )
        replace_ui_message(
            message.chat.id,
            saved_preview or "QR caption saved successfully.",
            extra_entities=saved_entities,
            reply_markup=get_qr_manager_reply_keyboard(),
        )
        return
    if action_type == "waiting_qr_expiry_input":
        tmpl_with_tokens, token_map, quote_spans = build_template_from_message_with_tokens(message)
        if not tmpl_with_tokens.strip():
            replace_ui_message(message.chat.id, "Expiry message cannot be empty. Send the message again.", reply_markup=get_back_reply_keyboard())
            return
        set_qr_expiry_message(tmpl_with_tokens, token_map=token_map, quote_spans=quote_spans)
        user_states[ADMIN_ID] = {"type": "qr_manager"}
        replace_ui_message(message.chat.id, "QR expiry message saved successfully.", reply_markup=get_qr_manager_reply_keyboard())
        return

    if action_type == "waiting_loader_action_platform":
        sub_action = state["sub_action"]
        plat_fkey = find_feature_key_by_button_text(text)
        if plat_fkey in ["android", "ios"]:
            durs = get_android_durations() if plat_fkey == "android" else get_ios_durations()
            if sub_action == "upload_setup_link":
                user_states[ADMIN_ID] = {"type": "waiting_setup_link_input", "platform": plat_fkey}
                replace_ui_message(message.chat.id, feat_text("upload_link"), parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
            elif sub_action == "add_key":
                user_states[ADMIN_ID] = {"type": "waiting_select_key_dur", "platform": plat_fkey}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in durs:
                    markup.add(build_inline_button(d, callback_data=f"admindur_{plat_fkey}_{d.replace(' ', '_')}"))
                replace_ui_message(message.chat.id, feat_text("add_key"), parse_mode="Markdown", reply_markup=markup)
            elif sub_action == "delete_key":
                user_states[ADMIN_ID] = {"type": "delete_menu_choice", "platform": plat_fkey}
                replace_ui_message(message.chat.id, feat_text("delete_key"), parse_mode="Markdown", reply_markup=get_delete_options_reply_keyboard())
            elif sub_action == "stock":
                user_states[ADMIN_ID] = {"type": "view_stock_select_dur", "platform": plat_fkey}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in durs:
                    markup.add(build_inline_button(d, callback_data=f"admstock_{plat_fkey}_{d.replace(' ', '_')}"))
                replace_ui_message(message.chat.id, feat_text("stock_mgr"), parse_mode="Markdown", reply_markup=markup)
        return

    if action_type == "waiting_setup_link_input":
        platform = state.get("platform", "android")
        final_url = normalize_url(text)
        loaders_collection.update_one({"loader_key": f"setup_link_{platform}"}, {"$set": {"setup_link": final_url}}, upsert=True)
        user_states[ADMIN_ID] = {"type": "loader_manager"}
        replace_ui_message(message.chat.id, f"`{final_url}`", parse_mode="Markdown", reply_markup=get_unified_loader_manager_keyboard())
        return

    if action_type == "delete_menu_choice":
        platform = state["platform"]
        del_act = find_feature_key_by_button_text(text)
        if del_act == "del_single":
            user_states[ADMIN_ID] = {"type": "waiting_delete_single_key", "platform": platform}
            replace_ui_message(message.chat.id, feat_text("del_single"), parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        elif del_act == "del_all":
            user_states[ADMIN_ID] = {"type": "waiting_delete_all_select_dur", "platform": platform}
            durations = get_android_durations() if platform == "android" else get_ios_durations()
            replace_ui_message(message.chat.id, feat_text("del_all"), parse_mode="Markdown", reply_markup=get_durations_reply_keyboard(durations))
        elif del_act == "del_platform":
            res = keys_collection.delete_many({"platform": platform})
            replace_ui_message(message.chat.id, f"Deleted `{res.deleted_count}`", parse_mode="Markdown")
        return

    if action_type == "waiting_delete_single_key":
        res = keys_collection.delete_one({"platform": state["platform"], "license_key": text})
        replace_ui_message(message.chat.id, "Deleted" if res.deleted_count > 0 else "Not Found", parse_mode="Markdown")
        return

    if action_type == "waiting_delete_all_select_dur":
        res = keys_collection.delete_many({"platform": state["platform"], "duration": text})
        replace_ui_message(message.chat.id, f"Deleted `{res.deleted_count}`", parse_mode="Markdown")
        return

    if action_type == "waiting_key_method":
        add_act = find_feature_key_by_button_text(text)
        if add_act == "add_single":
            user_states[ADMIN_ID] = {**state, "type": "waiting_single_key"}
            replace_ui_message(message.chat.id, feat_text("add_single"), parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        elif add_act == "add_bulk":
            user_states[ADMIN_ID] = {**state, "type": "waiting_bulk_keys"}
            replace_ui_message(message.chat.id, feat_text("add_bulk"), parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        return

    if action_type == "waiting_broadcast_message":
        users = list(users_collection.find({}, {"user_id": 1}))
        sent_count, fail_count = 0, 0
        for u in users:
            uid = u["user_id"]
            if uid == ADMIN_ID or is_blocked(uid):
                continue
            try:
                bot.copy_message(chat_id=uid, from_chat_id=message.chat.id, message_id=message.id)
                sent_count += 1
            except Exception:
                fail_count += 1
        replace_ui_message(message.chat.id, f"Sent: {sent_count} | Failed: {fail_count}", parse_mode="Markdown")
        return

    if action_type == "waiting_custom_qr_amount":
        digits = re.sub(r"[^\d]", "", text or "")
        amount = int(digits) if digits else 0
        if amount <= 0:
            replace_ui_message(message.chat.id, "Enter a valid amount.", reply_markup=get_back_reply_keyboard())
            return
        order_ref = f"QR-{int(time.time())}"
        qr_card = build_styled_qr_card("CUSTOM", f"₹{amount}", amount, order_ref=order_ref, upi_id=UPI_ID)
        cap = (
            f"Custom UPI QR\n"
            f"UPI ID: {UPI_ID}\n"
            f"Amount: ₹{amount}\n"
            f"Order ID: {order_ref}\n\n"
            f"{PAYMENT_SCREENSHOT_PROMPT}"
        )
        if isinstance(qr_card, io.BytesIO):
            send_photo_with_custom_emojis(message.chat.id, photo=qr_card, caption=cap)
        else:
            send_formatted_with_custom_emojis(message.chat.id, cap)
        user_states[ADMIN_ID] = {"type": "qr_manager"}
        return

    if text.startswith("/"):
        user_states[user_id] = {"type": "home"}
        return

    if action_type == "waiting_single_key":
        duration = state["duration"]
        platform = state.get("platform", "android")
        try:
            new_id = get_next_id("keys")
            keys_collection.insert_one({"id": new_id, "platform": platform, "duration": duration, "license_key": text, "status": "unused", "assigned_to": None})
            replace_ui_message(message.chat.id, feat_text("add_single"), parse_mode="Markdown")
            flush_queued_orders_for_stock(platform, duration, admin_chat_id=message.chat.id)
        except DuplicateKeyError:
            replace_ui_message(message.chat.id, "Duplicate Key", parse_mode="Markdown")
        except Exception:
            replace_ui_message(message.chat.id, "Save Failed", parse_mode="Markdown")
        return

    if action_type == "waiting_bulk_keys":
        duration = state["duration"]
        platform = state.get("platform", "android")
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        if not lines:
            replace_ui_message(message.chat.id, "Empty List", parse_mode="Markdown")
            return
        added_count, duplicate_count = 0, 0
        for key in lines:
            try:
                if keys_collection.find_one({"platform": platform, "license_key": key}, {"_id": 1}):
                    duplicate_count += 1
                    continue
                new_id = get_next_id("keys")
                keys_collection.insert_one({"id": new_id, "platform": platform, "duration": duration, "license_key": key, "status": "unused", "assigned_to": None})
                added_count += 1
            except DuplicateKeyError:
                duplicate_count += 1
        replace_ui_message(message.chat.id, f"Added: `{added_count}` | Skipped: `{duplicate_count}`", parse_mode="Markdown")
        if added_count > 0:
            flush_queued_orders_for_stock(platform, duration, admin_chat_id=message.chat.id)
        return

# ============================================================
# INLINE CALLBACKS FOR ADMIN DURATION & STOCK
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("admindur_"))
def handle_admin_duration_inline(call):
    if call.from_user.id != ADMIN_ID:
        toast_ok(call, "toast_admin_only")
        return
    parts = call.data.split("_")
    platform = parts[1]
    duration = "_".join(parts[2:]).replace("_", " ")
    user_states[ADMIN_ID] = {"type": "waiting_key_method", "platform": platform, "duration": duration}
    replace_ui_message(call.message.chat.id, f"{feat_text('add_key')}\n{duration}", parse_mode="Markdown", reply_markup=get_key_method_reply_keyboard())

@bot.callback_query_handler(func=lambda call: call.data.startswith("admstock_"))
def handle_admin_stock_inline(call):
    if call.from_user.id != ADMIN_ID:
        toast_ok(call, "toast_admin_only")
        return
    parts = call.data.split("_")
    platform = parts[1]
    dur = "_".join(parts[2:]).replace("_", " ")
    unused_keys = list(keys_collection.find({"platform": platform, "duration": dur, "status": "unused"}, {"license_key": 1}))
    if not unused_keys:
        toast_ok(call, "toast_no_stock")
        replace_ui_message(call.message.chat.id, "No Stock", parse_mode="Markdown")
        return
    keys_str = "\n".join(f"{idx}. `{k['license_key']}`" for idx, k in enumerate(unused_keys[:30], 1))
    send_formatted_with_custom_emojis(call.message.chat.id, f"{feat_text('stock_mgr')} ({len(unused_keys)})\n\n{keys_str}", parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data in ("set_language_hi", "set_language_en"))
def handle_language_choice(call):
    language = "hi" if call.data.endswith("_hi") else "en"
    set_user_language(call.from_user.id, language)
    try:
        bot.answer_callback_query(call.id)
    except Exception:
        pass
    replace_ui_message(
        call.message.chat.id,
        lang_text(call.from_user.id, "language_saved"),
        reply_markup=get_main_menu_keyboard(call.from_user.id),
    )

# ============================================================
# MAIN REPLY MENU HANDLER
# ============================================================
@bot.message_handler(
    func=lambda message: find_feature_key_by_button_text(message.text) in ["purchase", "my_keys", "how_to_buy", "setup", "language", "support"]
)
def handle_main_reply_menu(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return
    action = find_feature_key_by_button_text(message.text)

    if action == "purchase":
        user_states[user_id] = {"type": "purchase_platform"}
        replace_feature_ui_message(message.chat.id, "purchase_header", user_name=get_raw_user_name(message.from_user), reply_markup=get_purchase_platform_keyboard())
    elif action == "my_keys":
        keys = list(keys_collection.find({"status": "used", "assigned_to": user_id}))
        if not keys:
            replace_ui_message(message.chat.id, "No Keys", parse_mode="Markdown")
            return
        for k in keys:
            mk = types.InlineKeyboardMarkup(row_width=1)
            mk.add(build_copy_key_button(k["license_key"], platform_str=k.get("platform", "android")))
            send_formatted_with_custom_emojis(message.chat.id, f"`{k['license_key']}` ({k.get('duration')})", reply_markup=mk, parse_mode="Markdown", mono_key=k["license_key"])
    elif action == "how_to_buy":
        replace_ui_message(
            message.chat.id,
            get_how_to_buy_text(user_id),
            reply_markup=get_how_to_buy_keyboard(user_id),
        )
    elif action == "setup":
        replace_ui_message(message.chat.id, feat_text("setup"), reply_markup=get_setup_platform_keyboard(), parse_mode="Markdown")
    elif action == "language":
        user_states[user_id] = {"type": "language_select"}
        replace_ui_message(message.chat.id, lang_text(user_id, "choose_language"), parse_mode="HTML", reply_markup=get_language_keyboard(user_id))
    elif action == "support":
        user_states[user_id] = {"type": "support"}
        replace_ui_message(
            message.chat.id,
            lang_text(user_id, "care_message"),
            reply_markup=get_support_reply_keyboard(user_id),
        )

# ============================================================
# IOS PLANS CALLBACK
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("ios_plan_"))
def handle_ios_plan_selection(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        toast_ok(call, "toast_blocked_user")
        return
    loader_key = call.data.replace("ios_plan_", "")
    ios_map = get_ios_loader_plans_map()
    if loader_key not in ios_map:
        return
    loader_title, plans = ios_map[loader_key]
    markup = types.InlineKeyboardMarkup(row_width=1)
    for _, duration, amount in plans:
        stock_count = keys_collection.count_documents({"platform": "ios", "duration": duration, "status": "unused"})
        stock_tag = f"Stock: {stock_count}" if stock_count > 0 else "Out Of Stock"
        btn_text = format_feature_template("plan_btn_ios", loader=loader_title, duration=duration, amount=amount, stock=stock_tag)
        markup.add(build_inline_button(btn_text, callback_data=f"plan_ios_{loader_key}_{duration.replace(' ', '_')}_{amount}"))
    markup.add(build_inline_button(feat_plain_button_text("back"), callback_data="shop_back_platform", feat_key="back"))
    replace_ui_message(call.message.chat.id, loader_title, reply_markup=markup, parse_mode="Markdown")

# ============================================================
# HANDLE PLAN -> CREATE ORDER -> LOCAL QR CARD + INLINE CANCEL
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("plan_"))
def handle_plan(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        toast_ok(call, "toast_blocked_user")
        return
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass

    parts = call.data.split("_")
    platform = parts[1]
    amount = int(parts[-1])

    if platform == "ios" and len(parts) >= 5 and parts[2] in ["win", "aurix"]:
        lkey = f"{parts[2]}_ios"
        duration = "_".join(parts[4:-1]).replace("_", " ")
        platform_label = feat_label(lkey) or lkey.upper()
    else:
        duration = "_".join(parts[2:-1]).replace("_", " ")
        platform_label = feat_label("android") or "Android"

    toast_ok(call, "toast_qr_ready")
    start_plan_checkout(
        chat_id=call.message.chat.id,
        user_obj=call.from_user,
        platform=platform,
        duration=duration,
        amount=amount,
        platform_label=platform_label,
    )

# ============================================================
# COPY KEY FALLBACK, SCREENSHOT CATCH-ALL & ADMIN REPLY
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("copykey_"))
def handle_copy_key_fallback(call):
    license_key = call.data.replace("copykey_", "", 1)
    toast_ok(call, "toast_key_copied")
    try:
        bot.send_message(call.message.chat.id, f"`{license_key}`", parse_mode="Markdown")
    except Exception:
        pass

@bot.message_handler(
    func=lambda message: message.from_user.id != ADMIN_ID and not is_order_cancel_text(message.text),
    content_types=["text", "photo", "document", "video", "audio", "voice"],
)
def forward_user_messages_to_admin_catchall(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return

    if _is_payment_screenshot_message(message):
        pending_order = orders_collection.find_one(
            {
                "user_id": user_id,
                "status": {"$in": ["pending", "awaiting_approval"]},
            },
            sort=[("id", -1)],
        )
        if pending_order and _send_screenshot_to_admin_for_approval(message, pending_order):
            return
        # No eligible first-proof submission: forward as a normal message, without Yes/No buttons.

    forward_message_to_admin(message)

@bot.message_handler(
    func=lambda message: message.from_user.id == ADMIN_ID and message.reply_to_message is not None,
    content_types=["text", "photo", "document", "video", "audio", "voice"],
)
def handle_admin_reply(message):
    target_user_id = admin_reply_map.get(message.reply_to_message.message_id)
    if not target_user_id:
        return
    try:
        bot.copy_message(chat_id=target_user_id, from_chat_id=message.chat.id, message_id=message.id)
    except Exception:
        replace_ui_message(message.chat.id, "Send Failed", parse_mode="Markdown")

# ============================================================
# BOT COMMANDS & FLASK SERVER
# ============================================================
def set_bot_commands():
    try:
        bot.set_my_commands([types.BotCommand("start", "Start bot / Main menu")])
        bot.set_my_commands(
            [
                types.BotCommand("start", "Start bot / Main menu"),
                types.BotCommand("block", "Block user by ID"),
                types.BotCommand("unblock", "Unblock user by ID"),
                types.BotCommand("deliver", "Deliver key to queued order"),
            ],
            scope=types.BotCommandScopeChat(ADMIN_ID),
        )
    except Exception as e:
        print(f"SET COMMANDS ERROR: {e}")

app = Flask(__name__)

@app.route("/")
def home():
    return "BOT IS ACTIVE AND RUNNING SMOOTHLY WITH MONGODB!"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    try:
        bot.remove_webhook()
        bot.delete_webhook(drop_pending_updates=True)
        set_bot_commands()
    except Exception as e:
        print(f"WEBHOOK CLEANUP ERROR: {e}")
    print("BOT IS RUNNING WITH FLASK + MONGODB ON RENDER...")
    bot.infinity_polling(timeout=25, long_polling_timeout=25, skip_pending=True)

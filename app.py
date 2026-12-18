import io
import os
import re
import threading
import time
import urllib.parse

from flask import Flask
import requests
import telebot
from telebot import types
from pymongo import MongoClient, ASCENDING
from pymongo.errors import DuplicateKeyError

try:
    import qrcode
    HAS_QRCODE = True
except Exception:
    HAS_QRCODE = False

try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PIL = True
except Exception:
    HAS_PIL = False

# ============================================================
# CONFIGURATION
# ============================================================
TOKEN = os.environ.get("BOT_TOKEN")
MONGODB_URI = os.environ.get("MONGODB_URI")

FAMGATEWAY_BASE_URL = "https://famgateway.in"
FAM_API_KEY = os.environ.get("FAM_API_KEY", "fam_fdf8444654f7647b1a1b24202c978267d3ce655c").strip()

if not TOKEN:
    raise ValueError("BOT_TOKEN ENVIRONMENT VARIABLE IS NOT SET")

if not MONGODB_URI:
    raise ValueError("MONGODB_URI ENVIRONMENT VARIABLE IS NOT SET")

ADMIN_ID = 6795305850
UPI_ID = "r2fsunilyt@fam"
UPI_NAME = "R2FSUNILYT"
OWNER_USERNAME = "R2FSUNILYT"
STORE_TITLE = "R2F STORE"
CHANNEL_LINK = "https://t.me/+YBATwAPAGSBjNjg1"
PROOF_CHANNEL = os.environ.get("PROOF_CHANNEL", "@VoltageLoader").strip()

QR_EXPIRE_SECONDS = 600

DEFAULT_QR_TEXT_TEMPLATE = (
    "{platform} · {plan} ×1\n"
    "💳 Method: UPI Instant Pay\n"
    "💵 Exact Payable: ₹{amount}\n"
    "🧾 Order ID: {order_id}\n"
    "⏳ Expires in 10 minutes\n"
    "📱 Scan this QR with PhonePe, GPay, Paytm, or BHIM.\n\n"
    "Keys are delivered automatically once payment confirms!"
)

DEFAULT_RECEIPT_TEMPLATES = {
    "buyer": {
        "template": (
            "✅ PAYMENT CONFIRMED\n\n"
            "🛒 Plan: {plan} ×1\n"
            "📱 Platform: {platform}\n"
            "💰 Amount: {amount}\n"
            "💳 UPI: {upi_id} (••••{ref_tail})\n"
            "🔑 Key: {license_key}\n"
            "🧾 Order: {order_id}\n"
            "🕒 Time: {time}\n"
            "✨ Status: {status}"
        ),
        "token_map": [],
        "format_map": [],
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
        "format_map": [],
        "btn_text": "Open Buyer DM",
        "btn_custom_emoji_id": None,
    },
    "channel": {
        "template": (
            "✅ NEW VERIFIED PURCHASE\n\n"
            "🛒 Product: {plan} ×1\n"
            "📱 Category: {platform}\n"
            "💰 Amount: {amount}\n"
            "💳 Method: {upi_id} · UTR: {utr}\n"
            "👤 Buyer: {buyer_name} ({buyer_handle})\n"
            "🔑 License: {license_key}\n"
            "🕒 Time: {time}\n"
            "✨ Status: {status}"
        ),
        "token_map": [],
        "format_map": [],
        "btn_text": "Purchase Key",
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
# ALL EDITABLE FEATURES, MESSAGES & TOASTS (DEFAULT EMOJIS SEEDED)
# ============================================================
DEFAULT_FEATURES = {
    "welcome_msg": {"label": "Welcome {name}", "emoji": "⚡", "custom_emoji_id": None, "token_map": []},
    "purchase_header": {"label": "Select Store For {name}", "emoji": "🛒", "custom_emoji_id": None, "token_map": []},
    "main_menu": {"label": "Main Menu", "emoji": "🏠", "custom_emoji_id": None, "token_map": []},

    "purchase": {"label": "Purchase Key", "emoji": "🛒", "custom_emoji_id": None, "token_map": []},
    "my_keys": {"label": "My Keys", "emoji": "🔑", "custom_emoji_id": None, "token_map": []},
    "how_to_buy": {"label": "How to Buy", "emoji": "📖", "custom_emoji_id": None, "token_map": []},
    "setup": {"label": "Setup", "emoji": "⚙️", "custom_emoji_id": None, "token_map": []},
    "live_stock": {"label": "Live Stock", "emoji": "📦", "custom_emoji_id": None, "token_map": []},
    "support": {"label": "Support", "emoji": "💬", "custom_emoji_id": None, "token_map": []},
    "super_admin": {"label": "Super Admin", "emoji": "🛡️", "custom_emoji_id": None, "token_map": []},
    "broadcast": {"label": "Broadcast", "emoji": "📢", "custom_emoji_id": None, "token_map": []},
    "gen_key": {"label": "Generate Key", "emoji": "🎟️", "custom_emoji_id": None, "token_map": []},

    "android": {"label": "Android", "emoji": "🤖", "custom_emoji_id": None, "token_map": []},
    "ios": {"label": "Ios", "emoji": "🍎", "custom_emoji_id": None, "token_map": []},
    "win_ios": {"label": "Win Ios", "emoji": "🍏", "custom_emoji_id": None, "token_map": []},
    "aurix_ios": {"label": "Aurix Ios", "emoji": "💎", "custom_emoji_id": None, "token_map": []},

    "plan_btn_android": {"label": "{duration} - ₹{amount} ({stock})", "emoji": "⚡", "custom_emoji_id": None, "token_map": []},
    "plan_btn_ios": {"label": "{loader} • {duration} - ₹{amount} ({stock})", "emoji": "💎", "custom_emoji_id": None, "token_map": []},
    "ios_loader_btn": {"label": "{loader} ({stock})", "emoji": "🍎", "custom_emoji_id": None, "token_map": []},
    "stock_label": {"label": "Stock: {count}", "emoji": "📦", "custom_emoji_id": None, "token_map": []},
    "out_of_stock_label": {"label": "Out Of Stock", "emoji": "⛔", "custom_emoji_id": None, "token_map": []},
    "plan_title_android": {"label": "{android} - {purchase}", "emoji": "🤖", "custom_emoji_id": None, "token_map": []},
    "plan_title_ios": {"label": "{ios} - {purchase}", "emoji": "🍎", "custom_emoji_id": None, "token_map": []},

    "dur_5h": {"label": "5 Hour", "emoji": "⏱️", "custom_emoji_id": None, "token_map": []},
    "dur_1d": {"label": "1 Day", "emoji": "⚡", "custom_emoji_id": None, "token_map": []},
    "dur_2d": {"label": "2 Day", "emoji": "🔥", "custom_emoji_id": None, "token_map": []},
    "dur_7d": {"label": "7 Day", "emoji": "💎", "custom_emoji_id": None, "token_map": []},
    "dur_30d": {"label": "30 Day", "emoji": "👑", "custom_emoji_id": None, "token_map": []},

    "qr": {"label": "Qr Manager", "emoji": "💳", "custom_emoji_id": None, "token_map": []},
    "manager": {"label": "Loader Mgr", "emoji": "🧩", "custom_emoji_id": None, "token_map": []},
    "feature_editor": {"label": "Feature Edit", "emoji": "✨", "custom_emoji_id": None, "token_map": []},
    "plan_editor": {"label": "Price Edit", "emoji": "💰", "custom_emoji_id": None, "token_map": []},
    "upload_link": {"label": "Upload Link", "emoji": "🔗", "custom_emoji_id": None, "token_map": []},
    "add_key": {"label": "Add Key", "emoji": "➕", "custom_emoji_id": None, "token_map": []},
    "delete_key": {"label": "Delete Key", "emoji": "🗑️", "custom_emoji_id": None, "token_map": []},
    "stock_mgr": {"label": "Stock", "emoji": "📊", "custom_emoji_id": None, "token_map": []},

    "custom_qr": {"label": "Generate Qr", "emoji": "🧾", "custom_emoji_id": None, "token_map": []},
    "edit_qr_text": {"label": "Edit Qr Text", "emoji": "✏️", "custom_emoji_id": None, "token_map": []},
    "reset_qr": {"label": "Reset Qr Text", "emoji": "♻️", "custom_emoji_id": None, "token_map": []},
    "add_single": {"label": "Single Key", "emoji": "🗝️", "custom_emoji_id": None, "token_map": []},
    "add_bulk": {"label": "Bulk Keys", "emoji": "📥", "custom_emoji_id": None, "token_map": []},
    "del_single": {"label": "Del Single", "emoji": "❌", "custom_emoji_id": None, "token_map": []},
    "del_all": {"label": "Del Plan", "emoji": "🧹", "custom_emoji_id": None, "token_map": []},
    "del_platform": {"label": "Del All", "emoji": "💣", "custom_emoji_id": None, "token_map": []},
    "contact_owner": {"label": "Owner Chat", "emoji": "👤", "custom_emoji_id": None, "token_map": []},
    "order_cancel": {"label": "Order Cancel", "emoji": "🛑", "custom_emoji_id": None, "token_map": []},
    "receipt_card": {"label": "Receipt Editor", "emoji": "🧾", "custom_emoji_id": None, "token_map": []},
    "back": {"label": "Back", "emoji": "↩️", "custom_emoji_id": None, "token_map": []},

    "toast_store_opened": {"label": "Store Opened", "emoji": "🛒", "custom_emoji_id": None, "token_map": []},
    "toast_setup_ready": {"label": "Setup Ready", "emoji": "⚙️", "custom_emoji_id": None, "token_map": []},
    "toast_plans_loaded": {"label": "Plans Loaded", "emoji": "📋", "custom_emoji_id": None, "token_map": []},
    "toast_qr_ready": {"label": "QR Ready", "emoji": "💳", "custom_emoji_id": None, "token_map": []},
    "toast_qr_expired": {"label": "Expired QR", "emoji": "⌛", "custom_emoji_id": None, "token_map": []},
    "toast_out_stock": {"label": "Out Stock", "emoji": "⛔", "custom_emoji_id": None, "token_map": []},
    "toast_gateway_error": {"label": "Gateway Error", "emoji": "⚠️", "custom_emoji_id": None, "token_map": []},
    "toast_key_copied": {"label": "Key Copied", "emoji": "🔑", "custom_emoji_id": None, "token_map": []},
    "toast_reset_sent": {"label": "Reset Sent", "emoji": "♻️", "custom_emoji_id": None, "token_map": []},
    "toast_key_deleted": {"label": "Key Deleted", "emoji": "🗑️", "custom_emoji_id": None, "token_map": []},
    "toast_blocked_user": {"label": "Blocked User", "emoji": "🚫", "custom_emoji_id": None, "token_map": []},
    "toast_admin_only": {"label": "Admin Only", "emoji": "🛡️", "custom_emoji_id": None, "token_map": []},
    "toast_back_menu": {"label": "Back Menu", "emoji": "↩️", "custom_emoji_id": None, "token_map": []},
    "toast_select_plan": {"label": "Select Plan", "emoji": "📌", "custom_emoji_id": None, "token_map": []},
    "toast_enter_count": {"label": "Enter Count", "emoji": "🔢", "custom_emoji_id": None, "token_map": []},
    "toast_keys_created": {"label": "Keys Claimed", "emoji": "✅", "custom_emoji_id": None, "token_map": []},
    "toast_plans_reset": {"label": "Plans Reset", "emoji": "♻️", "custom_emoji_id": None, "token_map": []},
    "toast_section_opened": {"label": "Section Opened", "emoji": "📂", "custom_emoji_id": None, "token_map": []},
    "toast_plan_selected": {"label": "Plan Selected", "emoji": "✔️", "custom_emoji_id": None, "token_map": []},
    "toast_send_price": {"label": "Send Price", "emoji": "💰", "custom_emoji_id": None, "token_map": []},
    "toast_send_time": {"label": "Send Time", "emoji": "🕒", "custom_emoji_id": None, "token_map": []},
    "toast_editor_list": {"label": "Editor List", "emoji": "📝", "custom_emoji_id": None, "token_map": []},
    "toast_all_reset": {"label": "All Reset", "emoji": "♻️", "custom_emoji_id": None, "token_map": []},
    "toast_send_text": {"label": "Send Text", "emoji": "✏️", "custom_emoji_id": None, "token_map": []},
    "toast_send_emoji": {"label": "Send Emoji", "emoji": "✨", "custom_emoji_id": None, "token_map": []},
    "toast_emoji_cleared": {"label": "Emoji Cleared", "emoji": "🧹", "custom_emoji_id": None, "token_map": []},
    "toast_edit_opened": {"label": "Edit Opened", "emoji": "🛠️", "custom_emoji_id": None, "token_map": []},
    "toast_choose_method": {"label": "Choose Method", "emoji": "🎛️", "custom_emoji_id": None, "token_map": []},
    "toast_no_stock": {"label": "No Stock", "emoji": "📭", "custom_emoji_id": None, "token_map": []},
    "toast_stock_loaded": {"label": "Stock Loaded", "emoji": "📦", "custom_emoji_id": None, "token_map": []},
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
    "back",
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
    "contact_owner": "Menu",
    "order_cancel": "Store",
    "receipt_card": "Store",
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
    "purchase", "my_keys",
    "how_to_buy", "setup",
    "live_stock", "support",
    "contact_owner", "order_cancel",
    "receipt_card", "android",
    "ios", "win_ios",
    "aurix_ios", "dur_5h",
    "dur_1d", "dur_2d",
    "dur_7d", "dur_30d",
    "gen_key", "super_admin",
    "broadcast", "qr",
    "manager", "feature_editor",
    "plan_editor", "upload_link",
    "add_key", "delete_key",
    "stock_mgr", "custom_qr",
    "edit_qr_text", "reset_qr",
    "add_single", "add_bulk",
    "del_single", "del_all",
    "del_platform",
]

RELATED_FEATURE_GROUPS = {
    "purchase": ["purchase_header", "order_cancel", "receipt_card", "android", "ios", "win_ios", "aurix_ios", "dur_5h", "dur_1d", "dur_2d", "dur_7d", "dur_30d"],
    "purchase_header": ["purchase", "order_cancel", "receipt_card", "android", "ios", "win_ios", "aurix_ios"],
    "order_cancel": ["purchase", "qr", "edit_qr_text"],
    "receipt_card": ["purchase", "android", "ios", "my_keys"],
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
http_session = requests.Session()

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
# RECEIPT TEMPLATES (BUYER / ADMIN / CHANNEL + BUTTONS)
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
            for target in ("buyer", "admin", "channel"):
                raw = doc["targets"].get(target)
                if isinstance(raw, dict):
                    base = merged[target].copy()
                    if isinstance(raw.get("template"), str) and raw["template"].strip():
                        base["template"] = raw["template"]
                    if isinstance(raw.get("token_map"), list):
                        base["token_map"] = raw["token_map"]
                    if isinstance(raw.get("format_map"), list):
                        base["format_map"] = raw["format_map"]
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

def update_receipt_template(target, template=None, token_map=None, format_map=None, btn_text=None, btn_custom_emoji_id=None, clear_btn_emoji=False):
    if target not in DEFAULT_RECEIPT_TEMPLATES:
        return False
    current = {k: v.copy() for k, v in get_receipt_templates(force_refresh=True).items()}
    cfg = current[target]
    if template is not None and template.strip():
        cfg["template"] = template
    if token_map is not None:
        cfg["token_map"] = token_map
    if format_map is not None:
        cfg["format_map"] = format_map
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
# DYNAMIC FEATURE SYSTEM (BACKUP + RESTORE + SAFE MERGE)
# ============================================================
_FEATURES_CACHE = {"data": None, "expires_at": 0.0}

def save_features_snapshot(label="auto_backup"):
    current = get_features(force_refresh=True)
    settings_collection.update_one(
        {"_id": "custom_features_backup"},
        {"$set": {"label": label, "saved_at": time.time(), "features": current}},
        upsert=True,
    )

def restore_features_snapshot():
    snap = settings_collection.find_one({"_id": "custom_features_backup"})
    if not snap or not isinstance(snap.get("features"), dict):
        return False
    _FEATURES_CACHE["data"] = snap["features"]
    _FEATURES_CACHE["expires_at"] = time.time() + 60.0
    settings_collection.update_one(
        {"_id": "custom_features"},
        {"$set": {"features": snap["features"]}},
        upsert=True,
    )
    return True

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
                base = features.get(k, {"label": k.replace("_", " "), "emoji": "", "custom_emoji_id": None, "token_map": []}).copy()
                if isinstance(v.get("label"), str) and v["label"].strip():
                    base["label"] = v["label"]
                if isinstance(v.get("emoji"), str):
                    base["emoji"] = v["emoji"]
                ceid = v.get("custom_emoji_id")
                if isinstance(ceid, str) and ceid.strip():
                    base["custom_emoji_id"] = ceid.strip()
                if isinstance(v.get("token_map"), list):
                    base["token_map"] = v["token_map"]
                features[k] = base
    except Exception:
        pass

    _FEATURES_CACHE["data"] = features
    _FEATURES_CACHE["expires_at"] = now + 60.0
    return features

def update_feature_config(key, label=None, emoji=None, custom_emoji_id=None, clear_custom_emoji=False, token_map=None):
    features = {k: v.copy() for k, v in get_features(force_refresh=True).items()}
    base = features.get(key, {"label": key.replace("_", " "), "emoji": "", "custom_emoji_id": None, "token_map": []}).copy()

    if label is not None and label.strip():
        base["label"] = label
    if token_map is not None:
        base["token_map"] = token_map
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
    save_features_snapshot("auto_on_edit")

def reset_all_features(force=False):
    if not force:
        return False
    save_features_snapshot("before_reset")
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
    default_item = DEFAULT_FEATURES.get(key, {"label": key.replace("_", " "), "emoji": "", "custom_emoji_id": None, "token_map": []})
    return get_features().get(key, default_item).copy()

def _render_feature_raw(key, user_name=None):
    f = feat_cfg(key)
    raw_lbl = f.get("label", "")
    if user_name is not None:
        raw_lbl = raw_lbl.replace("{name}", str(user_name)).replace("{user}", str(user_name))
    rendered, ents = render_template_and_entities(raw_lbl, token_map=f.get("token_map") or [])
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

    raw_lbl = re.sub(r"__CE_\d+_[^_]+__", "", raw_lbl).strip()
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

    lbl = re.sub(r"__CE_\d+_[^_]+__", "", lbl).strip()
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
        bot.answer_callback_query(call.id, text=two_word_toast(txt))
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
    if is_order_cancel_text(cleaned):
        return "order_cancel"
    features = get_features()
    for k in features.keys():
        if k.startswith("toast_") or k in ["welcome_msg", "purchase_header"]:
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
    text_source = message.text or message.caption or ""
    tokens = extract_custom_emoji_tokens_from_message(message)
    if not tokens:
        return text_source, []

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
    return template_with_tokens, token_map

def _utf16_offset_to_char_index(text, offset):
    raw = text.encode("utf-16-le")
    return len(raw[:max(0, offset) * 2].decode("utf-16-le", errors="ignore"))

def build_receipt_template_from_message(message):
    source = message.text or message.caption or ""
    entities = list(message.entities or []) + list(message.caption_entities or [])
    custom = extract_custom_emoji_tokens_from_message(message)
    replacements = [(item["offset"], item["offset"] + item["length"], item["token"]) for item in custom]
    source_units = len(source.encode("utf-16-le")) // 2
    token_map = [(x["token"], x["emo_char"], x["custom_emoji_id"]) for x in custom]

    supported = {"bold", "italic", "underline", "strikethrough", "spoiler", "code", "pre", "blockquote", "expandable_blockquote", "text_link"}
    starts, ends = {}, {}
    format_map = []
    idx = 0
    for ent in entities:
        typ = getattr(ent, "type", "")
        if typ not in supported:
            continue
        start, end = int(ent.offset), int(ent.offset + ent.length)
        if start < 0 or end > source_units or end <= start:
            continue
        sm = f"__FMT_S_{idx}__"
        em = f"__FMT_E_{idx}__"
        meta = {"start": sm, "end": em, "type": typ}
        if typ == "text_link":
            meta["url"] = getattr(ent, "url", None)
        if typ == "pre":
            meta["language"] = getattr(ent, "language", None)
        format_map.append(meta)
        starts.setdefault(start, []).append(sm)
        ends.setdefault(end, []).append(em)
        idx += 1

    all_positions = sorted(set(starts) | set(ends) | {x[0] for x in replacements} | {x[1] for x in replacements})
    out, cur = [], 0
    repl_by_start = {a: (b, tok) for a, b, tok in replacements}
    for pos in all_positions:
        if pos < cur:
            continue
        out.append(source[_utf16_offset_to_char_index(source, cur):_utf16_offset_to_char_index(source, pos)])
        for marker in ends.get(pos, []):
            out.append(marker)
        for marker in starts.get(pos, []):
            out.append(marker)
        if pos in repl_by_start:
            end, tok = repl_by_start[pos]
            out.append(tok)
            cur = end
        else:
            cur = pos
    out.append(source[_utf16_offset_to_char_index(source, cur):])
    tokenized = "".join(out)
    return tokenized, token_map, format_map

def _apply_format_markers(rendered, format_map, token_map=None):
    marker_lookup = {}
    for item in (format_map or []):
        if not isinstance(item, dict):
            continue
        start_marker, end_marker = item.get("start"), item.get("end")
        if start_marker and end_marker:
            marker_lookup[start_marker] = ("format", item, "start")
            marker_lookup[end_marker] = ("format", item, "end")

    emoji_lookup = {}
    for token_item in (token_map or []):
        if isinstance(token_item, (list, tuple)) and len(token_item) >= 3:
            emoji_lookup[str(token_item[0])] = (str(token_item[1]), str(token_item[2]))
    for token, (emoji_char, emoji_id) in emoji_lookup.items():
        marker_lookup[token] = ("emoji", emoji_char, emoji_id)

    if not marker_lookup:
        return rendered, []

    pattern = re.compile("|".join(re.escape(x) for x in sorted(marker_lookup, key=len, reverse=True)))
    pieces = []
    current_char = 0
    current_units = 0
    spans = {}
    entities = []
    for match in pattern.finditer(rendered):
        segment = rendered[current_char:match.start()]
        pieces.append(segment)
        current_units += len(segment.encode("utf-16-le")) // 2
        marker_data = marker_lookup[match.group(0)]
        if marker_data[0] == "emoji":
            emoji_char, emoji_id = marker_data[1], marker_data[2]
            emoji_units = len(emoji_char.encode("utf-16-le")) // 2
            entities.append(types.MessageEntity(
                type="custom_emoji", offset=current_units,
                length=emoji_units, custom_emoji_id=emoji_id
            ))
            pieces.append(emoji_char)
            current_units += emoji_units
        else:
            _, item, edge = marker_data
            ident = item.get("start")
            if edge == "start":
                spans.setdefault(ident, {})["start"] = current_units
            else:
                spans.setdefault(ident, {})["end"] = current_units
        current_char = match.end()
    tail = rendered[current_char:]
    pieces.append(tail)
    clean = "".join(pieces)

    for item in (format_map or []):
        if not isinstance(item, dict):
            continue
        span = spans.get(item.get("start"), {})
        if "start" not in span or "end" not in span or span["end"] <= span["start"]:
            continue
        kwargs = {}
        if item.get("type") == "text_link" and item.get("url"):
            kwargs["url"] = item["url"]
        if item.get("type") == "pre" and item.get("language"):
            kwargs["language"] = item["language"]
        try:
            entities.append(types.MessageEntity(
                type=item["type"], offset=span["start"],
                length=span["end"] - span["start"], **kwargs
            ))
        except Exception:
            pass
    return clean, entities

def render_template_and_entities(template_str, token_map=None, context_vars=None, format_map=None):
    rendered = template_str or ""
    if context_vars:
        for k, v in context_vars.items():
            rendered = rendered.replace(f"{{{k}}}", str(v))
    return _apply_format_markers(rendered, format_map, token_map)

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

def send_formatted_with_custom_emojis(chat_id, text, emoji_bindings=None, extra_entities=None, reply_markup=None, parse_mode=None, mono_key=None, force_bold=True):
    all_bindings = collect_all_feature_bindings(emoji_bindings)
    clean_text = text or ""
    if not clean_text:
        return bot.send_message(chat_id, "", reply_markup=reply_markup)

    max_units = len(clean_text.encode("utf-16-le")) // 2
    rebuilt_entities = []
    seen_spans = set()

    if force_bold and max_units > 0:
        bold_ent = types.MessageEntity(type="bold", offset=0, length=max_units)
        rebuilt_entities.append(bold_ent)
        seen_spans.add((0, max_units, "bold"))

    for ent in (extra_entities or []):
        span = (getattr(ent, "offset", -1), getattr(ent, "length", -1), getattr(ent, "type", None))
        if span[0] >= 0 and span[1] > 0 and span[0] + span[1] <= max_units and span not in seen_spans:
            seen_spans.add(span)
            rebuilt_entities.append(ent)

    for ent in _build_entities_from_bindings(clean_text, all_bindings):
        span = (ent.offset, ent.length, getattr(ent, "type", None))
        if span not in seen_spans:
            seen_spans.add(span)
            rebuilt_entities.append(ent)

    _append_mono_entity(clean_text, rebuilt_entities, mono_key)
    return bot.send_message(
        chat_id,
        clean_text,
        entities=rebuilt_entities if rebuilt_entities else None,
        reply_markup=reply_markup,
    )

def send_photo_with_custom_emojis(chat_id, photo, caption="", emoji_bindings=None, extra_entities=None, reply_markup=None, mono_key=None, force_bold=True):
    clean_caption = (caption or "")[:1024]
    max_units = len(clean_caption.encode("utf-16-le")) // 2
    rebuilt_entities = []
    seen_spans = set()

    if force_bold and max_units > 0:
        rebuilt_entities.append(types.MessageEntity(type="bold", offset=0, length=max_units))
        seen_spans.add((0, max_units, "bold"))

    for ent in (extra_entities or []):
        span = (getattr(ent, "offset", -1), getattr(ent, "length", -1), getattr(ent, "type", None))
        if span[0] >= 0 and span[1] > 0 and span[0] + span[1] <= max_units and span not in seen_spans:
            seen_spans.add(span)
            rebuilt_entities.append(ent)

    all_bindings = collect_all_feature_bindings(emoji_bindings)
    if all_bindings and clean_caption:
        for ent in _build_entities_from_bindings(clean_caption, all_bindings):
            span = (ent.offset, ent.length, getattr(ent, "type", None))
            if span not in seen_spans:
                seen_spans.add(span)
                rebuilt_entities.append(ent)

    _append_mono_entity(clean_caption, rebuilt_entities, mono_key)

    return bot.send_photo(
        chat_id=chat_id,
        photo=photo,
        caption=clean_caption,
        caption_entities=rebuilt_entities if rebuilt_entities else None,
        reply_markup=reply_markup,
    )

def replace_ui_message(chat_id, text, emoji_bindings=None, reply_markup=None, parse_mode=None, anchor_msg_id=None):
    return send_formatted_with_custom_emojis(
        chat_id,
        text,
        emoji_bindings=emoji_bindings,
        reply_markup=reply_markup,
        parse_mode=parse_mode,
    )

# ============================================================
# CUSTOM QR TEXT + MULTIPLE PREMIUM EMOJIS CONFIG HELPERS
# ============================================================
def get_qr_config():
    cfg = {"text_template": DEFAULT_QR_TEXT_TEMPLATE, "token_map": []}
    try:
        doc = loaders_collection.find_one({"loader_key": "qr_custom_config"})
        if doc:
            if isinstance(doc.get("text_template"), str) and doc["text_template"].strip():
                cfg["text_template"] = doc["text_template"]
            if isinstance(doc.get("token_map"), list):
                cfg["token_map"] = doc["token_map"]
    except Exception:
        pass
    return cfg

def set_qr_text_and_emojis(template_str, token_map=None):
    loaders_collection.update_one(
        {"loader_key": "qr_custom_config"},
        {"$set": {"text_template": template_str, "token_map": token_map or []}},
        upsert=True,
    )

def reset_qr_customization():
    loaders_collection.delete_one({"loader_key": "qr_custom_config"})

def build_qr_caption(amount, platform, plan_display, order_ref="", upi_vpa=UPI_ID):
    qcfg = get_qr_config()
    amt_str = f"{float(amount):.2f}" if str(amount).replace(".", "", 1).isdigit() else str(amount)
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
    )
    bindings = [(item[1], str(item[2])) for item in (qcfg.get("token_map") or []) if isinstance(item, (list, tuple)) and len(item) >= 3]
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

def build_copy_key_button(license_key):
    cfg = get_receipt_templates()["buyer"]
    return _make_styled_btn(text=cfg.get("btn_text") or "Copy Key", ceid=cfg.get("btn_custom_emoji_id"), copy_text=license_key)

def get_qr_inline_keyboard(order_id):
    markup = types.InlineKeyboardMarkup(row_width=1)
    cancel_lbl = feat_plain_button_text("order_cancel") or "Order Cancel"
    markup.add(build_inline_button(cancel_lbl, callback_data=f"cancel_order_{order_id}", feat_key="order_cancel"))
    return markup

def get_buyer_proof_inline_keyboard(license_key):
    markup = types.InlineKeyboardMarkup(row_width=1)
    if license_key and license_key != "QUEUED (WAIT FOR STOCK)":
        markup.add(build_copy_key_button(license_key))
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

def _encode_plan_payload(platform_str, duration_str, amount=None):
    plat = "ios" if "ios" in str(platform_str or "").lower() else "android"
    d_low = (duration_str or "1d").strip().lower()
    dur_code_map = {"5 hour": "5h", "5h": "5h", "1 day": "1d", "1d": "1d", "2 day": "2d", "2d": "2d", "7 day": "7d", "7d": "7d", "30 day": "30d", "30d": "30d"}
    dur_code = dur_code_map.get(d_low) or re.sub(r"[^a-z0-9]+", "", d_low) or "1d"
    return f"buy_{plat}_{dur_code}"[:64]

def _decode_plan_payload(payload_str):
    p = (payload_str or "").strip().lower()
    if not p.startswith("buy_"):
        return None
    parts = p.split("_")
    if len(parts) < 3:
        return None
    plat = "ios" if parts[1] == "ios" else "android"
    dur_raw = "_".join(parts[2:])
    dur_map = {"5h": "5 Hour", "5_hour": "5 Hour", "1d": "1 Day", "1_day": "1 Day", "2d": "2 Day", "2_day": "2 Day", "7d": "7 Day", "7_day": "7 Day", "30d": "30 Day", "30_day": "30 Day"}
    duration = dur_map.get(dur_raw)
    if not duration:
        all_plans = get_all_plans()
        groups = ["win_ios", "aurix_ios"] if plat == "ios" else ["android"]
        for gk in groups:
            for item in all_plans.get(gk, []):
                slug = re.sub(r"[^a-z0-9]+", "", item["duration"].lower())
                if slug == dur_raw.replace("_", ""):
                    duration = item["duration"]
                    break
            if duration:
                break
    if not duration:
        return None
    pm = get_all_plans()
    groups = ["win_ios", "aurix_ios"] if plat == "ios" else ["android"]
    db_amount = None
    for gk in groups:
        match = next((x["amount"] for x in pm.get(gk, []) if x["duration"] == duration), None)
        if match is not None:
            db_amount = int(match)
            break
    return {"platform": plat, "duration": duration, "amount": db_amount}

def get_channel_proof_inline_keyboard(platform_str="android", duration_str="", amount=None):
    cfg = get_receipt_templates()["channel"]
    label = cfg.get("btn_text") or "Purchase Key"
    ceid = cfg.get("btn_custom_emoji_id")
    bot_username = ""
    try:
        me = bot.get_me()
        bot_username = (me.username or "").strip()
    except Exception:
        bot_username = ""
    payload = _encode_plan_payload(platform_str, duration_str, amount)
    markup = types.InlineKeyboardMarkup(row_width=1)
    if bot_username:
        markup.add(_make_styled_btn(text=label, ceid=ceid, url=f"https://t.me/{bot_username}?start={payload}"))
    else:
        markup.add(_make_styled_btn(text=label, ceid=ceid, callback_data="open_purchase_key"))
    return markup

def get_how_to_buy_text():
    return (
        f"{feat_text('how_to_buy')}\n\n"
        f"1. Tap {feat_label('purchase')}\n"
        f"2. Select Android or iOS\n"
        f"3. Choose plan & scan QR (valid 10 min)\n"
        f"4. Auto-verified → Key delivered here\n\n"
        f"{feat_text('contact_owner')} @{OWNER_USERNAME}\n"
        f"{CHANNEL_LINK}"
    )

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
# HELPER: FORMAT IDENTITY & CUSTOM RECEIPT CAPTIONS (FIRST 2 + ** + LAST 2)
# ============================================================
def mask_receipt_identifier(value):
    raw = str(value or "").strip()
    if not raw or raw.upper() == "HIDDEN":
        return "HIDDEN"
    if len(raw) <= 4:
        return f"{raw[:1]}**" if len(raw) > 1 else "**"
    return f"{raw[:2]}**{raw[-2:]}"

def mask_license_key(value):
    return mask_receipt_identifier(value)

def mask_upi_id(value):
    raw = str(value or "").strip()
    if not raw or raw.upper() == "HIDDEN":
        return "HIDDEN"
    if "@" in raw:
        user_part, domain_part = raw.split("@", 1)
        return f"{mask_receipt_identifier(user_part)}@{domain_part}"
    return mask_receipt_identifier(raw)

def format_buyer_display(name, username=None, user_id=None, hide_user=False):
    if hide_user:
        return "HIDDEN"
    clean_name = (name or "User").strip()
    handle = f"@{username}" if username else "NO USERNAME"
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
    t_cfg = get_receipt_templates().get(target, DEFAULT_RECEIPT_TEMPLATES["buyer"])
    plat_upper = f"{str(platform_str or 'android').upper()} / INSTANT VAULT"
    try:
        amt_str = f"₹{float(amount):.2f}"
    except Exception:
        amt_str = f"₹{amount}"

    ref_src = str(utr or order_id_str or "0000")
    ref_tail = ref_src[-4:]
    handle = f"@{str(buyer_username).lstrip('@')}" if buyer_username else "NO USERNAME"
    time_str = format_ist_timestamp(ts)

    if target == "channel":
        ctx = {
            "order_id": mask_receipt_identifier(order_id_str),
            "amount": amt_str,
            "platform": plat_upper,
            "plan": plan_str,
            "upi_id": mask_upi_id(upi_id or UPI_ID),
            "utr": mask_receipt_identifier(utr),
            "ref_tail": mask_receipt_identifier(ref_tail),
            "buyer_name": mask_receipt_identifier(buyer_name),
            "buyer_handle": mask_receipt_identifier(str(buyer_username or handle).lstrip("@")),
            "user_id": mask_receipt_identifier(user_id),
            "license_key": mask_license_key(license_key),
            "time": time_str,
            "status": status_text,
        }
    else:
        ctx = {
            "order_id": str(order_id_str or ""),
            "amount": amt_str,
            "platform": plat_upper,
            "plan": plan_str,
            "upi_id": upi_id or UPI_ID,
            "utr": str(utr or "AUTO"),
            "ref_tail": ref_tail,
            "buyer_name": str(buyer_name or "User"),
            "buyer_handle": handle,
            "user_id": str(user_id or ""),
            "license_key": str(license_key or ""),
            "time": time_str,
            "status": status_text,
        }

    rendered, custom_ents = render_template_and_entities(
        t_cfg.get("template", ""),
        token_map=t_cfg.get("token_map") or [],
        context_vars=ctx,
        format_map=t_cfg.get("format_map") or [],
    )
    bindings = [(item[1], str(item[2])) for item in (t_cfg.get("token_map") or []) if isinstance(item, (list, tuple)) and len(item) >= 3]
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
    hide_reference=False,
    public_mask=False,
    upi_id="",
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

    try:
        amt_disp = f"₹{float(amount):.2f}"
    except Exception:
        amt_disp = f"₹{amount}"
    bbox = draw.textbbox((0, 0), amt_disp, font=f_amt)
    draw.text(((w - (bbox[2] - bbox[0])) // 2, 284), amt_disp, fill=(15, 102, 214, 255), font=f_amt)

    ref_value = str(utr or order_id_str or "")
    if hide_reference:
        meta_txt = "Paid via UPI QR  •  Ref: HIDDEN"
    elif public_mask:
        meta_txt = f"UPI: {mask_upi_id(upi_id)}  •  UTR: {mask_receipt_identifier(utr)}"
    else:
        ref_tail = ref_value[-4:] if ref_value else "0000"
        meta_txt = f"Paid via UPI QR  •  Ref: ••••{ref_tail}"
    bbox = draw.textbbox((0, 0), meta_txt, font=f_sub)
    draw.text(((w - (bbox[2] - bbox[0])) // 2, 376), meta_txt, fill=(92, 108, 134, 255), font=f_sub)

    dash_y = 432
    for x in range(card_x0 + 36, card_x1 - 36, 22):
        draw.line([(x, dash_y), (x + 12, dash_y)], fill=(195, 208, 226, 255), width=2)

    now_ist = format_ist_timestamp()
    if public_mask:
        buyer_handle = f"@{mask_receipt_identifier(str(buyer_username or '').lstrip('@'))}" if buyer_username else "NO USERNAME"
        buyer_full = f"{mask_receipt_identifier(buyer_name)} ({buyer_handle} · {mask_receipt_identifier(user_id)})"
        order_disp = f"#{mask_receipt_identifier(order_id_str)}"
    else:
        buyer_full = format_buyer_display(buyer_name, buyer_username, user_id, hide_user=hide_user)
        order_disp = "HIDDEN" if hide_user else f"#{order_id_str}"
    plat_upper = f"{str(platform_str or 'android').upper()} / INSTANT VAULT"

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
        is_masked = "**" in str(license_key or "")
        key_lbl = "DIGITAL LICENSE KEY (HIDDEN)" if hide_key else ("DIGITAL LICENSE KEY (MASKED)" if is_masked else "DIGITAL LICENSE KEY (FULL)")
        key_disp = "HIDDEN" if hide_key else str(license_key)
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
    license_key="",
    buyer_name="",
    buyer_username="",
    user_id=None,
):
    if not PROOF_CHANNEL:
        return
    try:
        status_text = "WAIT FOR STOCK (NO REFUND) ⏳" if queued_stock else "DELIVERED INSTANTLY ✅"
        channel_caption, c_bind, c_ents = render_receipt_target_caption(
            target="channel",
            order_id_str=gateway_order_id,
            amount=amount,
            platform_str=platform_str,
            plan_str=plan_str,
            buyer_name=buyer_name,
            buyer_username=buyer_username,
            user_id=user_id,
            license_key=license_key,
            utr=utr,
            status_text=status_text,
        )
        receipt_bindings = collect_receipt_emoji_bindings(duration_str) + c_bind
        channel_card = build_verified_receipt_card(
            order_id_str=gateway_order_id,
            amount=amount,
            platform_str=platform_str,
            plan_str=plan_str,
            buyer_name=buyer_name,
            buyer_username=buyer_username,
            license_key=("WAIT FOR STOCK" if queued_stock else mask_license_key(license_key)),
            utr=utr,
            user_id=user_id,
            queued_stock=queued_stock,
            hide_user=False,
            hide_key=queued_stock,
            hide_reference=False,
            public_mask=True,
            upi_id=UPI_ID,
        )
        channel_markup = get_channel_proof_inline_keyboard(platform_str, duration_str, amount)
        if channel_card:
            send_photo_with_custom_emojis(PROOF_CHANNEL, photo=channel_card, caption=channel_caption, emoji_bindings=receipt_bindings, extra_entities=c_ents, reply_markup=channel_markup)
        else:
            send_formatted_with_custom_emojis(PROOF_CHANNEL, channel_caption, emoji_bindings=receipt_bindings, extra_entities=c_ents, reply_markup=channel_markup)
    except Exception as e:
        print(f"PROOF CHANNEL SEND ERROR ({PROOF_CHANNEL}): {e}")

# ============================================================
# FEATURE EDITOR (WITH RESTORE BACKUP BUTTON)
# ============================================================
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
    markup.row(
        types.InlineKeyboardButton("Restore Backup", callback_data="editfeat_restore_backup"),
        types.InlineKeyboardButton("Reset All", callback_data="editfeat_reset_all"),
    )
    lines = [f"{feat_text('feature_editor')}\n"]
    for k in ["purchase_header", "how_to_buy", "purchase", "order_cancel", "receipt_card", "android", "ios", "win_ios", "aurix_ios"]:
        if k in feats:
            lines.append(f"• `{k}`: {feat_label(k)}")
    replace_ui_message(chat_id, "\n".join(lines), parse_mode="Markdown", reply_markup=markup)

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
    if payload == "restore_backup":
        ok = restore_features_snapshot()
        toast_ok(call, "Backup Restored" if ok else "No Backup")
        send_feature_editor_list(call.message.chat.id)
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
        replace_ui_message(call.message.chat.id, f"Key: `{fkey}`", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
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

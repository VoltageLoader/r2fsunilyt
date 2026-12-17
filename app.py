import io
import os
import random
import re
import string
import threading
import time
import urllib.parse

from flask import Flask
from PIL import Image, ImageDraw, ImageFont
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

# ============================================================
# CONFIGURATION
# ============================================================
TOKEN = os.environ.get("BOT_TOKEN")
MONGODB_URI = os.environ.get("MONGODB_URI")

# FamGateway API Config ("FAMPE API KEY" ki jagah apni API key paste karein)
FAMGATEWAY_BASE_URL = "https://famgateway.in"
FAM_API_KEY = os.environ.get("FAM_API_KEY", "FAMPE API KEY").strip()

if not TOKEN:
    raise ValueError("BOT_TOKEN ENVIRONMENT VARIABLE IS NOT SET")

if not MONGODB_URI:
    raise ValueError("MONGODB_URI ENVIRONMENT VARIABLE IS NOT SET")

ADMIN_ID = 6795305850
UPI_ID = "r2fsunilyt@fam"
UPI_NAME = "R2F OFFICIAL"
BRAND_NAME = "R2F OFFICIAL"
OWNER_USERNAME = "R2FSUNILYT"

DEFAULT_QR_TEXT_TEMPLATE = (
    "PAYMENT DETAILS\n\n"
    "AMOUNT: ₹{amount}\n"
    "PLATFORM: {platform}\n"
    "PLAN: {plan}\n"
    'UPI ID: "{upi_id}"\n\n'
    "AUTO VERIFICATION ACTIVE (NO SS / NO UTR NEEDED)\n"
    "QR CODE VALID FOR 5 MINUTES.\n"
    "COMPLETE YOUR PAYMENT BEFORE IT EXPIRES."
)

# Android Shared Price List (Used by NICE X NEXA & VOLTAGE)
DEFAULT_ANDROID_PLANS = [
    {"id": "android_5h", "duration": "5 Hour", "amount": 35, "fkey": "dur_5h"},
    {"id": "android_1d", "duration": "1 Day", "amount": 100, "fkey": "dur_1d"},
    {"id": "android_2d", "duration": "2 Day", "amount": 180, "fkey": "dur_2d"},
    {"id": "android_7d", "duration": "7 Day", "amount": 399, "fkey": "dur_7d"},
    {"id": "android_30d", "duration": "30 Day", "amount": 799, "fkey": "dur_30d"},
]

DEFAULT_AURIX_IOS_PLANS = [
    {"id": "aurix_ios_1d", "duration": "1 Day", "amount": 250, "fkey": "dur_1d"},
    {"id": "aurix_ios_7d", "duration": "7 Day", "amount": 800, "fkey": "dur_7d"},
    {"id": "aurix_ios_30d", "duration": "30 Day", "amount": 1500, "fkey": "dur_30d"},
]

DEFAULT_WIN_IOS_PLANS = [
    {"id": "win_ios_1d", "duration": "1 Day", "amount": 150, "fkey": "dur_1d"},
    {"id": "win_ios_7d", "duration": "7 Day", "amount": 800, "fkey": "dur_7d"},
    {"id": "win_ios_30d", "duration": "30 Day", "amount": 1500, "fkey": "dur_30d"},
]

def format_first_cap(text):
    words = (text or "").strip().split()
    out = []
    for w in words:
        if not w:
            continue
        if w.lower() == "ios":
            out.append("Ios")
        elif w.lower() == "qr":
            out.append("Qr")
        elif w.lower() == "upi":
            out.append("Upi")
        else:
            out.append(w[0].upper() + w[1:].lower())
    return " ".join(out)

def join_emoji_label(emoji_str, label_str):
    e = (emoji_str or "").strip()
    l = (label_str or "").strip()
    if e and l:
        return f"{e} {l}"
    return e or l

def get_raw_user_name(user_obj):
    if not user_obj:
        return "User"
    raw = user_obj.first_name or user_obj.username
    return raw if raw else "User"

# ============================================================
# ALL EDITABLE FEATURES (PREMIUM EMOJI SUPPORT EVERYWHERE)
# ============================================================
DEFAULT_FEATURES = {
    "purchase": {"label": "Purchase Key", "emoji": "", "custom_emoji_id": None},
    "my_keys": {"label": "My Keys", "emoji": "", "custom_emoji_id": None},
    "how_to_buy": {"label": "How To Buy", "emoji": "", "custom_emoji_id": None},
    "setup": {"label": "Setup", "emoji": "", "custom_emoji_id": None},
    "live_stock": {"label": "Live Stock", "emoji": "", "custom_emoji_id": None},
    "support": {"label": "Contact Support", "emoji": "", "custom_emoji_id": None},
    "super_admin": {"label": "Super Admin", "emoji": "", "custom_emoji_id": None},
    "broadcast": {"label": "Broadcast", "emoji": "", "custom_emoji_id": None},
    "gen_key": {"label": "Generate Key", "emoji": "", "custom_emoji_id": None},

    # Direct Products (NICE X NEXA, VOLTAGE, AURIX IOS, WIN IOS)
    "nice_nexa": {"label": "Nice X Nexa", "emoji": "", "custom_emoji_id": None},
    "voltage": {"label": "Voltage", "emoji": "", "custom_emoji_id": None},
    "aurix_ios": {"label": "Aurix Ios", "emoji": "", "custom_emoji_id": None},
    "win_ios": {"label": "Win Ios", "emoji": "", "custom_emoji_id": None},

    # Legacy / Generic aliases kept for compatibility
    "android": {"label": "Nice X Nexa & Voltage", "emoji": "", "custom_emoji_id": None},
    "ios": {"label": "Ios", "emoji": "", "custom_emoji_id": None},

    "dur_5h": {"label": "5 Hour", "emoji": "", "custom_emoji_id": None},
    "dur_1d": {"label": "1 Day", "emoji": "", "custom_emoji_id": None},
    "dur_2d": {"label": "2 Day", "emoji": "", "custom_emoji_id": None},
    "dur_7d": {"label": "7 Day", "emoji": "", "custom_emoji_id": None},
    "dur_30d": {"label": "30 Day", "emoji": "", "custom_emoji_id": None},

    "qr": {"label": "Qr Code Manager", "emoji": "", "custom_emoji_id": None},
    "manager": {"label": "Loader Manager", "emoji": "", "custom_emoji_id": None},
    "feature_editor": {"label": "Feature Editor", "emoji": "", "custom_emoji_id": None},
    "plan_editor": {"label": "Plan & Price Editor", "emoji": "", "custom_emoji_id": None},
    "upload_link": {"label": "Upload Setup Link", "emoji": "", "custom_emoji_id": None},
    "add_key": {"label": "Add Key", "emoji": "", "custom_emoji_id": None},
    "delete_key": {"label": "Delete Key", "emoji": "", "custom_emoji_id": None},
    "stock_mgr": {"label": "Stock", "emoji": "", "custom_emoji_id": None},

    "change_qr": {"label": "Change Upi Qr", "emoji": "", "custom_emoji_id": None},
    "custom_qr": {"label": "Generate Custom Qr", "emoji": "", "custom_emoji_id": None},
    "edit_qr_text": {"label": "Edit Qr Text", "emoji": "", "custom_emoji_id": None},
    "reset_qr": {"label": "Reset Qr", "emoji": "", "custom_emoji_id": None},
    "add_single": {"label": "Add Single Key", "emoji": "", "custom_emoji_id": None},
    "add_bulk": {"label": "Add Bulk Keys", "emoji": "", "custom_emoji_id": None},
    "del_single": {"label": "Delete Single Key", "emoji": "", "custom_emoji_id": None},
    "del_all": {"label": "Delete All Keys", "emoji": "", "custom_emoji_id": None},
    "del_platform": {"label": "Delete All Platform Keys", "emoji": "", "custom_emoji_id": None},
    "contact_owner": {"label": "Contact Owner", "emoji": "", "custom_emoji_id": None},
    "order_cancel": {"label": "Order Cancel", "emoji": "", "custom_emoji_id": None},
    "main_menu": {"label": "Main Menu", "emoji": "", "custom_emoji_id": None},
    "back": {"label": "Back", "emoji": "", "custom_emoji_id": None},
}

RELATED_FEATURE_GROUPS = {
    "purchase": ["nice_nexa", "voltage", "aurix_ios", "win_ios", "dur_5h", "dur_1d", "dur_2d", "dur_7d", "dur_30d"],
    "live_stock": ["nice_nexa", "voltage", "aurix_ios", "win_ios", "dur_5h", "dur_1d", "dur_2d", "dur_7d", "dur_30d"],
    "nice_nexa": ["dur_5h", "dur_1d", "dur_2d", "dur_7d", "dur_30d"],
    "voltage": ["dur_5h", "dur_1d", "dur_2d", "dur_7d", "dur_30d"],
    "aurix_ios": ["dur_1d", "dur_7d", "dur_30d"],
    "win_ios": ["dur_1d", "dur_7d", "dur_30d"],
    "super_admin": ["qr", "manager", "feature_editor", "plan_editor", "broadcast"],
    "qr": ["change_qr", "custom_qr", "edit_qr_text", "reset_qr"],
    "manager": ["upload_link", "add_key", "delete_key", "stock_mgr", "add_single", "add_bulk", "del_single", "del_all", "del_platform"],
}

DURATION_FEATURE_KEYS = {
    "5 Hour": "dur_5h",
    "1 Day": "dur_1d",
    "2 Day": "dur_2d",
    "7 Day": "dur_7d",
    "30 Day": "dur_30d",
}

PRODUCT_FEATURE_KEYS = {
    "nice_nexa": "nice_nexa",
    "voltage": "voltage",
    "aurix_ios": "aurix_ios",
    "win_ios": "win_ios",
}

bot = telebot.TeleBot(TOKEN, threaded=True, num_threads=8)

# ============================================================
# MONGODB DATABASE
# ============================================================
try:
    mongo_client = MongoClient(
        MONGODB_URI,
        serverSelectionTimeoutMS=8000,
        connectTimeoutMS=8000,
        socketTimeoutMS=8000,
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
# DYNAMIC PLANS
# ============================================================
def get_default_plans_map():
    return {
        "android": [p.copy() for p in DEFAULT_ANDROID_PLANS],
        "aurix_ios": [p.copy() for p in DEFAULT_AURIX_IOS_PLANS],
        "win_ios": [p.copy() for p in DEFAULT_WIN_IOS_PLANS],
    }

def get_all_plans():
    plans_map = get_default_plans_map()
    try:
        doc = settings_collection.find_one({"_id": "custom_plans"})
        if doc and isinstance(doc.get("plans"), dict):
            for group_key in ["android", "aurix_ios", "win_ios"]:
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
        "aurix_ios": ("Aurix Ios", [(f"{p['duration']} - ₹{p['amount']}", p["duration"], p["amount"]) for p in pm["aurix_ios"]]),
        "win_ios": ("Win Ios", [(f"{p['duration']} - ₹{p['amount']}", p["duration"], p["amount"]) for p in pm["win_ios"]]),
    }

def get_android_durations():
    return [p["duration"] for p in get_all_plans()["android"]]

def get_ios_durations():
    pm = get_all_plans()
    seen = []
    for g in ["aurix_ios", "win_ios"]:
        for p in pm[g]:
            if p["duration"] not in seen:
                seen.append(p["duration"])
    return seen or ["1 Day", "7 Day", "30 Day"]

# ============================================================
# STOCK & KEY POOL HELPERS
# ============================================================
def _stock_query_for_product_or_platform(product_or_platform, duration=None):
    key = (product_or_platform or "").strip().lower()
    if key in ["nice_nexa", "voltage", "android"]:
        q = {"platform": {"$in": ["android", "nice_nexa", "voltage"]}, "status": "unused"}
    else:
        q = {"platform": key, "status": "unused"}
    if duration:
        q["duration"] = duration
    return q

def get_unused_stock_count(product_or_platform, duration=None):
    return keys_collection.count_documents(_stock_query_for_product_or_platform(product_or_platform, duration))

def find_unused_key_doc(product_or_platform, duration):
    return keys_collection.find_one(
        _stock_query_for_product_or_platform(product_or_platform, duration),
        {"id": 1, "license_key": 1, "platform": 1},
    )

def normalize_storage_platform(platform):
    p = (platform or "").strip().lower()
    if p in ["nice_nexa", "voltage", "android"]:
        return "android"
    return p

# ============================================================
# KEY GENERATOR HELPER
# ============================================================
def generate_unique_license_key(platform):
    p = (platform or "").strip().lower()
    if p == "nice_nexa":
        prefix = "R2F-NEXA"
    elif p == "voltage":
        prefix = "R2F-VOLT"
    elif p == "aurix_ios":
        prefix = "R2F-AURIX"
    elif p == "win_ios":
        prefix = "R2F-WINIOS"
    elif p == "android":
        prefix = "R2F-AND"
    else:
        prefix = "R2F-IOS"

    alphabet = string.ascii_uppercase + string.digits
    for _ in range(50):
        part1 = "".join(random.choices(alphabet, k=5))
        part2 = "".join(random.choices(alphabet, k=5))
        candidate = f"{prefix}-{part1}-{part2}"
        if not keys_collection.find_one({"license_key": candidate}):
            return candidate
    suffix = "".join(random.choices(alphabet, k=8))
    return f"{prefix}-{suffix}-{int(time.time()) % 1000}"

def create_and_store_keys(platform, duration, count=1):
    created = []
    store_plat = normalize_storage_platform(platform)
    for _ in range(max(1, min(int(count), 50))):
        key_str = generate_unique_license_key(platform)
        new_id = get_next_id("keys")
        try:
            keys_collection.insert_one({
                "id": new_id,
                "platform": store_plat,
                "duration": duration,
                "license_key": key_str,
                "status": "unused",
                "assigned_to": None,
            })
            created.append(key_str)
        except DuplicateKeyError:
            continue
    return created

# ============================================================
# DYNAMIC FEATURE SYSTEM + AUTO-SYNC + AUTO-SAVE TO APP.PY
# ============================================================
_FEATURES_CACHE = {"data": None, "expires_at": 0.0}

def save_feature_to_app_py(fkey, label=None, emoji=None, custom_emoji_id=None, clear_custom_emoji=False):
    """Bot me set kiye gaye feature emoji/name/custom_emoji_id ko app.py me auto-save karta hai."""
    try:
        file_path = os.path.abspath(__file__)
        with open(file_path, "r", encoding="utf-8") as f:
            source = f.read()

        pattern = re.compile(
            rf'(\s*"{re.escape(fkey)}"\s*:\s*\{{)(.*?)(\n\s*\}},)',
            re.DOTALL,
        )
        match = pattern.search(source)
        if not match:
            return False

        header, body, footer = match.group(1), match.group(2), match.group(3)

        if label is not None and str(label).strip():
            safe_lbl = format_first_cap(str(label)).replace("\\", "\\\\").replace('"', '\\"')
            if re.search(r'"label"\s*:', body):
                body = re.sub(r'("label"\s*:\s*)".*?"', rf'\1"{safe_lbl}"', body, count=1)
            else:
                body += f',\n        "label": "{safe_lbl}"'

        if emoji is not None:
            safe_emo = str(emoji).strip().replace("\\", "\\\\").replace('"', '\\"')
            if re.search(r'"emoji"\s*:', body):
                body = re.sub(r'("emoji"\s*:\s*)".*?"', rf'\1"{safe_emo}"', body, count=1)
            else:
                body += f',\n        "emoji": "{safe_emo}"'

        if clear_custom_emoji:
            ce_val = "None"
        elif custom_emoji_id is not None:
            cleaned_id = str(custom_emoji_id).strip().replace("\\", "\\\\").replace('"', '\\"')
            ce_val = f'"{cleaned_id}"' if cleaned_id else "None"
        else:
            ce_val = None

        if ce_val is not None:
            if re.search(r'"custom_emoji_id"\s*:', body):
                body = re.sub(
                    r'("custom_emoji_id"\s*:\s*)(".*?"|None)',
                    rf'\g<1>{ce_val}',
                    body,
                    count=1,
                )
            else:
                body += f',\n        "custom_emoji_id": {ce_val}'

        updated_source = source[: match.start()] + header + body + footer + source[match.end() :]
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(updated_source)
        return True
    except Exception as e:
        print(f"AUTO SAVE TO APP.PY ERROR ({fkey}): {e}")
        return False

def sync_app_config_to_db():
    """app.py me explicitly set kiye gaye emojis/names ko DB me sync karta hai bina saved DB values ko wipe kiye."""
    try:
        existing_doc = settings_collection.find_one({"_id": "custom_features"}) or {}
        existing_feats = existing_doc.get("features") if isinstance(existing_doc.get("features"), dict) else {}
        merged_feats = {k: v.copy() for k, v in DEFAULT_FEATURES.items()}

        for k, v in existing_feats.items():
            if k in merged_feats and isinstance(v, dict):
                merged_feats[k].update(v)

        for k, v in DEFAULT_FEATURES.items():
            if (v.get("emoji") or "").strip():
                merged_feats[k]["emoji"] = v["emoji"].strip()
            if v.get("custom_emoji_id"):
                merged_feats[k]["custom_emoji_id"] = str(v["custom_emoji_id"]).strip()

        settings_collection.update_one(
            {"_id": "custom_features"},
            {"$set": {"features": merged_feats}},
            upsert=True,
        )
        _FEATURES_CACHE["data"] = merged_feats
        _FEATURES_CACHE["expires_at"] = time.time() + 60.0

        if not settings_collection.find_one({"_id": "custom_plans"}):
            settings_collection.update_one(
                {"_id": "custom_plans"},
                {"$set": {"plans": get_default_plans_map()}},
                upsert=True,
            )
    except Exception as e:
        print(f"CONFIG SYNC ERROR: {e}")

def get_features(force_refresh=False):
    now = time.time()
    if not force_refresh and _FEATURES_CACHE["data"] is not None and now < _FEATURES_CACHE["expires_at"]:
        return _FEATURES_CACHE["data"]

    features = {k: v.copy() for k, v in DEFAULT_FEATURES.items()}
    try:
        doc = settings_collection.find_one({"_id": "custom_features"})
        if doc and isinstance(doc.get("features"), dict):
            for k, v in doc["features"].items():
                if k in features and isinstance(v, dict):
                    lbl = v.get("label")
                    emo = v.get("emoji")
                    ceid = v.get("custom_emoji_id")
                    if isinstance(lbl, str) and lbl.strip():
                        features[k]["label"] = format_first_cap(lbl)
                    if isinstance(emo, str):
                        features[k]["emoji"] = emo.strip()
                    if isinstance(ceid, str) and ceid.strip():
                        features[k]["custom_emoji_id"] = ceid.strip()
                    elif ceid is None:
                        features[k]["custom_emoji_id"] = None
    except Exception:
        pass

    _FEATURES_CACHE["data"] = features
    _FEATURES_CACHE["expires_at"] = now + 60.0
    return features

def update_feature_config(key, label=None, emoji=None, custom_emoji_id=None, clear_custom_emoji=False):
    features = {k: v.copy() for k, v in get_features().items()}
    if key not in features:
        return
    if label is not None and label.strip():
        features[key]["label"] = format_first_cap(label)
    if emoji is not None:
        features[key]["emoji"] = emoji.strip()
    if clear_custom_emoji:
        features[key]["custom_emoji_id"] = None
    elif custom_emoji_id is not None:
        cleaned_id = str(custom_emoji_id).strip()
        features[key]["custom_emoji_id"] = cleaned_id if cleaned_id else None

    settings_collection.update_one(
        {"_id": "custom_features"},
        {"$set": {"features": features}},
        upsert=True,
    )
    _FEATURES_CACHE["expires_at"] = 0.0
    save_feature_to_app_py(
        key,
        label=label,
        emoji=emoji,
        custom_emoji_id=custom_emoji_id,
        clear_custom_emoji=clear_custom_emoji,
    )

def reset_all_features():
    reset_map = {k: v.copy() for k, v in DEFAULT_FEATURES.items()}
    settings_collection.update_one(
        {"_id": "custom_features"},
        {"$set": {"features": reset_map}},
        upsert=True,
    )
    _FEATURES_CACHE["expires_at"] = 0.0
    for k, v in reset_map.items():
        save_feature_to_app_py(
            k,
            label=v.get("label"),
            emoji=v.get("emoji"),
            custom_emoji_id=v.get("custom_emoji_id"),
            clear_custom_emoji=(v.get("custom_emoji_id") is None),
        )

def feat_cfg(key):
    default_item = DEFAULT_FEATURES.get(key, {"label": format_first_cap(key.replace("_", " ")), "emoji": "", "custom_emoji_id": None})
    cfg = get_features().get(key, default_item).copy()
    cfg["label"] = format_first_cap(cfg.get("label", ""))
    cfg["emoji"] = (cfg.get("emoji") or "").strip()
    return cfg

def feat_text(key):
    f = feat_cfg(key)
    return join_emoji_label(f["emoji"], f["label"])

def feat_emoji(key):
    return feat_cfg(key)["emoji"]

def feat_label(key):
    return feat_cfg(key)["label"]

def feat_custom_id(key):
    return feat_cfg(key).get("custom_emoji_id")

def dur_feat(duration_str):
    fkey = DURATION_FEATURE_KEYS.get(duration_str)
    if fkey:
        return feat_cfg(fkey)
    return {"label": format_first_cap(duration_str), "emoji": feat_emoji("dur_1d"), "custom_emoji_id": feat_custom_id("dur_1d")}

def product_feat(prod_key):
    fkey = PRODUCT_FEATURE_KEYS.get(prod_key, prod_key)
    return feat_cfg(fkey)

def is_order_cancel_text(text):
    cleaned = (text or "").strip().lower()
    if not cleaned:
        return False
    if cleaned == "order cancel" or "order cancel" in cleaned:
        return True
    cfg = feat_cfg("order_cancel")
    lbl = format_first_cap(cfg.get("label", "Order Cancel")).lower()
    emo = (cfg.get("emoji") or "").strip().lower()
    full_btn = join_emoji_label(emo, lbl)
    return cleaned in {lbl, full_btn}

def find_feature_key_by_button_text(text):
    cleaned = (text or "").strip()
    if not cleaned:
        return None
    if is_order_cancel_text(cleaned):
        return "order_cancel"
    features = get_features()
    for k, cfg in features.items():
        lbl = format_first_cap(cfg["label"])
        full_btn = join_emoji_label(cfg.get("emoji"), lbl)
        if cleaned.lower() in [full_btn.lower(), lbl.lower(), cfg["label"].lower()]:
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
            if emo_char:
                results.append((emo_char, str(ent.custom_emoji_id)))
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
        emo_char = utf16_bytes[start_byte:end_byte].decode("utf-16-le", errors="ignore")
        if not emo_char:
            continue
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

def render_template_and_entities(template_str, token_map=None, context_vars=None):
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
    return rendered, entities

def collect_all_feature_bindings(extra_bindings=None):
    bindings = []
    seen = set()
    feats = get_features()
    for _, cfg in feats.items():
        emo = (cfg.get("emoji") or "").strip()
        ceid = cfg.get("custom_emoji_id")
        if emo and ceid and (emo, str(ceid)) not in seen:
            seen.add((emo, str(ceid)))
            bindings.append((emo, str(ceid)))
    for emo, ceid in (extra_bindings or []):
        if emo and ceid and (emo, str(ceid)) not in seen:
            seen.add((emo, str(ceid)))
            bindings.append((emo, str(ceid)))
    return bindings

def send_formatted_with_custom_emojis(chat_id, text, emoji_bindings=None, reply_markup=None, parse_mode=None):
    all_bindings = collect_all_feature_bindings(emoji_bindings)
    if all_bindings and text:
        clean_text = text.replace("*", "").replace("`", "")
        rebuilt_entities = []
        utf16_clean = clean_text.encode("utf-16-le")
        for emo_str, ceid in all_bindings:
            if not emo_str or not ceid:
                continue
            emo_utf16 = emo_str.encode("utf-16-le")
            emo_len_units = len(emo_utf16) // 2
            search_pos_bytes = 0
            while True:
                idx = utf16_clean.find(emo_utf16, search_pos_bytes)
                if idx == -1:
                    break
                if idx % 2 == 0:
                    rebuilt_entities.append(
                        types.MessageEntity(
                            type="custom_emoji",
                            offset=idx // 2,
                            length=emo_len_units,
                            custom_emoji_id=str(ceid),
                        )
                    )
                search_pos_bytes = idx + len(emo_utf16)

        return bot.send_message(
            chat_id,
            clean_text,
            entities=rebuilt_entities if rebuilt_entities else None,
            reply_markup=reply_markup,
        )

    return bot.send_message(
        chat_id,
        text,
        parse_mode=parse_mode,
        reply_markup=reply_markup,
    )

def send_photo_with_custom_emojis(chat_id, photo, caption="", emoji_bindings=None, extra_entities=None, reply_markup=None):
    all_bindings = collect_all_feature_bindings(emoji_bindings)
    clean_caption = (caption or "").replace("*", "").replace("`", "")
    rebuilt_entities = list(extra_entities or [])

    if all_bindings and clean_caption:
        utf16_clean = clean_caption.encode("utf-16-le")
        for emo_str, ceid in all_bindings:
            if not emo_str or not ceid:
                continue
            emo_utf16 = emo_str.encode("utf-16-le")
            emo_len_units = len(emo_utf16) // 2
            search_pos_bytes = 0
            while True:
                idx = utf16_clean.find(emo_utf16, search_pos_bytes)
                if idx == -1:
                    break
                if idx % 2 == 0:
                    rebuilt_entities.append(
                        types.MessageEntity(
                            type="custom_emoji",
                            offset=idx // 2,
                            length=emo_len_units,
                            custom_emoji_id=str(ceid),
                        )
                    )
                search_pos_bytes = idx + len(emo_utf16)

    if rebuilt_entities:
        return bot.send_photo(
            chat_id=chat_id,
            photo=photo,
            caption=clean_caption,
            caption_entities=rebuilt_entities,
            reply_markup=reply_markup,
        )

    return bot.send_photo(
        chat_id=chat_id,
        photo=photo,
        caption=caption,
        reply_markup=reply_markup,
    )

# ============================================================
# CUSTOM QR TEXT + MULTIPLE PREMIUM EMOJIS CONFIG HELPERS
# ============================================================
def get_qr_config():
    cfg = {
        "text_template": DEFAULT_QR_TEXT_TEMPLATE,
        "token_map": [],
    }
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
        {
            "$set": {
                "text_template": template_str,
                "token_map": token_map or [],
            }
        },
        upsert=True,
    )

def reset_qr_customization():
    loaders_collection.delete_one({"loader_key": "qr_custom_config"})
    loaders_collection.delete_one({"loader_key": "static_upi_qr"})

def build_qr_caption(amount, platform, plan_display, order_ref="", upi_vpa=UPI_ID):
    qcfg = get_qr_config()
    ctx = {
        "amount": amount,
        "platform": format_first_cap(platform),
        "plan": plan_display,
        "upi_id": upi_vpa or UPI_ID,
        "upi_name": UPI_NAME,
        "owner": OWNER_USERNAME,
        "order_id": "",
    }
    rendered, custom_ents = render_template_and_entities(
        qcfg["text_template"],
        token_map=qcfg.get("token_map") or [],
        context_vars=ctx,
    )
    bindings = []
    for item in (qcfg.get("token_map") or []):
        if isinstance(item, (list, tuple)) and len(item) >= 3:
            bindings.append((item[1], str(item[2])))
    return rendered, bindings, custom_ents

def build_copy_key_button(license_key):
    try:
        copy_obj = types.CopyTextButton(text=license_key)
        return types.InlineKeyboardButton(text="Copy Key", copy_text=copy_obj)
    except Exception:
        return types.InlineKeyboardButton(text="Copy Key", callback_data=f"copykey_{license_key}")

def get_how_to_buy_text():
    return (
        f"{feat_text('how_to_buy')}\n\n"
        f"Tap {feat_text('purchase')}.\n\n"
        f"Select your product ({feat_label('nice_nexa')}, {feat_label('voltage')}, {feat_label('aurix_ios')}, {feat_label('win_ios')}).\n\n"
        "Choose your preferred plan.\n\n"
        f"Scan the {feat_label('qr')} code and pay the exact amount within 5 minutes.\n\n"
        "Payment completes and verifies automatically — no screenshot or UTR needed.\n\n"
        "Once verified, your License Key is delivered automatically to your Telegram chat.\n\n"
        f"Need Help? {feat_text('contact_owner')}: @{OWNER_USERNAME}"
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
# HELPER: PARSE DURATION TO SECONDS
# ============================================================
def parse_duration_seconds(duration_str):
    try:
        cleaned = duration_str.strip().lower()
        parts = cleaned.split()
        num = float(parts[0])
        unit = parts[1]
        if "min" in unit:
            return int(num * 60)
        if "hour" in unit or "hr" in unit:
            return int(num * 3600)
        if "day" in unit:
            return int(num * 86400)
        if "week" in unit:
            return int(num * 7 * 86400)
        if "month" in unit:
            return int(num * 30 * 86400)
    except Exception:
        pass
    return 86400

# ============================================================
# HELPER: LOAD FONT & RENDER STYLED QR CARD BACKGROUND
# ============================================================
def _load_font(size, bold=False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/system/fonts/Roboto-Bold.ttf" if bold else "/system/fonts/Roboto-Regular.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    return ImageFont.load_default()

def _draw_rounded_rect(draw, xy, radius, fill=None, outline=None, width=1):
    x0, y0, x1, y1 = xy
    radius = max(0, min(int(radius), int((x1 - x0) / 2), int((y1 - y0) / 2)))
    if hasattr(draw, "rounded_rectangle"):
        draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill, outline=outline, width=width)
        return
    if fill is not None:
        draw.rectangle([x0 + radius, y0, x1 - radius, y1], fill=fill)
        draw.rectangle([x0, y0 + radius, x1, y1 - radius], fill=fill)
        for cx, cy in [(x0 + radius, y0 + radius), (x1 - radius, y0 + radius), (x0 + radius, y1 - radius), (x1 - radius, y1 - radius)]:
            draw.pieslice([cx - radius, cy - radius, cx + radius, cy + radius], 0, 360, fill=fill)
    if outline is not None:
        draw.rectangle([x0, y0, x1, y1], outline=outline, width=width)

def _extract_qr_matrix(upi_url, qr_source=None):
    if HAS_QRCODE:
        qr_obj = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=0,
        )
        qr_obj.add_data(upi_url)
        qr_obj.make(fit=True)
        matrix = qr_obj.get_matrix()
        if matrix and len(matrix) > 0:
            return matrix

    if isinstance(qr_source, str) and qr_source.startswith("http"):
        try:
            resp = requests.get(qr_source, timeout=5)
            if resp.status_code == 200:
                img = Image.open(io.BytesIO(resp.content)).convert("L")
                return img
        except Exception:
            pass
    return None

def build_qr_payload(upi_url, tag="qr", panel_title="UPI QR", amount_val=None, qr_source=None):
    try:
        card_w, card_h = 540, 660
        canvas = Image.new("RGB", (card_w, card_h), (12, 17, 29))
        draw = ImageDraw.Draw(canvas)

        _draw_rounded_rect(draw, (14, 14, card_w - 14, card_h - 14), radius=24, fill=(17, 24, 39), outline=(44, 59, 88), width=2)

        header_box = (30, 30, card_w - 30, 118)
        _draw_rounded_rect(draw, header_box, radius=14, fill=(22, 31, 51), outline=(56, 76, 115), width=2)

        font_title = _load_font(20, bold=True)
        font_price = _load_font(23, bold=True)
        font_badge = _load_font(13, bold=True)
        font_footer = _load_font(13, bold=True)

        clean_panel = (panel_title or "UPI QR").strip().upper()
        try:
            amt_float = float(amount_val) if amount_val is not None else None
        except Exception:
            amt_float = None

        if amt_float is not None and amt_float > 0:
            price_str = f"INR {amt_float:.2f}"
        else:
            price_str = "UPI PAYMENT"

        draw.text((48, 44), clean_panel[:34], fill=(226, 234, 248), font=font_title)
        draw.text((48, 76), price_str, fill=(248, 250, 252), font=font_price)

        badge_txt = "UPI QR"
        b_left, b_top, b_right, b_bottom = draw.textbbox((0, 0), badge_txt, font=font_badge)
        bw = (b_right - b_left) + 22
        bh = (b_bottom - b_top) + 10
        bx1 = card_w - 46
        bx0 = bx1 - bw
        by0 = 44
        by1 = by0 + bh
        _draw_rounded_rect(draw, (bx0, by0, bx1, by1), radius=bh // 2, fill=(16, 140, 74))
        draw.text((bx0 + 11, by0 + 4), badge_txt, fill=(236, 253, 245), font=font_badge)

        qr_box = (30, 134, card_w - 30, 586)
        _draw_rounded_rect(draw, qr_box, radius=18, fill=(255, 255, 255), outline=(99, 102, 241), width=3)

        br_color = (92, 77, 219)
        br_len = 28
        br_thick = 5
        inset = 14
        qx0, qy0, qx1, qy1 = qr_box[0] + inset, qr_box[1] + inset, qr_box[2] - inset, qr_box[3] - inset

        draw.line([(qx0, qy0), (qx0 + br_len, qy0)], fill=br_color, width=br_thick)
        draw.line([(qx0, qy0), (qx0, qy0 + br_len)], fill=br_color, width=br_thick)
        draw.line([(qx1 - br_len, qy0), (qx1, qy0)], fill=br_color, width=br_thick)
        draw.line([(qx1, qy0), (qx1, qy0 + br_len)], fill=br_color, width=br_thick)
        draw.line([(qx0, qy1 - br_len), (qx0, qy1)], fill=br_color, width=br_thick)
        draw.line([(qx0, qy1), (qx0 + br_len, qy1)], fill=br_color, width=br_thick)
        draw.line([(qx1 - br_len, qy1), (qx1, qy1)], fill=br_color, width=br_thick)
        draw.line([(qx1, qy1 - br_len), (qx1, qy1)], fill=br_color, width=br_thick)

        qr_area_size = 380
        qr_x = (card_w - qr_area_size) // 2
        qr_y = (qr_box[1] + qr_box[3] - qr_area_size) // 2

        matrix_or_img = _extract_qr_matrix(upi_url, qr_source=qr_source)
        if isinstance(matrix_or_img, list) and len(matrix_or_img) > 0:
            n = len(matrix_or_img)
            cell = qr_area_size / float(n)
            for r in range(n):
                for c in range(n):
                    if matrix_or_img[r][c]:
                        x_a = int(round(qr_x + c * cell))
                        y_a = int(round(qr_y + r * cell))
                        x_b = int(round(qr_x + (c + 1) * cell))
                        y_b = int(round(qr_y + (r + 1) * cell))
                        draw.rectangle([x_a, y_a, x_b, y_b], fill=(12, 16, 26))
        elif isinstance(matrix_or_img, Image.Image):
            resized = matrix_or_img.resize((qr_area_size, qr_area_size), Image.Resampling.NEAREST).convert("RGB")
            canvas.paste(resized, (qr_x, qr_y))
        elif HAS_QRCODE:
            raw_qr = qrcode.make(upi_url).convert("RGB").resize((qr_area_size, qr_area_size), Image.Resampling.NEAREST)
            canvas.paste(raw_qr, (qr_x, qr_y))

        footer_box = (30, 600, card_w - 30, 634)
        _draw_rounded_rect(draw, footer_box, radius=10, fill=(21, 29, 48), outline=(44, 59, 88), width=1)
        footer_txt = "GPAY  |  PHONEPE  |  PAYTM  |  BHIM  |  AUTO VERIFY"
        f_left, f_top, f_right, f_bottom = draw.textbbox((0, 0), footer_txt, font=font_footer)
        fx = (card_w - (f_right - f_left)) // 2
        fy = (footer_box[1] + footer_box[3] - (f_bottom - f_top)) // 2
        draw.text((fx, fy), footer_txt, fill=(148, 163, 184), font=font_footer)

        bio = io.BytesIO()
        canvas.save(bio, format="PNG")
        bio.seek(0)
        bio.name = f"{tag}.png"
        return bio
    except Exception:
        if HAS_QRCODE:
            qr_img = qrcode.make(upi_url)
            bio = io.BytesIO()
            qr_img.save(bio, format="PNG")
            bio.seek(0)
            bio.name = f"{tag}.png"
            return bio
        return f"https://api.qrserver.com/v1/create-qr-code/?size=300x300&data={urllib.parse.quote(upi_url)}"

# ============================================================
# FAMGATEWAY API CLIENT (CREATE ORDER + VERIFY PAYMENT)
# ============================================================
def _fam_headers():
    return {
        "Content-Type": "application/json",
        "X-Api-Key": FAM_API_KEY,
        "Authorization": f"Bearer {FAM_API_KEY}",
    }

def famgateway_create_order(amount, customer_name="User"):
    if not FAM_API_KEY or FAM_API_KEY == "FAMPE API KEY":
        raise RuntimeError("FAM_API_KEY set nahi hai. 'FAMPE API KEY' ki jagah apni API key dalein.")

    url = f"{FAMGATEWAY_BASE_URL}/api/create-order"
    payload = {
        "api_key": FAM_API_KEY,
        "amount": float(amount),
        "customer_name": str(customer_name or "User"),
    }
    resp = requests.post(url, headers=_fam_headers(), json=payload, timeout=7)
    resp.raise_for_status()

    body = resp.json()
    d = body.get("data") if isinstance(body.get("data"), dict) else {}
    if body.get("status") != "success" or not d.get("order_id"):
        raise RuntimeError(f"FamGateway create-order response invalid: {body}")

    return {
        "gateway_order_id": str(d["order_id"]),
        "qr_url": d.get("qr_url"),
        "checkout_url": d.get("checkout_url"),
        "upi_intent": d.get("upi_intent"),
        "payable_amount": d.get("payable_amount", amount),
        "upi_id": d.get("upi_id") or UPI_ID,
        "expires_at_ist": d.get("expires_at_ist"),
    }

def famgateway_verify_order(gateway_order_id):
    if not gateway_order_id or not FAM_API_KEY or FAM_API_KEY == "FAMPE API KEY":
        return None

    url = f"{FAMGATEWAY_BASE_URL}/api/verify-order.php"
    try:
        resp = requests.get(
            url,
            headers={"X-Api-Key": FAM_API_KEY, "Authorization": f"Bearer {FAM_API_KEY}"},
            params={"api_key": FAM_API_KEY, "order_id": str(gateway_order_id)},
            timeout=5,
        )
        if resp.status_code != 200:
            return None

        body = resp.json()
        d = body.get("data") if isinstance(body.get("data"), dict) else body
        status_val = str(body.get("status") or d.get("status") or "").strip().lower()
        if status_val == "success":
            return {
                "utr": d.get("utr") or body.get("utr") or "",
                "sender_name": d.get("sender_name") or body.get("sender_name") or "",
                "amount": d.get("amount") or body.get("amount") or "",
            }
        return None
    except Exception:
        return None

# ============================================================
# HELPER: SETUP LINKS PER PRODUCT / PLATFORM (ONLY BOT-CONFIGURED)
# ============================================================
def get_setup_link(target_key):
    key = (target_key or "nice_nexa").strip().lower()
    candidates = [f"setup_link_{key}"]
    if key in ["nice_nexa", "voltage"]:
        candidates.append("setup_link_android")
    elif key in ["aurix_ios", "win_ios"]:
        candidates.append("setup_link_ios")
    elif key == "android":
        candidates.extend(["setup_link_nice_nexa", "setup_link_voltage"])
    elif key == "ios":
        candidates.extend(["setup_link_aurix_ios", "setup_link_win_ios"])

    for ck in candidates:
        doc = loaders_collection.find_one({"loader_key": ck})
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
            first_name = get_raw_user_name(user)
            prefix = f"{feat_emoji('support')} " if feat_emoji("support") else ""
            info_text = (
                f"{prefix}*User Ping*\n"
                f"├ *Name:* {first_name}\n"
                f"├ *Id:* `{user_id}`\n"
                f"└ *Handle:* {username}"
            )
            sent_info = send_formatted_with_custom_emojis(ADMIN_ID, info_text, parse_mode="Markdown")
            admin_reply_map[sent_info.message_id] = user_id

        sent_forward = bot.forward_message(ADMIN_ID, message.chat.id, message.id)
        admin_reply_map[sent_forward.message_id] = user_id
    except Exception as e:
        print(f"ERROR FORWARDING MESSAGE TO ADMIN: {e}")

# ============================================================
# AUTO PAYMENT VERIFICATION & KEY DELIVERY (NO SS / NO UTR)
# ============================================================
def _send_setup_info(user_id, platform, p_head, extra_b):
    setup_url = get_setup_link(platform)
    if setup_url:
        setup_markup = types.InlineKeyboardMarkup(row_width=1)
        setup_markup.add(types.InlineKeyboardButton(f"{p_head} {feat_label('setup')}".strip(), url=setup_url))
        send_formatted_with_custom_emojis(
            user_id,
            f"{feat_text('setup')} — {p_head}\n{setup_url}".strip(),
            emoji_bindings=extra_b,
            parse_mode="Markdown",
            reply_markup=setup_markup,
        )
    else:
        send_formatted_with_custom_emojis(
            user_id,
            f"{feat_text('setup')} — {p_head}\nSetup link not set yet. Contact @{OWNER_USERNAME}".strip(),
            emoji_bindings=extra_b,
            parse_mode="Markdown",
        )

def auto_fulfill_order(order_id, chat_id=None, qr_msg_id=None, payment_info=None):
    locked_order = orders_collection.find_one_and_update(
        {"id": order_id, "status": "pending"},
        {"$set": {"status": "processing"}},
        return_document=True,
    )
    if not locked_order:
        return False, "already_handled"

    user_id = locked_order["user_id"]
    platform = locked_order.get("platform", "nice_nexa")
    duration = locked_order["duration"]
    plan_display = locked_order.get("plan_display", duration)

    key_row = find_unused_key_doc(platform, duration)
    if not key_row:
        orders_collection.update_one({"id": order_id}, {"$set": {"status": "pending"}})
        return False, "out_of_stock"

    assigned_key = keys_collection.find_one_and_update(
        {"id": key_row["id"], "status": "unused"},
        {"$set": {"status": "used", "assigned_to": user_id, "assigned_at": time.time()}},
        return_document=True,
    )
    if not assigned_key:
        orders_collection.update_one({"id": order_id}, {"$set": {"status": "pending"}})
        return False, "key_taken"

    orders_collection.update_one({"id": order_id}, {"$set": {"status": "approved"}})

    st = user_states.get(user_id)
    target_qr_id = qr_msg_id or (st.get("qr_msg_id") if st and st.get("order_id") == order_id else None)
    target_chat_id = chat_id or user_id
    if st and st.get("order_id") == order_id:
        user_states.pop(user_id, None)

    if target_qr_id:
        try:
            bot.delete_message(target_chat_id, target_qr_id)
        except Exception:
            pass

    license_key = assigned_key["license_key"]
    key_markup = types.InlineKeyboardMarkup(row_width=1)
    key_markup.add(build_copy_key_button(license_key))

    pf = product_feat(platform)
    p_head = join_emoji_label(pf.get("emoji"), pf.get("label"))
    mk_prefix = f"{feat_emoji('my_keys')} " if feat_emoji("my_keys") else ""
    extra_b = build_duration_emoji_bindings(duration)
    if pf.get("emoji") and pf.get("custom_emoji_id"):
        extra_b.append((pf["emoji"], pf["custom_emoji_id"]))

    send_formatted_with_custom_emojis(
        user_id,
        f"{mk_prefix}*Payment Approved*\n"
        f"├ *Product:* *{p_head}*\n"
        f"├ *Plan:* *{plan_display}*\n"
        f"└ *Key:* `{license_key}`\n\n"
        f"{feat_text('contact_owner')} @{OWNER_USERNAME}".strip(),
        emoji_bindings=extra_b,
        parse_mode="Markdown",
        reply_markup=key_markup,
    )
    _send_setup_info(user_id, platform, p_head, extra_b)
    return True, license_key

def auto_payment_poller(chat_id, user_id, order_id, gateway_order_id, qr_msg_id=None):
    deadline = time.time() + 300
    while time.time() < deadline:
        time.sleep(5)
        row = orders_collection.find_one({"id": order_id}, {"status": 1})
        if not row or row.get("status") != "pending":
            return
        paid_info = famgateway_verify_order(gateway_order_id)
        if paid_info:
            ok, result = auto_fulfill_order(
                order_id,
                chat_id=chat_id,
                qr_msg_id=qr_msg_id,
                payment_info=paid_info,
            )
            if ok:
                mk_prefix = f"{feat_emoji('my_keys')} " if feat_emoji("my_keys") else ""
                send_formatted_with_custom_emojis(
                    ADMIN_ID,
                    f"{mk_prefix}*Payment Approved*\n"
                    f"├ User: `{user_id}`\n"
                    f"└ Key: `{result}`",
                    parse_mode="Markdown",
                )
            return

# ============================================================
# BACKGROUND WORKER (AUTO DELETE EXPIRED QR AFTER 5 MIN)
# ============================================================
def send_timeout_failed_message(chat_id, user_id, order_id, qr_msg_id=None):
    time.sleep(300)
    try:
        row = orders_collection.find_one({"id": order_id}, {"status": 1})
        if row and row.get("status") in ["pending", "pending_admin"]:
            orders_collection.update_one({"id": order_id}, {"$set": {"status": "expired"}})
            target_qr_id = qr_msg_id
            st = user_states.get(user_id)
            if st and st.get("order_id") == order_id:
                if st.get("qr_msg_id"):
                    target_qr_id = st["qr_msg_id"]
                user_states.pop(user_id, None)

            if target_qr_id:
                try:
                    bot.delete_message(chat_id, target_qr_id)
                except Exception:
                    pass

            try:
                oc_prefix = f"{feat_emoji('order_cancel')} " if feat_emoji("order_cancel") else ""
                send_formatted_with_custom_emojis(
                    chat_id,
                    f"{oc_prefix}Time Expired (QR Auto Deleted)\n@{OWNER_USERNAME}",
                    parse_mode="Markdown",
                    reply_markup=get_main_menu_keyboard(user_id),
                )
            except Exception:
                pass
    except Exception as e:
        print(f"TIMEOUT WORKER ERROR: {e}")

# ============================================================
# KEYBOARDS (2 OPTIONS PER ROW + FIRST LETTER CAPITAL)
# ============================================================
def build_reply_keyboard_button(feat_key):
    f = feat_cfg(feat_key)
    label_cap = format_first_cap(f["label"])
    emo = (f.get("emoji") or "").strip()
    custom_id = f.get("custom_emoji_id")
    if custom_id:
        try:
            return types.KeyboardButton(
                text=label_cap,
                icon_custom_emoji_id=str(custom_id),
            )
        except TypeError:
            btn = types.KeyboardButton(text=join_emoji_label(emo, label_cap))
            try:
                btn.icon_custom_emoji_id = str(custom_id)
            except Exception:
                pass
            return btn
    return types.KeyboardButton(
        text=join_emoji_label(emo, label_cap)
    )

def add_line_by_line_rows(markup, keys_list):
    for i in range(0, len(keys_list), 2):
        pair = keys_list[i:i + 2]
        buttons = [build_reply_keyboard_button(k) for k in pair]
        markup.row(*buttons)

def get_main_menu_keyboard(user_id=None):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    main_keys = [
        "purchase",
        "my_keys",
        "how_to_buy",
        "setup",
        "live_stock",
        "support",
    ]
    if user_id == ADMIN_ID:
        main_keys.extend(["super_admin", "broadcast", "gen_key"])
    add_line_by_line_rows(markup, main_keys)
    return markup

def get_direct_products_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["nice_nexa", "voltage", "aurix_ios", "win_ios", "back"])
    return markup

def get_setup_products_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["nice_nexa", "voltage", "aurix_ios", "win_ios", "back"])
    return markup

def get_super_admin_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["qr", "manager", "feature_editor", "plan_editor", "back"])
    return markup

def get_unified_loader_manager_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["upload_link", "add_key", "delete_key", "stock_mgr", "back"])
    return markup

def get_manager_key_targets_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["android", "aurix_ios", "win_ios", "back"])
    return markup

def get_qr_manager_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["change_qr", "custom_qr", "edit_qr_text", "reset_qr", "back"])
    return markup

def get_delete_options_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["del_single", "del_all", "del_platform", "back"])
    return markup

def get_durations_reply_keyboard(durations):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    d_keys = [DURATION_FEATURE_KEYS[d] for d in durations if d in DURATION_FEATURE_KEYS]
    add_line_by_line_rows(markup, d_keys + ["back"])
    return markup

def get_key_method_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["add_single", "add_bulk", "back"])
    return markup

def get_support_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["contact_owner", "back"])
    return markup

def get_back_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["back"])
    return markup

def get_payment_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["order_cancel"])
    return markup

# ============================================================
# PRIORITY ORDER CANCEL HANDLER (WORKS IN ANY STATE)
# ============================================================
@bot.message_handler(
    func=lambda message: is_order_cancel_text(message.text),
    content_types=["text"],
)
def handle_cancel_button(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return

    state = user_states.pop(user_id, None) or {}
    qr_msg_id = state.get("qr_msg_id")
    if qr_msg_id:
        try:
            bot.delete_message(message.chat.id, qr_msg_id)
        except Exception:
            pass

    order_id = state.get("order_id")
    if order_id is not None:
        try:
            orders_collection.delete_one({"id": order_id, "user_id": user_id})
        except Exception:
            try:
                orders_collection.delete_one({"id": order_id})
            except Exception:
                pass
    else:
        try:
            orders_collection.delete_many({"user_id": user_id, "status": {"$in": ["pending", "pending_admin"]}})
        except Exception:
            pass

    send_formatted_with_custom_emojis(
        message.chat.id,
        f"*{feat_text('order_cancel')}*",
        parse_mode="Markdown",
        reply_markup=get_main_menu_keyboard(user_id),
    )

# ============================================================
# DIRECT PRODUCT PLAN SENDERS & LIVE STOCK / PRICE LIST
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
        emo = (cf.get("emoji") or "").strip()
        ceid = cf.get("custom_emoji_id")
        if emo and ceid and (emo, str(ceid)) not in seen:
            seen.add((emo, str(ceid)))
            bindings.append((emo, str(ceid)))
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

def format_inline_plan_title(df, amount, stock_tag):
    head = join_emoji_label(df.get("emoji"), df.get("label"))
    return f"{head} - ₹{amount} ({stock_tag})".strip()

def send_android_product_plans_inline(chat_id, prod_key="nice_nexa"):
    pf = product_feat(prod_key)
    p_head = join_emoji_label(pf.get("emoji"), pf.get("label"))
    markup = types.InlineKeyboardMarkup(row_width=1)
    plan_tuples = get_android_plans_tuples()
    extra_bindings = build_all_plan_emoji_bindings([dur for _, dur, _ in plan_tuples])
    if pf.get("emoji") and pf.get("custom_emoji_id"):
        extra_bindings.append((pf["emoji"], pf["custom_emoji_id"]))

    for _, duration, amount in plan_tuples:
        df = dur_feat(duration)
        stock_count = get_unused_stock_count(prod_key, duration)
        stock_tag = f"Stock: {stock_count}" if stock_count > 0 else "Out Of Stock"
        button_title = format_inline_plan_title(df, amount, stock_tag)
        cb_duration = duration.replace(" ", "_")
        markup.add(
            types.InlineKeyboardButton(
                button_title,
                callback_data=f"plan_{prod_key}_{cb_duration}_{amount}",
            )
        )
    p_prefix = f"{feat_emoji('purchase')} " if feat_emoji("purchase") else ""
    send_formatted_with_custom_emojis(
        chat_id,
        f"{p_head} — Plans\n{p_prefix}Choose a duration below:".strip(),
        emoji_bindings=extra_bindings,
        reply_markup=markup,
        parse_mode="Markdown",
    )

def send_single_ios_product_plans_inline(chat_id, prod_key):
    ios_map = get_ios_loader_plans_map()
    if prod_key not in ios_map:
        return
    loader_title, plans = ios_map[prod_key]
    pf = product_feat(prod_key)
    p_head = join_emoji_label(pf.get("emoji"), pf.get("label") or format_first_cap(loader_title))

    extra_bindings = []
    if pf.get("emoji") and pf.get("custom_emoji_id"):
        extra_bindings.append((pf["emoji"], pf["custom_emoji_id"]))
    for emo, ceid in build_all_plan_emoji_bindings([dur for _, dur, _ in plans]):
        if (emo, ceid) not in extra_bindings:
            extra_bindings.append((emo, ceid))

    markup = types.InlineKeyboardMarkup(row_width=1)
    for _, duration, amount in plans:
        df = dur_feat(duration)
        stock_count = get_unused_stock_count(prod_key, duration)
        stock_tag = f"Stock: {stock_count}" if stock_count > 0 else "Out Of Stock"
        d_head = join_emoji_label(df.get("emoji"), df.get("label"))
        btn_text = f"{pf.get('label') or format_first_cap(loader_title)} • {d_head} - ₹{amount} ({stock_tag})".strip()
        cb_dur = duration.replace(" ", "_")
        markup.add(
            types.InlineKeyboardButton(
                btn_text,
                callback_data=f"plan_{prod_key}_{cb_dur}_{amount}",
            )
        )
    p_prefix = f"{feat_emoji('purchase')} " if feat_emoji("purchase") else ""
    send_formatted_with_custom_emojis(
        chat_id,
        f"{p_head} — Plans\n{p_prefix}Select a duration / plan:".strip(),
        emoji_bindings=extra_bindings,
        reply_markup=markup,
        parse_mode="Markdown",
    )

def send_live_stock_and_prices(chat_id):
    extra_bindings = []
    lines = [f"{feat_text('live_stock')} & Prices\n".strip()]

    for prod_key in ["nice_nexa", "voltage"]:
        pf = product_feat(prod_key)
        if pf.get("emoji") and pf.get("custom_emoji_id"):
            extra_bindings.append((pf["emoji"], pf["custom_emoji_id"]))
        lines.append(join_emoji_label(pf.get("emoji"), pf.get("label")))
        for _, duration, amount in get_android_plans_tuples():
            df = dur_feat(duration)
            if df.get("emoji") and df.get("custom_emoji_id"):
                extra_bindings.append((df["emoji"], df["custom_emoji_id"]))
            cnt = get_unused_stock_count(prod_key, duration)
            status_txt = f"{cnt} Keys" if cnt > 0 else "Out Of Stock"
            row_head = join_emoji_label(df.get("emoji"), df.get("label"))
            lines.append(f"  {row_head} — ₹{amount} ({status_txt})")
        lines.append("")

    ios_map = get_ios_loader_plans_map()
    for prod_key in ["aurix_ios", "win_ios"]:
        loader_title, plans = ios_map[prod_key]
        pf = product_feat(prod_key)
        if pf.get("emoji") and pf.get("custom_emoji_id"):
            extra_bindings.append((pf["emoji"], pf["custom_emoji_id"]))
        lines.append(join_emoji_label(pf.get("emoji"), pf.get("label") or format_first_cap(loader_title)))
        for _, duration, amount in plans:
            df = dur_feat(duration)
            if df.get("emoji") and df.get("custom_emoji_id"):
                extra_bindings.append((df["emoji"], df["custom_emoji_id"]))
            cnt = get_unused_stock_count(prod_key, duration)
            status_txt = f"{cnt} Keys" if cnt > 0 else "Out Of Stock"
            row_head = join_emoji_label(df.get("emoji"), df.get("label"))
            lines.append(f"  {row_head} — ₹{amount} ({status_txt})")
        lines.append("")

    send_formatted_with_custom_emojis(
        chat_id,
        "\n".join(lines).strip(),
        emoji_bindings=extra_bindings,
        parse_mode="Markdown",
    )

# ============================================================
# START COMMAND (WELCOME TO R2F OFFICIAL)
# ============================================================
@bot.message_handler(commands=["start"])
def send_welcome(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return

    user_states.pop(user_id, None)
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
    mm_prefix = f"{feat_emoji('main_menu')} " if feat_emoji("main_menu") else ""
    p_prefix = f"{feat_emoji('purchase')} " if feat_emoji("purchase") else ""
    mk_prefix = f"{feat_emoji('my_keys')} " if feat_emoji("my_keys") else ""
    su_prefix = f"{feat_emoji('setup')} " if feat_emoji("setup") else ""

    welcome_text = (
        f"{mm_prefix}Welcome to {BRAND_NAME}\n\n"
        f"{p_prefix}Browse {feat_label('nice_nexa')}, {feat_label('voltage')}, {feat_label('aurix_ios')} & {feat_label('win_ios')}\n"
        f"{mk_prefix}Instant UPI QR & auto key delivery\n"
        f"{su_prefix}Direct setup links & support @{OWNER_USERNAME}\n\n"
        f"Tap a button below to begin:"
    )
    send_formatted_with_custom_emojis(
        message.chat.id,
        welcome_text,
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
        sa_prefix = f"{feat_emoji('super_admin')} " if feat_emoji("super_admin") else ""
        send_formatted_with_custom_emojis(message.chat.id, f"{sa_prefix}/block <id>", parse_mode="Markdown")
        return
    target_id = int(parts[1])
    if target_id == ADMIN_ID:
        sa_prefix = f"{feat_emoji('super_admin')} " if feat_emoji("super_admin") else ""
        send_formatted_with_custom_emojis(message.chat.id, f"{sa_prefix}Admin Protected", parse_mode="Markdown")
        return
    blocked_collection.update_one({"user_id": target_id}, {"$set": {"user_id": target_id}}, upsert=True)
    oc_prefix = f"{feat_emoji('order_cancel')} " if feat_emoji("order_cancel") else ""
    send_formatted_with_custom_emojis(message.chat.id, f"{oc_prefix}User Blocked", parse_mode="Markdown")

@bot.message_handler(commands=["unblock"])
def cmd_unblock_user(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").strip().split()
    if len(parts) < 2 or not parts[1].isdigit():
        sa_prefix = f"{feat_emoji('super_admin')} " if feat_emoji("super_admin") else ""
        send_formatted_with_custom_emojis(message.chat.id, f"{sa_prefix}/unblock <id>", parse_mode="Markdown")
        return
    target_id = int(parts[1])
    res = blocked_collection.delete_one({"user_id": target_id})
    if res.deleted_count > 0:
        mk_prefix = f"{feat_emoji('my_keys')} " if feat_emoji("my_keys") else ""
        send_formatted_with_custom_emojis(message.chat.id, f"{mk_prefix}User Unblocked", parse_mode="Markdown")
    else:
        sp_prefix = f"{feat_emoji('support')} " if feat_emoji("support") else ""
        send_formatted_with_custom_emojis(message.chat.id, f"{sp_prefix}Not Found", parse_mode="Markdown")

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

        if st_type in ["waiting_upi_qr_photo", "waiting_custom_qr_amount", "waiting_qr_text_input"]:
            user_states[ADMIN_ID] = {"type": "qr_manager"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('qr')}*",
                parse_mode="Markdown",
                reply_markup=get_qr_manager_reply_keyboard(),
            )
            return

        if st_type in ["waiting_feat_edit_choice", "waiting_feat_new_name", "waiting_feat_new_emoji", "waiting_feat_custom_emoji_id"]:
            user_states.pop(ADMIN_ID, None)
            sa_feature_editor_handler(message)
            return

        if st_type in ["waiting_plan_new_price", "waiting_plan_new_duration"]:
            group_key = state.get("group_key", "android")
            user_states.pop(ADMIN_ID, None)
            send_plan_group_panel(message.chat.id, group_key)
            return

        if st_type in ["gen_key_menu", "waiting_gen_key_count"]:
            user_states.pop(ADMIN_ID, None)
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('main_menu')}*",
                parse_mode="Markdown",
                reply_markup=get_main_menu_keyboard(user_id),
            )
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
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('manager')}*",
                parse_mode="Markdown",
                reply_markup=get_unified_loader_manager_keyboard(),
            )
            return

        if st_type in ["qr_manager", "loader_manager", "feature_editor", "plan_editor"]:
            user_states.pop(ADMIN_ID, None)
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('super_admin')}*",
                parse_mode="Markdown",
                reply_markup=get_super_admin_reply_keyboard(),
            )
            return

    old_st = user_states.pop(user_id, None) or {}
    if old_st.get("qr_msg_id"):
        try:
            bot.delete_message(message.chat.id, old_st["qr_msg_id"])
        except Exception:
            pass

    send_formatted_with_custom_emojis(
        message.chat.id,
        f"*{feat_text('main_menu')}*",
        parse_mode="Markdown",
        reply_markup=get_main_menu_keyboard(user_id),
    )

# ============================================================
# DIRECT PRODUCT SELECTION (PURCHASE / SETUP)
# ============================================================
@bot.message_handler(
    func=lambda message:
        find_feature_key_by_button_text(message.text) in ["nice_nexa", "voltage", "aurix_ios", "win_ios"]
        and user_states.get(message.from_user.id, {}).get("type") in ["purchase_product", "setup_product"]
)
def handle_direct_product_button(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return
    state = user_states.get(user_id, {})
    st_type = state.get("type")
    fkey = find_feature_key_by_button_text(message.text)

    if st_type == "purchase_product":
        user_states.pop(user_id, None)
        if fkey in ["nice_nexa", "voltage"]:
            send_android_product_plans_inline(message.chat.id, prod_key=fkey)
        elif fkey in ["aurix_ios", "win_ios"]:
            send_single_ios_product_plans_inline(message.chat.id, prod_key=fkey)
        return

    if st_type == "setup_product":
        user_states.pop(user_id, None)
        target_link = get_setup_link(fkey)
        pf = product_feat(fkey)
        p_head = join_emoji_label(pf.get("emoji"), pf.get("label"))
        extra_b = [(pf["emoji"], pf["custom_emoji_id"])] if pf.get("emoji") and pf.get("custom_emoji_id") else []
        if target_link:
            markup = types.InlineKeyboardMarkup(row_width=1)
            markup.add(types.InlineKeyboardButton(f"{p_head} {feat_label('setup')}".strip(), url=target_link))
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"{feat_text('setup')} — {p_head}\n{target_link}",
                emoji_bindings=extra_b,
                reply_markup=markup,
                parse_mode="Markdown",
            )
        else:
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"{feat_text('setup')} — {p_head}\nSetup link not set yet. Contact @{OWNER_USERNAME}",
                emoji_bindings=extra_b,
                parse_mode="Markdown",
            )
        return

# ============================================================
# BROADCAST FEATURE HANDLER (ADMIN)
# ============================================================
@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "broadcast")
def broadcast_prompt(message):
    user_states[ADMIN_ID] = {"type": "waiting_broadcast_message"}
    send_formatted_with_custom_emojis(
        message.chat.id,
        f"*{feat_text('broadcast')} Message*",
        parse_mode="Markdown",
        reply_markup=get_back_reply_keyboard(),
    )

# ============================================================
# GENERATE KEY (MAIN MENU - ADMIN ONLY)
# ============================================================
def send_generate_key_home(chat_id):
    user_states[ADMIN_ID] = {"type": "gen_key_menu"}
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton(f"{feat_text('android')}", callback_data="genkey_plat_android"),
        types.InlineKeyboardButton(f"{feat_text('aurix_ios')}", callback_data="genkey_plat_aurix_ios"),
        types.InlineKeyboardButton(f"{feat_text('win_ios')}", callback_data="genkey_plat_win_ios"),
    )
    send_formatted_with_custom_emojis(
        chat_id,
        f"*{feat_text('gen_key')}*\nTarget चुनें (Nice X Nexa & Voltage / Aurix Ios / Win Ios):",
        parse_mode="Markdown",
        reply_markup=markup,
    )

@bot.message_handler(func=lambda message: find_feature_key_by_button_text(message.text) == "gen_key")
def sa_generate_key_handler(message):
    if message.from_user.id != ADMIN_ID:
        return
    send_generate_key_home(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("genkey_"))
def handle_generate_key_callback(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    payload = call.data.replace("genkey_", "", 1)

    if payload == "home":
        send_generate_key_home(call.message.chat.id)
        return

    if payload.startswith("plat_"):
        plat = payload.replace("plat_", "", 1)
        durs = get_android_durations() if plat == "android" else get_ios_durations()
        markup = types.InlineKeyboardMarkup(row_width=2)
        for d in durs:
            df = dur_feat(d)
            cb_d = d.replace(" ", "_")
            d_head = join_emoji_label(df.get("emoji"), df.get("label"))
            markup.add(
                types.InlineKeyboardButton(
                    f"{d_head} (1 Key)".strip(),
                    callback_data=f"genkey_make_{plat}_{cb_d}_1",
                ),
                types.InlineKeyboardButton(
                    f"{d_head} (Custom)".strip(),
                    callback_data=f"genkey_askcnt_{plat}_{cb_d}",
                ),
            )
        markup.add(types.InlineKeyboardButton("Back To Target", callback_data="genkey_home"))
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"*{feat_text('gen_key')} — {format_first_cap(plat.replace('_', ' '))}*\nDuration चुनें:",
            emoji_bindings=build_all_plan_emoji_bindings(durs),
            parse_mode="Markdown",
            reply_markup=markup,
        )
        return

    if payload.startswith("askcnt_"):
        rest = payload.replace("askcnt_", "", 1)
        plat = "android" if rest.startswith("android_") else ("aurix_ios" if rest.startswith("aurix_ios_") else "win_ios")
        dur = rest[len(plat) + 1:].replace("_", " ")
        user_states[ADMIN_ID] = {"type": "waiting_gen_key_count", "platform": plat, "duration": dur}
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"*{feat_text('gen_key')} ({format_first_cap(plat.replace('_', ' '))} • {dur})*\nकितनी keys generate करनी हैं? (1 से 50 तक नंबर भेजें):",
            parse_mode="Markdown",
            reply_markup=get_back_reply_keyboard(),
        )
        return

    if payload.startswith("make_"):
        rest = payload.replace("make_", "", 1)
        plat = "android" if rest.startswith("android_") else ("aurix_ios" if rest.startswith("aurix_ios_") else "win_ios")
        tail = rest[len(plat) + 1:]
        last_us = tail.rfind("_")
        dur = tail[:last_us].replace("_", " ")
        cnt = int(tail[last_us + 1:])
        created_keys = create_and_store_keys(plat, dur, cnt)
        df = dur_feat(dur)
        d_head = join_emoji_label(df.get("emoji"), df.get("label"))
        keys_formatted = "\n".join(f"`{k}`" for k in created_keys)
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"*{feat_text('gen_key')} Done*\n"
            f"├ Target: *{format_first_cap(plat.replace('_', ' '))}*\n"
            f"├ Duration: *{d_head}*\n"
            f"└ Generated (`{len(created_keys)}`):\n{keys_formatted}",
            emoji_bindings=build_duration_emoji_bindings(dur),
            parse_mode="Markdown",
            reply_markup=get_main_menu_keyboard(ADMIN_ID),
        )

# ============================================================
# SUPER ADMIN PANEL, MANAGERS & PLAN/PRICE EDITOR
# ============================================================
@bot.message_handler(func=lambda message: find_feature_key_by_button_text(message.text) == "super_admin")
def super_admin_panel(message):
    if message.from_user.id != ADMIN_ID:
        oc_prefix = f"{feat_emoji('order_cancel')} " if feat_emoji("order_cancel") else ""
        send_formatted_with_custom_emojis(message.chat.id, f"{oc_prefix}Access Denied", parse_mode="Markdown")
        return
    user_states.pop(ADMIN_ID, None)
    send_formatted_with_custom_emojis(
        message.chat.id,
        f"*{feat_text('super_admin')}*",
        parse_mode="Markdown",
        reply_markup=get_super_admin_reply_keyboard(),
    )

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "qr")
def sa_qr_manager_handler(message):
    user_states[ADMIN_ID] = {"type": "qr_manager"}
    send_formatted_with_custom_emojis(
        message.chat.id,
        f"*{feat_text('qr')}*",
        parse_mode="Markdown",
        reply_markup=get_qr_manager_reply_keyboard(),
    )

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "manager")
def sa_loader_manager_handler(message):
    user_states[ADMIN_ID] = {"type": "loader_manager"}
    send_formatted_with_custom_emojis(
        message.chat.id,
        f"*{feat_text('manager')}*",
        parse_mode="Markdown",
        reply_markup=get_unified_loader_manager_keyboard(),
    )

def send_plan_editor_home(chat_id):
    user_states[ADMIN_ID] = {"type": "plan_editor"}
    pm = get_all_plans()
    lines = [f"*{feat_text('plan_editor')}*\nकिसी भी सेक्शन को चुनें और प्लान की **Price (₹)** या **Time (Duration)** बदलें:\n"]
    for gk, title in [("android", feat_text("android")), ("aurix_ios", feat_text("aurix_ios")), ("win_ios", feat_text("win_ios"))]:
        lines.append(f"*{title}:*")
        for p in pm[gk]:
            lines.append(f"  - {p['duration']} — ₹{p['amount']}")
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton(f"{feat_text('android')} Plans".strip(), callback_data="planedit_group_android"),
        types.InlineKeyboardButton(f"{feat_text('aurix_ios')} Plans".strip(), callback_data="planedit_group_aurix_ios"),
        types.InlineKeyboardButton(f"{feat_text('win_ios')} Plans".strip(), callback_data="planedit_group_win_ios"),
        types.InlineKeyboardButton("Reset All Prices & Times", callback_data="planedit_reset_all"),
    )
    send_formatted_with_custom_emojis(
        chat_id,
        "\n".join(lines),
        parse_mode="Markdown",
        reply_markup=markup,
    )

def send_plan_group_panel(chat_id, group_key):
    pm = get_all_plans()
    if group_key not in pm:
        return
    user_states[ADMIN_ID] = {"type": "plan_editor", "group_key": group_key}
    markup = types.InlineKeyboardMarkup(row_width=1)
    for p in pm[group_key]:
        pid = p["id"]
        markup.add(
            types.InlineKeyboardButton(
                f"{p['duration']} — ₹{p['amount']} (Edit)",
                callback_data=f"planedit_item_{group_key}_{pid}",
            )
        )
    markup.add(types.InlineKeyboardButton("Back To Sections", callback_data="planedit_home"))
    send_formatted_with_custom_emojis(
        chat_id,
        f"*{feat_text('plan_editor')} — {format_first_cap(group_key.replace('_', ' '))}*\nजिस प्लान का Price या Time बदलना है उस पर टैप करें:",
        parse_mode="Markdown",
        reply_markup=markup,
    )

def send_plan_item_panel(chat_id, group_key, plan_id):
    pm = get_all_plans()
    target = next((x for x in pm.get(group_key, []) if x["id"] == plan_id), None)
    if not target:
        return
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("Change Price (₹)", callback_data=f"planedit_setprice_{group_key}_{plan_id}"),
        types.InlineKeyboardButton("Change Time", callback_data=f"planedit_setdur_{group_key}_{plan_id}"),
    )
    markup.add(types.InlineKeyboardButton("Back To Plans", callback_data=f"planedit_group_{group_key}"))
    send_formatted_with_custom_emojis(
        chat_id,
        f"*{feat_text('plan_editor')}*\n"
        f"├ Section: `{group_key}`\n"
        f"├ Current Time: *{target['duration']}*\n"
        f"└ Current Price: *₹{target['amount']}*",
        parse_mode="Markdown",
        reply_markup=markup,
    )

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "plan_editor")
def sa_plan_editor_handler(message):
    send_plan_editor_home(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("planedit_"))
def handle_plan_editor_callback(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    payload = call.data.replace("planedit_", "", 1)
    if payload == "home":
        send_plan_editor_home(call.message.chat.id)
        return
    if payload == "reset_all":
        reset_all_plans()
        send_plan_editor_home(call.message.chat.id)
        return
    if payload.startswith("group_"):
        gk = payload.replace("group_", "", 1)
        send_plan_group_panel(call.message.chat.id, gk)
        return
    if payload.startswith("item_"):
        rest = payload.replace("item_", "", 1)
        gk = "aurix_ios" if rest.startswith("aurix_ios_") else ("win_ios" if rest.startswith("win_ios_") else rest.split("_")[0])
        pid = rest[len(gk) + 1:]
        send_plan_item_panel(call.message.chat.id, gk, pid)
        return
    if payload.startswith("setprice_"):
        rest = payload.replace("setprice_", "", 1)
        gk = "aurix_ios" if rest.startswith("aurix_ios_") else ("win_ios" if rest.startswith("win_ios_") else rest.split("_")[0])
        pid = rest[len(gk) + 1:]
        user_states[ADMIN_ID] = {"type": "waiting_plan_new_price", "group_key": gk, "plan_id": pid}
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"नया **Price (₹)** भेजें (केवल नंबर, जैसे `50` या `499`):",
            parse_mode="Markdown",
            reply_markup=get_back_reply_keyboard(),
        )
        return
    if payload.startswith("setdur_"):
        rest = payload.replace("setdur_", "", 1)
        gk = "aurix_ios" if rest.startswith("aurix_ios_") else ("win_ios" if rest.startswith("win_ios_") else rest.split("_")[0])
        pid = rest[len(gk) + 1:]
        user_states[ADMIN_ID] = {"type": "waiting_plan_new_duration", "group_key": gk, "plan_id": pid}
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"नया **Time / Duration** भेजें (उदाहरण: `5 Hour`, `12 Hour`, `1 Day`, `7 Day`, `30 Day`):",
            parse_mode="Markdown",
            reply_markup=get_back_reply_keyboard(),
        )

def send_feature_edit_panel(chat_id, fkey):
    if fkey not in DEFAULT_FEATURES:
        return
    feats = get_features()
    curr = feats[fkey]
    user_states[ADMIN_ID] = {"type": "waiting_feat_custom_emoji_id", "feat_key": fkey}

    related_keys = RELATED_FEATURE_GROUPS.get(fkey, [])
    related_lines = []
    for rk in related_keys:
        rc = feats[rk]
        cid_txt = f"`{rc['custom_emoji_id']}`" if rc.get("custom_emoji_id") else "`None`"
        r_head = join_emoji_label(rc.get("emoji"), f"*{rc['label']}*")
        related_lines.append(f"  - {r_head} (`{rk}`) -> Id: {cid_txt}")

    related_block = ""
    if related_lines:
        related_block = "\n\n*Related Options (Tap To Set Premium Emoji):*\n" + "\n".join(related_lines)

    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("Change Name", callback_data=f"editfeat_mode_name_{fkey}"),
        types.InlineKeyboardButton("Clear Emoji Id", callback_data=f"editfeat_clear_ceid_{fkey}"),
    )
    for rk in related_keys:
        rc = feats[rk]
        markup.add(
            types.InlineKeyboardButton(
                join_emoji_label(rc.get("emoji"), rc.get("label")),
                callback_data=f"editfeat_mode_ceid_{rk}",
            )
        )
    markup.add(types.InlineKeyboardButton("All Features", callback_data="editfeat_back_list"))

    curr_head = join_emoji_label(curr.get("emoji"), f"*{curr['label']}*")
    send_formatted_with_custom_emojis(
        chat_id,
        f"{feat_text('feature_editor')}: {curr_head} (`{fkey}`)\n"
        f"├ *Saved Emoji Id:* `{curr.get('custom_emoji_id') or 'None'}`\n"
        f"└ *Action:* Name बदलना हो तो 'Change Name' दबाएँ, या Premium Emoji सीधे भेजें!"
        f"{related_block}",
        parse_mode="Markdown",
        reply_markup=markup,
    )

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "feature_editor")
def sa_feature_editor_handler(message):
    user_states[ADMIN_ID] = {"type": "feature_editor"}
    feats = get_features()
    summary_lines = []
    for k, v in feats.items():
        ce_status = f" -> `{v['custom_emoji_id']}`" if v.get("custom_emoji_id") else ""
        item_head = join_emoji_label(v.get("emoji"), f"*{v['label']}*")
        summary_lines.append(f"- {item_head} (`{k}`){ce_status}")

    markup = types.InlineKeyboardMarkup(row_width=2)
    for k, v in feats.items():
        markup.add(
            types.InlineKeyboardButton(join_emoji_label(v.get("emoji"), v.get("label")), callback_data=f"editfeat_{k}")
        )
    markup.add(types.InlineKeyboardButton("Reset All Features", callback_data="editfeat_reset_all"))
    send_formatted_with_custom_emojis(
        message.chat.id,
        f"*{feat_text('feature_editor')}*\n"
        f"Kisi bhi feature par click karein — Name बदलें या seedha **Premium Emoji** bhejein:\n\n"
        + "\n".join(summary_lines),
        parse_mode="Markdown",
        reply_markup=markup,
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("editfeat_"))
def handle_edit_feature_callback(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id)
        return

    bot.answer_callback_query(call.id)
    payload = call.data.replace("editfeat_", "", 1)
    if payload == "back_list":
        sa_feature_editor_handler(call.message)
        return

    if payload == "reset_all":
        reset_all_features()
        user_states[ADMIN_ID] = {"type": "feature_editor"}
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"*{feat_text('feature_editor')} Reset*",
            parse_mode="Markdown",
            reply_markup=get_super_admin_reply_keyboard(),
        )
        return

    if payload.startswith("mode_name_"):
        fkey = payload.replace("mode_name_", "", 1)
        curr = get_features().get(fkey, DEFAULT_FEATURES[fkey])
        user_states[ADMIN_ID] = {"type": "waiting_feat_new_name", "feat_key": fkey}
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"Send new **Name** for `{fkey}`:\nCurrent: `{curr['label']}`",
            parse_mode="Markdown",
            reply_markup=get_back_reply_keyboard(),
        )
        return

    if payload.startswith("mode_ceid_"):
        fkey = payload.replace("mode_ceid_", "", 1)
        curr = get_features().get(fkey, DEFAULT_FEATURES[fkey])
        user_states[ADMIN_ID] = {"type": "waiting_feat_custom_emoji_id", "feat_key": fkey}
        curr_head = join_emoji_label(curr.get("emoji"), f"*{curr['label']}*")
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"{curr_head} (`{fkey}`) ke liye seedha **Premium Emoji** bhejein — Id khud set ho jayegi:\n"
            f"Current Id: `{curr.get('custom_emoji_id') or 'None'}`",
            parse_mode="Markdown",
            reply_markup=get_back_reply_keyboard(),
        )
        return

    if payload.startswith("clear_ceid_"):
        fkey = payload.replace("clear_ceid_", "", 1)
        update_feature_config(fkey, clear_custom_emoji=True)
        send_feature_edit_panel(call.message.chat.id, fkey)
        return

    fkey = payload
    if fkey not in DEFAULT_FEATURES:
        return

    send_feature_edit_panel(call.message.chat.id, fkey)

# ============================================================
# ADMIN REPLY MENU TEXT ROUTING & STATE INPUT
# ============================================================
@bot.message_handler(
    func=lambda message:
        message.from_user.id == ADMIN_ID
        and message.from_user.id in user_states,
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

    if action_type == "waiting_gen_key_count":
        digits = re.sub(r"[^\d]", "", text)
        if not digits or int(digits) <= 0:
            gk_prefix = f"{feat_emoji('gen_key')} " if feat_emoji("gen_key") else ""
            send_formatted_with_custom_emojis(message.chat.id, f"{gk_prefix}*Valid Number भेजें (जैसे `1` या `5`)*", parse_mode="Markdown")
            return
        cnt = min(int(digits), 50)
        plat = state["platform"]
        dur = state["duration"]
        user_states.pop(ADMIN_ID, None)
        created_keys = create_and_store_keys(plat, dur, cnt)
        df = dur_feat(dur)
        d_head = join_emoji_label(df.get("emoji"), df.get("label"))
        keys_formatted = "\n".join(f"`{k}`" for k in created_keys)
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"*{feat_text('gen_key')} Done*\n"
            f"├ Target: *{format_first_cap(plat.replace('_', ' '))}*\n"
            f"├ Duration: *{d_head}*\n"
            f"└ Generated (`{len(created_keys)}`):\n{keys_formatted}",
            emoji_bindings=build_duration_emoji_bindings(dur),
            parse_mode="Markdown",
            reply_markup=get_main_menu_keyboard(ADMIN_ID),
        )
        return

    if action_type == "waiting_plan_new_price":
        digits = re.sub(r"[^\d]", "", text)
        if not digits or int(digits) <= 0:
            pe_prefix = f"{feat_emoji('plan_editor')} " if feat_emoji("plan_editor") else ""
            send_formatted_with_custom_emojis(message.chat.id, f"{pe_prefix}*Valid Price (₹) भेजें*", parse_mode="Markdown")
            return
        new_amt = int(digits)
        gk = state["group_key"]
        pid = state["plan_id"]
        update_plan_config(gk, pid, amount=new_amt)
        user_states.pop(ADMIN_ID, None)
        pe_prefix = f"{feat_emoji('plan_editor')} " if feat_emoji("plan_editor") else ""
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{pe_prefix}*Price Updated:* `₹{new_amt}`",
            parse_mode="Markdown",
        )
        send_plan_group_panel(message.chat.id, gk)
        return

    if action_type == "waiting_plan_new_duration":
        if not text:
            pe_prefix = f"{feat_emoji('plan_editor')} " if feat_emoji("plan_editor") else ""
            send_formatted_with_custom_emojis(message.chat.id, f"{pe_prefix}*Valid Time भेजें (जैसे `5 Hour` या `1 Day`)*", parse_mode="Markdown")
            return
        new_dur = " ".join(text.split())
        gk = state["group_key"]
        pid = state["plan_id"]
        update_plan_config(gk, pid, duration=new_dur)
        user_states.pop(ADMIN_ID, None)
        pe_prefix = f"{feat_emoji('plan_editor')} " if feat_emoji("plan_editor") else ""
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{pe_prefix}*Time Updated:* `{new_dur}`",
            parse_mode="Markdown",
        )
        send_plan_group_panel(message.chat.id, gk)
        return

    if action_type == "waiting_feat_new_name":
        if not text:
            fe_prefix = f"{feat_emoji('feature_editor')} " if feat_emoji("feature_editor") else ""
            send_formatted_with_custom_emojis(message.chat.id, f"{fe_prefix}*Please Send A Name*", parse_mode="Markdown")
            return
        fkey = state["feat_key"]
        update_feature_config(fkey, label=text)
        curr = get_features()[fkey]
        user_states[ADMIN_ID] = {"type": "feature_editor"}
        c_prefix = f"{curr['emoji']} " if curr.get("emoji") else ""
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{c_prefix}*{fkey}* name updated & saved to app.py: *{curr['label']}*",
            parse_mode="Markdown",
            reply_markup=get_main_menu_keyboard(user_id),
        )
        return

    if action_type in ["waiting_feat_custom_emoji_id", "waiting_feat_new_emoji"]:
        fkey = state["feat_key"]
        extracted = extract_custom_emoji_ids_from_message(message)
        if extracted:
            emo_char, ceid = extracted[0]
            update_feature_config(fkey, emoji=emo_char, custom_emoji_id=ceid)
            curr = get_features()[fkey]
            user_states[ADMIN_ID] = {"type": "feature_editor"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"{emo_char} *{curr['label']}* (`{fkey}`) ke liye premium emoji set & app.py me save ho gaya!\nId: `{ceid}`",
                emoji_bindings=[(emo_char, ceid)],
                reply_markup=get_super_admin_reply_keyboard(),
            )
            return

        if text.isdigit():
            update_feature_config(fkey, custom_emoji_id=text)
            curr = get_features()[fkey]
            user_states[ADMIN_ID] = {"type": "feature_editor"}
            c_prefix = f"{curr['emoji']} " if curr.get("emoji") else ""
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"{c_prefix}*{fkey}* Custom Emoji Id set `{text}` & saved to app.py for *{curr['label']}*",
                parse_mode="Markdown",
                reply_markup=get_super_admin_reply_keyboard(),
            )
            return

        if text:
            update_feature_config(fkey, emoji=text)
            curr = get_features()[fkey]
            user_states[ADMIN_ID] = {"type": "feature_editor"}
            c_prefix = f"{curr['emoji']} " if curr.get("emoji") else ""
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"{c_prefix}*{fkey}* emoji updated & saved to app.py: *{curr['label']}*",
                parse_mode="Markdown",
                reply_markup=get_super_admin_reply_keyboard(),
            )
            return

        fe_prefix = f"{feat_emoji('feature_editor')} " if feat_emoji("feature_editor") else ""
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{fe_prefix}Kripya **Premium Emoji** bhejein — Id apne aap lag jayegi.",
            parse_mode="Markdown",
        )
        return

    if action_type == "qr_manager":
        qr_act = find_feature_key_by_button_text(text)
        if qr_act == "change_qr":
            user_states[ADMIN_ID] = {"type": "waiting_upi_qr_photo"}
            send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('change_qr')}*", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        elif qr_act == "custom_qr":
            user_states[ADMIN_ID] = {"type": "waiting_custom_qr_amount"}
            send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('custom_qr')}*", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        elif qr_act == "edit_qr_text":
            qcfg = get_qr_config()
            user_states[ADMIN_ID] = {"type": "waiting_qr_text_input"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('edit_qr_text')}*\n"
                f"जो भी text और जितनी भी **Premium Emojis** लिखकर भेजेंगे, वैसा का वैसा पूरा सेव हो जाएगा!\n"
                f"(Optional placeholders: `{{amount}}`, `{{platform}}`, `{{plan}}`, `{{upi_id}}`, `{{upi_name}}`)\n\n"
                f"*Current Saved Template:*\n`{qcfg['text_template']}`",
                parse_mode="Markdown",
                reply_markup=get_back_reply_keyboard(),
            )
        elif qr_act == "reset_qr":
            reset_qr_customization()
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('reset_qr')} Done (QR Photo, Text & Premium Emojis Reset)*",
                parse_mode="Markdown",
                reply_markup=get_qr_manager_reply_keyboard(),
            )
        return

    if action_type == "waiting_qr_text_input":
        if not text and not extract_custom_emoji_tokens_from_message(message):
            eq_prefix = f"{feat_emoji('edit_qr_text')} " if feat_emoji("edit_qr_text") else ""
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"{eq_prefix}*कृपया QR के लिए Text / Premium Emoji भेजें*",
                parse_mode="Markdown",
                reply_markup=get_back_reply_keyboard(),
            )
            return
        tmpl_with_tokens, token_map = build_template_from_message_with_tokens(message)
        set_qr_text_and_emojis(tmpl_with_tokens, token_map=token_map)
        user_states[ADMIN_ID] = {"type": "qr_manager"}
        preview_txt, preview_binds, _ = build_qr_caption(35, "nice_nexa", "5 Hour")
        eq_prefix = f"{feat_emoji('edit_qr_text')} " if feat_emoji("edit_qr_text") else ""
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{eq_prefix}Saved (`{len(token_map)}` Premium Emojis)\n\n{preview_txt}",
            emoji_bindings=preview_binds,
            reply_markup=get_qr_manager_reply_keyboard(),
        )
        return

    if action_type == "loader_manager":
        mgr_action = find_feature_key_by_button_text(text)
        if mgr_action == "upload_link":
            user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": "upload_setup_link"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('upload_link')}* — किसका setup link set करना है चुनें:",
                parse_mode="Markdown",
                reply_markup=get_direct_products_keyboard(),
            )
        elif mgr_action == "add_key":
            user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": "add_key"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('add_key')}* — चुनें (Nice X Nexa & Voltage ek saath / Aurix Ios / Win Ios alag):",
                parse_mode="Markdown",
                reply_markup=get_manager_key_targets_keyboard(),
            )
        elif mgr_action == "delete_key":
            user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": "delete_key"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('delete_key')}* — चुनें:",
                parse_mode="Markdown",
                reply_markup=get_manager_key_targets_keyboard(),
            )
        elif mgr_action == "stock_mgr":
            user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": "stock"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('stock_mgr')}* — चुनें:",
                parse_mode="Markdown",
                reply_markup=get_manager_key_targets_keyboard(),
            )
        return

    if action_type == "waiting_loader_action_platform":
        sub_action = state["sub_action"]
        target_key = find_feature_key_by_button_text(text)
        if target_key in ["nice_nexa", "voltage", "aurix_ios", "win_ios", "android", "ios"]:
            pf = product_feat(target_key if target_key != "android" else "android")
            p_head = join_emoji_label(pf.get("emoji"), pf.get("label"))
            if sub_action == "upload_setup_link":
                curr = get_setup_link(target_key) or "Not Set"
                user_states[ADMIN_ID] = {"type": "waiting_setup_link_input", "platform": target_key}
                send_formatted_with_custom_emojis(
                    message.chat.id,
                    f"{p_head} — {feat_text('upload_link')}\nCurrent: `{curr}`\n\nSend new setup link:",
                    parse_mode="Markdown",
                    reply_markup=get_back_reply_keyboard(),
                )
                return

            storage_plat = "android" if target_key in ["android", "nice_nexa", "voltage"] else target_key
            durs = get_android_durations() if storage_plat == "android" else get_ios_durations()

            if sub_action == "add_key":
                user_states[ADMIN_ID] = {"type": "waiting_select_key_dur", "platform": storage_plat}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in durs:
                    df = dur_feat(d)
                    d_head = join_emoji_label(df.get("emoji"), df.get("label"))
                    markup.add(types.InlineKeyboardButton(d_head, callback_data=f"admindur_{storage_plat}_{d.replace(' ', '_')}"))
                send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('add_key')} ({p_head})*:", parse_mode="Markdown", reply_markup=markup)
            elif sub_action == "delete_key":
                user_states[ADMIN_ID] = {"type": "delete_menu_choice", "platform": storage_plat}
                send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('delete_key')} ({p_head})*:", parse_mode="Markdown", reply_markup=get_delete_options_reply_keyboard())
            elif sub_action == "stock":
                user_states[ADMIN_ID] = {"type": "view_stock_select_dur", "platform": storage_plat}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in durs:
                    df = dur_feat(d)
                    d_head = join_emoji_label(df.get("emoji"), df.get("label"))
                    markup.add(types.InlineKeyboardButton(d_head, callback_data=f"admstock_{storage_plat}_{d.replace(' ', '_')}"))
                send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('stock_mgr')} ({p_head})*:", parse_mode="Markdown", reply_markup=markup)
            return

    if action_type == "waiting_setup_link_input":
        target_key = state.get("platform", "nice_nexa")
        if not text or "." not in text:
            ul_prefix = f"{feat_emoji('upload_link')} " if feat_emoji("upload_link") else ""
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"{ul_prefix}*Valid Link भेजें (जैसे `https://t.me/...` या `https://example.com`)*",
                parse_mode="Markdown",
                reply_markup=get_back_reply_keyboard(),
            )
            return
        final_url = normalize_url(text)
        loaders_collection.update_one(
            {"loader_key": f"setup_link_{target_key}"},
            {"$set": {"setup_link": final_url}},
            upsert=True,
        )
        saved_doc = loaders_collection.find_one({"loader_key": f"setup_link_{target_key}"})
        user_states[ADMIN_ID] = {"type": "loader_manager"}
        pf = product_feat(target_key)
        p_head = join_emoji_label(pf.get("emoji"), pf.get("label"))
        ul_prefix = f"{feat_emoji('upload_link')} " if feat_emoji("upload_link") else ""
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{ul_prefix}*{p_head} {feat_label('setup')} Link Saved*\n`{saved_doc.get('setup_link', final_url)}`",
            parse_mode="Markdown",
            reply_markup=get_unified_loader_manager_keyboard(),
        )
        return

    if action_type == "delete_menu_choice":
        platform = state["platform"]
        del_act = find_feature_key_by_button_text(text)
        if del_act == "del_single":
            user_states[ADMIN_ID] = {"type": "waiting_delete_single_key", "platform": platform}
            send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('del_single')}*", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        elif del_act == "del_all":
            user_states[ADMIN_ID] = {"type": "waiting_delete_all_select_dur", "platform": platform}
            durations = get_android_durations() if platform == "android" else get_ios_durations()
            send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('del_all')}*", parse_mode="Markdown", reply_markup=get_durations_reply_keyboard(durations))
        elif del_act == "del_platform":
            res = keys_collection.delete_many({"platform": platform})
            send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('del_platform')}* (`{res.deleted_count}`)", parse_mode="Markdown")
        return

    if action_type == "waiting_delete_single_key":
        platform = state["platform"]
        res = keys_collection.delete_one({"platform": platform, "license_key": text})
        ds_prefix = f"{feat_emoji('del_single')} " if feat_emoji("del_single") else ""
        if res.deleted_count > 0:
            send_formatted_with_custom_emojis(message.chat.id, f"{ds_prefix}*Key Deleted*", parse_mode="Markdown")
        else:
            send_formatted_with_custom_emojis(message.chat.id, f"{ds_prefix}*Not Found*", parse_mode="Markdown")
        return

    if action_type == "waiting_delete_all_select_dur":
        platform = state["platform"]
        matched_dur = None
        all_durs = list(dict.fromkeys(get_android_durations() + get_ios_durations() + list(DURATION_FEATURE_KEYS.keys())))
        for d in all_durs:
            df = dur_feat(d)
            full_d = join_emoji_label(df.get("emoji"), df.get("label"))
            if text.lower() in [full_d.lower(), d.lower(), df["label"].lower()]:
                matched_dur = d
                break
        if matched_dur:
            res = keys_collection.delete_many({"platform": platform, "duration": matched_dur})
            da_prefix = f"{feat_emoji('del_all')} " if feat_emoji("del_all") else ""
            send_formatted_with_custom_emojis(message.chat.id, f"{da_prefix}*Tier Wiped* (`{res.deleted_count}`)", parse_mode="Markdown")
        return

    if action_type == "waiting_key_method":
        platform = state["platform"]
        duration = state["duration"]
        add_act = find_feature_key_by_button_text(text)
        if add_act == "add_single":
            user_states[ADMIN_ID] = {"type": "waiting_single_key", "platform": platform, "duration": duration}
            send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('add_single')}*", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        elif add_act == "add_bulk":
            user_states[ADMIN_ID] = {"type": "waiting_bulk_keys", "platform": platform, "duration": duration}
            send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('add_bulk')}*", parse_mode="Markdown", reply_markup=get_back_reply_keyboard())
        return

    if action_type == "waiting_broadcast_message":
        users = list(users_collection.find({}, {"user_id": 1}))
        total_users = len(users)
        bc_prefix = f"{feat_emoji('broadcast')} " if feat_emoji("broadcast") else ""
        if total_users == 0:
            send_formatted_with_custom_emojis(message.chat.id, f"{bc_prefix}*No Users*", parse_mode="Markdown")
            return
        sent_count = 0
        fail_count = 0
        status_msg = send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('broadcast')} In Progress*", parse_mode="Markdown")
        for u in users:
            uid = u["user_id"]
            if uid == ADMIN_ID or is_blocked(uid):
                continue
            try:
                bot.copy_message(chat_id=uid, from_chat_id=message.chat.id, message_id=message.id)
                sent_count += 1
                time.sleep(0.03)
            except Exception:
                fail_count += 1
        bot.edit_message_text(
            f"{bc_prefix}Broadcast Done\nSent: {sent_count} | Failed: {fail_count}".strip(),
            chat_id=message.chat.id,
            message_id=status_msg.message_id,
        )
        return

    if action_type == "waiting_upi_qr_photo":
        if not message.photo:
            cq_prefix = f"{feat_emoji('change_qr')} " if feat_emoji("change_qr") else ""
            send_formatted_with_custom_emojis(message.chat.id, f"{cq_prefix}*Send Photo*", parse_mode="Markdown")
            return
        file_id = message.photo[-1].file_id
        loaders_collection.update_one({"loader_key": "static_upi_qr"}, {"$set": {"file_id": file_id}}, upsert=True)
        cq_prefix = f"{feat_emoji('change_qr')} " if feat_emoji("change_qr") else ""
        send_formatted_with_custom_emojis(message.chat.id, f"{cq_prefix}*Qr Saved*", parse_mode="Markdown")
        return

    if action_type == "waiting_custom_qr_amount":
        try:
            amount = int(text)
            if amount <= 0:
                raise ValueError("Invalid amount")
            fg_order = famgateway_create_order(amount, customer_name="CustomQR")
            payable_amt = fg_order["payable_amount"]
            upi_str = fg_order.get("upi_intent") or f"upi://pay?pa={UPI_ID}&pn={UPI_NAME}&am={payable_amt}&cu=INR"
            qr_photo = build_qr_payload(
                upi_str,
                f"custom_{amount}",
                panel_title="CUSTOM QR",
                amount_val=payable_amt,
                qr_source=fg_order.get("qr_url"),
            )
            cap_txt, cap_binds, cap_ents = build_qr_caption(
                payable_amt,
                "custom",
                f"Custom ₹{amount}",
                upi_vpa=fg_order.get("upi_id") or UPI_ID,
            )
            send_photo_with_custom_emojis(
                message.chat.id,
                photo=qr_photo,
                caption=cap_txt,
                emoji_bindings=cap_binds,
                extra_entities=cap_ents,
            )
        except Exception as e:
            cu_prefix = f"{feat_emoji('custom_qr')} " if feat_emoji("custom_qr") else ""
            send_formatted_with_custom_emojis(message.chat.id, f"{cu_prefix}*Error:* `{e}`", parse_mode="Markdown")
        return

    if text.startswith("/"):
        user_states.pop(user_id, None)
        return

    if action_type == "waiting_single_key":
        duration = state["duration"]
        platform = normalize_storage_platform(state.get("platform", "android"))
        as_prefix = f"{feat_emoji('add_single')} " if feat_emoji("add_single") else ""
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
            send_formatted_with_custom_emojis(message.chat.id, f"{as_prefix}*Key Added*", parse_mode="Markdown")
        except DuplicateKeyError:
            send_formatted_with_custom_emojis(message.chat.id, f"{as_prefix}*Duplicate Key*", parse_mode="Markdown")
        except Exception:
            send_formatted_with_custom_emojis(message.chat.id, f"{as_prefix}*Save Failed*", parse_mode="Markdown")
        return

    if action_type == "waiting_bulk_keys":
        duration = state["duration"]
        platform = normalize_storage_platform(state.get("platform", "android"))
        ab_prefix = f"{feat_emoji('add_bulk')} " if feat_emoji("add_bulk") else ""
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        if not lines:
            send_formatted_with_custom_emojis(message.chat.id, f"{ab_prefix}*Empty List*", parse_mode="Markdown")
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
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{ab_prefix}*Bulk Added*\nAdded: `{added_count}` | Skipped: `{duplicate_count}`",
            parse_mode="Markdown",
        )
        return

# ============================================================
# AUTO-EXTRACT CUSTOM EMOJI ID WHEN ADMIN SENDS CUSTOM EMOJI
# ============================================================
@bot.message_handler(
    func=lambda message: message.from_user.id == ADMIN_ID and bool(extract_custom_emoji_ids_from_message(message)),
    content_types=["text", "photo", "video", "document", "animation"],
)
def handle_admin_custom_emoji_extractor(message):
    extracted = extract_custom_emoji_ids_from_message(message)
    if not extracted:
        return
    lines = [f"- {emo} -> `{cid}`" for emo, cid in extracted]
    fe_prefix = f"{feat_emoji('feature_editor')} " if feat_emoji("feature_editor") else ""
    send_formatted_with_custom_emojis(
        message.chat.id,
        f"{fe_prefix}*Custom Emoji Ids Found:*\n" + "\n".join(lines),
        emoji_bindings=extracted,
        parse_mode="Markdown",
    )

# ============================================================
# INLINE CALLBACKS FOR ADMIN DURATION & STOCK
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("admindur_"))
def handle_admin_duration_inline(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    rest = call.data.replace("admindur_", "", 1)
    platform = "android" if rest.startswith("android_") else ("aurix_ios" if rest.startswith("aurix_ios_") else "win_ios")
    duration = rest[len(platform) + 1:].replace("_", " ")
    df = dur_feat(duration)
    d_head = join_emoji_label(df.get("emoji"), df.get("label"))

    user_states[ADMIN_ID] = {"type": "waiting_key_method", "platform": platform, "duration": duration}
    ak_prefix = f"{feat_emoji('add_key')} " if feat_emoji("add_key") else ""
    send_formatted_with_custom_emojis(
        call.message.chat.id,
        f"{ak_prefix}*{format_first_cap(platform.replace('_', ' '))} • {d_head}*",
        emoji_bindings=build_duration_emoji_bindings(duration),
        parse_mode="Markdown",
        reply_markup=get_key_method_reply_keyboard(),
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("admstock_"))
def handle_admin_stock_inline(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    rest = call.data.replace("admstock_", "", 1)
    platform = "android" if rest.startswith("android_") else ("aurix_ios" if rest.startswith("aurix_ios_") else "win_ios")
    dur = rest[len(platform) + 1:].replace("_", " ")
    df = dur_feat(dur)
    d_head = join_emoji_label(df.get("emoji"), df.get("label"))

    unused_keys = list(
        keys_collection.find({"platform": platform, "duration": dur, "status": "unused"}, {"license_key": 1})
    )
    total_count = len(unused_keys)
    if total_count == 0:
        sm_prefix = f"{feat_emoji('stock_mgr')} " if feat_emoji("stock_mgr") else ""
        send_formatted_with_custom_emojis(call.message.chat.id, f"{sm_prefix}*No Stock*", parse_mode="Markdown")
        return

    keys_text_list = [f"{idx}. `{k_doc['license_key']}`" for idx, k_doc in enumerate(unused_keys, 1)]
    chunk_size = 30
    for i in range(0, total_count, chunk_size):
        chunk = keys_text_list[i:i + chunk_size]
        chunk_str = "\n".join(chunk)
        msg_content = f"{feat_text('stock_mgr')} ({format_first_cap(platform.replace('_', ' '))} • {d_head}) — `{total_count}`\n\n{chunk_str}".strip()
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            msg_content,
            emoji_bindings=build_duration_emoji_bindings(dur),
            parse_mode="Markdown",
        )

# ============================================================
# MAIN REPLY MENU HANDLER
# ============================================================
@bot.message_handler(
    func=lambda message: find_feature_key_by_button_text(message.text) in [
        "purchase",
        "my_keys",
        "how_to_buy",
        "setup",
        "live_stock",
        "support",
    ]
)
def handle_main_reply_menu(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return

    user_states.pop(user_id, None)
    action = find_feature_key_by_button_text(message.text)

    if action == "purchase":
        user_states[user_id] = {"type": "purchase_product"}
        p_lines = [f"{feat_text('purchase')} — {BRAND_NAME}\nChoose a product below:".strip()]
        extra_b = []
        for pk in ["nice_nexa", "voltage", "aurix_ios", "win_ios"]:
            pf = product_feat(pk)
            if pf.get("emoji") and pf.get("custom_emoji_id"):
                extra_b.append((pf["emoji"], pf["custom_emoji_id"]))
            cnt = get_unused_stock_count(pk)
            p_lines.append(f"• {join_emoji_label(pf.get('emoji'), pf.get('label'))} — {cnt} keys")
        send_formatted_with_custom_emojis(
            message.chat.id,
            "\n".join(p_lines),
            emoji_bindings=extra_b,
            reply_markup=get_direct_products_keyboard(),
            parse_mode="Markdown",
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

        mk_prefix = f"{feat_emoji('my_keys')} " if feat_emoji("my_keys") else ""
        if not valid_keys:
            send_formatted_with_custom_emojis(message.chat.id, f"{mk_prefix}*No Keys*", parse_mode="Markdown")
            return

        d1_prefix = f"{feat_emoji('dur_1d')} " if feat_emoji("dur_1d") else ""
        ak_prefix = f"{feat_emoji('add_key')} " if feat_emoji("add_key") else ""
        for key in valid_keys:
            key_id = key["id"]
            platform = format_first_cap(key.get("platform", "android").replace("_", " "))
            duration = key["duration"]
            df = dur_feat(duration)
            d_head = join_emoji_label(df.get("emoji"), df.get("label"))
            license_key = key["license_key"]
            assigned_at = key.get("assigned_at", current_time)
            date_str = time.strftime("%d-%m-%Y %H:%M", time.localtime(assigned_at))
            markup = types.InlineKeyboardMarkup(row_width=2)
            markup.add(
                build_copy_key_button(license_key),
                types.InlineKeyboardButton("Reset", callback_data=f"reset_{license_key}"),
            )
            markup.add(
                types.InlineKeyboardButton("Delete", callback_data=f"delmykey_{key_id}"),
            )
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"{feat_text('my_keys')} • {platform} • {d_head}\n"
                f"{d1_prefix}{date_str}\n"
                f"{ak_prefix}`{license_key}`",
                emoji_bindings=build_duration_emoji_bindings(duration),
                reply_markup=markup,
                parse_mode="Markdown",
            )
        return

    if action == "how_to_buy":
        send_formatted_with_custom_emojis(
            message.chat.id,
            get_how_to_buy_text(),
            reply_markup=get_main_menu_keyboard(user_id),
            parse_mode="Markdown",
        )
        return

    if action == "setup":
        user_states[user_id] = {"type": "setup_product"}
        extra_b = []
        for pk in ["nice_nexa", "voltage", "aurix_ios", "win_ios"]:
            pf = product_feat(pk)
            if pf.get("emoji") and pf.get("custom_emoji_id"):
                extra_b.append((pf["emoji"], pf["custom_emoji_id"]))
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"*{feat_text('setup')}*\nअपना product चुनें, उसी का setup link मिलेगा:",
            emoji_bindings=extra_b,
            reply_markup=get_setup_products_keyboard(),
            parse_mode="Markdown",
        )
        return

    if action == "live_stock":
        send_live_stock_and_prices(message.chat.id)
        return

    if action == "support":
        user_states[user_id] = {"type": "support"}
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{feat_text('support')}\nContact: @{OWNER_USERNAME}".strip(),
            parse_mode="Markdown",
            reply_markup=get_support_reply_keyboard(),
        )
        return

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
    btn_key = find_feature_key_by_button_text(text)
    if btn_key == "back":
        user_states.pop(user_id, None)
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"*{feat_text('main_menu')}*",
            parse_mode="Markdown",
            reply_markup=get_main_menu_keyboard(user_id),
        )
        return
    if btn_key == "contact_owner":
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton(f"{feat_text('contact_owner')}".strip(), url=f"https://t.me/{OWNER_USERNAME}"))
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{feat_text('contact_owner')}: https://t.me/{OWNER_USERNAME}".strip(),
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
        bot.answer_callback_query(call.id)
        return

    try:
        key_id = int(call.data.split("_")[1])
    except Exception:
        bot.answer_callback_query(call.id)
        return
    result = keys_collection.delete_one({"id": key_id, "assigned_to": user_id})
    bot.answer_callback_query(call.id)
    if result.deleted_count > 0:
        try:
            ds_prefix = f"{feat_emoji('del_single')} " if feat_emoji("del_single") else ""
            bot.edit_message_text(f"{ds_prefix}Key Deleted".strip(), call.message.chat.id, call.message.message_id)
        except Exception:
            pass

# ============================================================
# HANDLE PLAN (STYLED QR CARD WITH SELECTED PANEL & PRICE)
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("plan_"))
def handle_plan(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        bot.answer_callback_query(call.id)
        return

    bot.answer_callback_query(call.id)
    rest = call.data.replace("plan_", "", 1)
    amount = int(rest.rsplit("_", 1)[1])
    head_part = rest.rsplit("_", 1)[0]

    prod_key = "nice_nexa"
    for candidate in ["nice_nexa", "voltage", "aurix_ios", "win_ios", "android", "ios"]:
        if head_part.startswith(candidate + "_"):
            prod_key = candidate
            duration = head_part[len(candidate) + 1:].replace("_", " ")
            break
    else:
        parts = head_part.split("_")
        prod_key = parts[0]
        duration = "_".join(parts[1:]).replace("_", " ")

    pf = product_feat(prod_key)
    df = dur_feat(duration)
    p_head = join_emoji_label(pf.get("emoji"), pf.get("label"))
    d_head = join_emoji_label(df.get("emoji"), df.get("label"))
    plan_display = f"{p_head} • {d_head}".strip(" •")
    qr_panel_title = f"{pf.get('label') or prod_key} - {df.get('label') or duration}".strip(" -")

    unused_cnt = get_unused_stock_count(prod_key, duration)
    if unused_cnt <= 0:
        oc_prefix = f"{feat_emoji('order_cancel')} " if feat_emoji("order_cancel") else ""
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"{oc_prefix}*Out Of Stock* ({p_head} • {df['label']})",
            parse_mode="Markdown",
        )
        return

    try:
        fg_order = famgateway_create_order(
            amount=amount,
            customer_name=get_raw_user_name(call.from_user),
        )
    except Exception as e:
        oc_prefix = f"{feat_emoji('order_cancel')} " if feat_emoji("order_cancel") else ""
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"{oc_prefix}*Payment Gateway Error:* `{e}`",
            parse_mode="Markdown",
        )
        return

    gateway_order_id = fg_order["gateway_order_id"]
    payable_amount = fg_order["payable_amount"]
    qr_url = fg_order.get("qr_url")
    upi_intent = fg_order.get("upi_intent")
    gw_upi_id = fg_order.get("upi_id") or UPI_ID

    current_time = time.time()
    order_id = get_next_id("orders")
    orders_collection.insert_one({
        "id": order_id,
        "gateway_order_id": gateway_order_id,
        "user_id": user_id,
        "platform": prod_key,
        "duration": duration,
        "plan_display": plan_display,
        "amount": amount,
        "payable_amount": payable_amount,
        "created_at": current_time,
        "status": "pending",
    })

    caption_text, qr_bindings, qr_custom_ents = build_qr_caption(
        payable_amount,
        pf.get("label") or prod_key,
        plan_display,
        upi_vpa=gw_upi_id,
    )
    if pf.get("emoji") and pf.get("custom_emoji_id"):
        qr_bindings.append((pf["emoji"], pf["custom_emoji_id"]))

    sent_msg = None
    try:
        upi_str = upi_intent or f"upi://pay?pa={gw_upi_id}&pn={UPI_NAME}&am={payable_amount}&cu=INR&tr={gateway_order_id}"
        photo_target = build_qr_payload(
            upi_str,
            f"order_{order_id}",
            panel_title=qr_panel_title,
            amount_val=payable_amount,
            qr_source=qr_url,
        )
        sent_msg = send_photo_with_custom_emojis(
            chat_id=call.message.chat.id,
            photo=photo_target,
            caption=caption_text,
            emoji_bindings=qr_bindings,
            extra_entities=qr_custom_ents,
            reply_markup=get_payment_reply_keyboard(),
        )
    except Exception:
        sent_msg = send_formatted_with_custom_emojis(
            chat_id=call.message.chat.id,
            text=caption_text,
            emoji_bindings=qr_bindings + build_duration_emoji_bindings(duration),
            reply_markup=get_payment_reply_keyboard(),
        )

    qr_msg_id = sent_msg.message_id if sent_msg else None
    user_states[user_id] = {
        "type": "plan",
        "order_id": order_id,
        "gateway_order_id": gateway_order_id,
        "platform": prod_key,
        "duration": duration,
        "plan_display": plan_display,
        "amount": amount,
        "timestamp": current_time,
        "qr_msg_id": qr_msg_id,
    }
    threading.Thread(
        target=auto_payment_poller,
        args=(call.message.chat.id, user_id, order_id, gateway_order_id, qr_msg_id),
        daemon=True,
    ).start()
    threading.Thread(
        target=send_timeout_failed_message,
        args=(call.message.chat.id, user_id, order_id, qr_msg_id),
        daemon=True,
    ).start()

# ============================================================
# AUTO PAYMENT MODE: NO SCREENSHOT / NO UTR REQUIRED
# ============================================================
@bot.message_handler(
    func=lambda message:
        message.from_user.id in user_states
        and user_states[message.from_user.id].get("type") == "plan",
    content_types=["text", "photo"],
)
def handle_user_payment_input(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return

    state = user_states.get(user_id)
    if not state:
        return

    if message.text:
        text = message.text.strip()
        if is_order_cancel_text(text):
            handle_cancel_button(message)
            return
        if find_feature_key_by_button_text(text) == "back" or text.startswith("/"):
            old_st = user_states.pop(user_id, None) or {}
            if old_st.get("qr_msg_id"):
                try:
                    bot.delete_message(message.chat.id, old_st["qr_msg_id"])
                except Exception:
                    pass
            return

# ============================================================
# ADMIN YES / NO CALLBACK
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_"))
def admin_approval_callback(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id)
        return

    parts = call.data.split("_")
    action = parts[1]
    order_id = int(parts[2])
    row = orders_collection.find_one({"id": order_id})
    if not row:
        bot.answer_callback_query(call.id)
        return
    user_id = row["user_id"]
    platform = row.get("platform", "nice_nexa")
    duration = row["duration"]
    plan_display = row.get("plan_display", duration)
    status = row["status"]
    if status not in ["pending", "pending_admin"]:
        bot.answer_callback_query(call.id)
        return
    try:
        user_chat = bot.get_chat(user_id)
        u_name = get_raw_user_name(user_chat)
        u_uname = f"@{user_chat.username}" if user_chat.username else "NO USERNAME"
    except Exception:
        u_name = "User"
        u_uname = "NO USERNAME"

    if action == "yes":
        key_row = find_unused_key_doc(platform, duration)
        if not key_row:
            bot.answer_callback_query(call.id)
            return
        key_id = key_row["id"]
        license_key = key_row["license_key"]
        assigned_key = keys_collection.find_one_and_update(
            {"id": key_id, "status": "unused"},
            {"$set": {"status": "used", "assigned_to": user_id, "assigned_at": time.time()}},
            return_document=True,
        )
        if not assigned_key:
            bot.answer_callback_query(call.id)
            return
        orders_collection.update_one({"id": order_id}, {"$set": {"status": "approved"}})
        bot.answer_callback_query(call.id)
        mk_prefix = f"{feat_emoji('my_keys')} " if feat_emoji("my_keys") else ""
        try:
            bot.edit_message_caption(
                f"{call.message.caption}\n\n"
                f"{mk_prefix}Approved\n"
                f"├ User: {u_name} ({u_uname})\n"
                f"├ Id: {user_id}\n"
                f"└ Key: {license_key}",
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
            )
        except Exception:
            pass
        try:
            key_markup = types.InlineKeyboardMarkup(row_width=1)
            key_markup.add(build_copy_key_button(license_key))

            pf = product_feat(platform)
            p_head = join_emoji_label(pf.get("emoji"), pf.get("label"))
            extra_b = build_duration_emoji_bindings(duration)
            if pf.get("emoji") and pf.get("custom_emoji_id"):
                extra_b.append((pf["emoji"], pf["custom_emoji_id"]))

            send_formatted_with_custom_emojis(
                user_id,
                f"{mk_prefix}*Payment Approved*\n"
                f"├ *Product:* *{p_head}*\n"
                f"├ *Plan:* *{plan_display}*\n"
                f"└ *Key:* `{license_key}`\n\n"
                f"{feat_text('contact_owner')} @{OWNER_USERNAME}".strip(),
                emoji_bindings=extra_b,
                parse_mode="Markdown",
                reply_markup=key_markup,
            )
            _send_setup_info(user_id, platform, p_head, extra_b)
        except Exception:
            pass
    else:
        orders_collection.delete_one({"id": order_id})
        bot.answer_callback_query(call.id)
        oc_prefix = f"{feat_emoji('order_cancel')} " if feat_emoji("order_cancel") else ""
        try:
            bot.edit_message_caption(
                f"{call.message.caption}\n\n{oc_prefix}Rejected".strip(),
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
            )
        except Exception:
            pass
        try:
            send_formatted_with_custom_emojis(
                user_id,
                f"{oc_prefix}*Payment Rejected*",
                parse_mode="Markdown",
                reply_markup=get_main_menu_keyboard(user_id),
            )
        except Exception:
            pass

# ============================================================
# COPY KEY FALLBACK & RESET KEY
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("copykey_"))
def handle_copy_key_fallback(call):
    license_key = call.data.replace("copykey_", "", 1)
    bot.answer_callback_query(call.id, text=f"Key: {license_key}", show_alert=True)

@bot.callback_query_handler(func=lambda call: call.data.startswith("reset_"))
def handle_reset_key(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        bot.answer_callback_query(call.id)
        return

    license_key = call.data.replace("reset_", "")
    bot.answer_callback_query(call.id)
    mk_prefix = f"{feat_emoji('my_keys')} " if feat_emoji("my_keys") else ""
    reset_msg = (
        f"{mk_prefix}*Reset Request*\n"
        f"├ *User:* `{user_id}`\n"
        f"└ *Key:* `{license_key}`"
    )
    send_formatted_with_custom_emojis(ADMIN_ID, reset_msg, parse_mode="Markdown")

# ============================================================
# CATCH-ALL: FORWARD USER MESSAGES TO ADMIN
# ============================================================
@bot.message_handler(
    func=lambda message: (
        message.from_user.id != ADMIN_ID
        and message.from_user.id not in user_states
        and not is_order_cancel_text(message.text)
        and find_feature_key_by_button_text(message.text) is None
    ),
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
        sp_prefix = f"{feat_emoji('support')} " if feat_emoji("support") else ""
        send_formatted_with_custom_emojis(message.chat.id, f"{sp_prefix}*Reply User*", parse_mode="Markdown")
        return

    admin_text = (message.text or "").strip().lower()
    if admin_text == "block":
        if target_user_id == ADMIN_ID:
            sa_prefix = f"{feat_emoji('super_admin')} " if feat_emoji("super_admin") else ""
            send_formatted_with_custom_emojis(message.chat.id, f"{sa_prefix}*Admin Protected*", parse_mode="Markdown")
            return
        oc_prefix = f"{feat_emoji('order_cancel')} " if feat_emoji("order_cancel") else ""
        try:
            blocked_collection.update_one({"user_id": target_user_id}, {"$set": {"user_id": target_user_id}}, upsert=True)
            send_formatted_with_custom_emojis(message.chat.id, f"{oc_prefix}*User Blocked*", parse_mode="Markdown")
        except Exception:
            send_formatted_with_custom_emojis(message.chat.id, f"{oc_prefix}*Block Failed*", parse_mode="Markdown")
        return

    try:
        bot.copy_message(chat_id=target_user_id, from_chat_id=message.chat.id, message_id=message.id)
    except Exception:
        oc_prefix = f"{feat_emoji('order_cancel')} " if feat_emoji("order_cancel") else ""
        send_formatted_with_custom_emojis(message.chat.id, f"{oc_prefix}*Send Failed*", parse_mode="Markdown")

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
    sync_app_config_to_db()
    threading.Thread(target=run_flask, daemon=True).start()

    try:
        bot.remove_webhook()
        bot.delete_webhook(drop_pending_updates=True)
        bot.set_my_commands([])
    except Exception as e:
        print(f"WEBHOOK CLEANUP ERROR: {e}")

    print("BOT IS RUNNING WITH FLASK + MONGODB...")
    bot.infinity_polling(timeout=30, long_polling_timeout=30)

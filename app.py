import io
import os
import random
import re
import string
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

DEFAULT_QR_TEXT_TEMPLATE = (
    "{qr_emoji} Pay ₹{amount}\n"
    "├ Platform: {platform}\n"
    "├ Plan: {plan}\n"
    "└ Upi: {upi_id}\n\n"
    "{qr_emoji} Send Screenshot (Qr valid for 5 minutes)"
)

DEFAULT_ANDROID_PLANS = [
    {"id": "android_5h", "duration": "5 Hour", "amount": 35, "fkey": "dur_5h"},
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

def get_raw_user_name(user_obj):
    if not user_obj:
        return "User"
    raw = user_obj.first_name or user_obj.username
    return raw if raw else "User"

# ============================================================
# ALL EDITABLE FEATURES (FIRST LETTER CAPITAL, REST SMALL)
# ============================================================
DEFAULT_FEATURES = {
    # Main Menu (Ordered 1 to 6 + Admin 7, 8 & 9)
    "purchase": {"label": "Purchase Key", "emoji": "🛒", "custom_emoji_id": None},
    "my_keys": {"label": "My Keys", "emoji": "🔑", "custom_emoji_id": None},
    "how_to_buy": {"label": "How To Buy", "emoji": "📖", "custom_emoji_id": None},
    "setup": {"label": "Setup", "emoji": "🔗", "custom_emoji_id": None},
    "live_stock": {"label": "Live Stock", "emoji": "📦", "custom_emoji_id": None},
    "support": {"label": "Contact Support", "emoji": "💬", "custom_emoji_id": None},
    "super_admin": {"label": "Super Admin", "emoji": "👑", "custom_emoji_id": None},
    "broadcast": {"label": "Broadcast", "emoji": "📢", "custom_emoji_id": None},
    "gen_key": {"label": "Generate Key", "emoji": "⚡", "custom_emoji_id": None},

    # Platforms & Ios Products
    "android": {"label": "Android", "emoji": "🤖", "custom_emoji_id": None},
    "ios": {"label": "Ios", "emoji": "🍏", "custom_emoji_id": None},
    "win_ios": {"label": "Win Ios", "emoji": "🍏", "custom_emoji_id": None},
    "aurix_ios": {"label": "Aurix Ios", "emoji": "🍏", "custom_emoji_id": None},

    # Durations
    "dur_5h": {"label": "5 Hour", "emoji": "⏳", "custom_emoji_id": None},
    "dur_1d": {"label": "1 Day", "emoji": "⏳", "custom_emoji_id": None},
    "dur_2d": {"label": "2 Day", "emoji": "⏳", "custom_emoji_id": None},
    "dur_7d": {"label": "7 Day", "emoji": "⏳", "custom_emoji_id": None},
    "dur_30d": {"label": "30 Day", "emoji": "⏳", "custom_emoji_id": None},

    # Super Admin & Managers
    "qr": {"label": "Qr Code Manager", "emoji": "⚡", "custom_emoji_id": None},
    "manager": {"label": "Loader Manager", "emoji": "📂", "custom_emoji_id": None},
    "feature_editor": {"label": "Feature Editor", "emoji": "🛠️", "custom_emoji_id": None},
    "plan_editor": {"label": "Plan & Price Editor", "emoji": "💰", "custom_emoji_id": None},
    "upload_link": {"label": "Upload Setup Link", "emoji": "🔗", "custom_emoji_id": None},
    "add_key": {"label": "Add Key", "emoji": "🔑", "custom_emoji_id": None},
    "delete_key": {"label": "Delete Key", "emoji": "🗑️", "custom_emoji_id": None},
    "stock_mgr": {"label": "Stock", "emoji": "📦", "custom_emoji_id": None},

    # Sub-actions & Notices
    "change_qr": {"label": "Change Upi Qr", "emoji": "🖼️", "custom_emoji_id": None},
    "custom_qr": {"label": "Generate Custom Qr", "emoji": "🎨", "custom_emoji_id": None},
    "edit_qr_text": {"label": "Edit Qr Text", "emoji": "✏️", "custom_emoji_id": None},
    "edit_qr_emoji": {"label": "Edit Qr Emoji", "emoji": "✨", "custom_emoji_id": None},
    "reset_qr": {"label": "Reset Qr", "emoji": "🔄", "custom_emoji_id": None},
    "add_single": {"label": "Add Single Key", "emoji": "➕", "custom_emoji_id": None},
    "add_bulk": {"label": "Add Bulk Keys", "emoji": "📦", "custom_emoji_id": None},
    "del_single": {"label": "Delete Single Key", "emoji": "🗑️", "custom_emoji_id": None},
    "del_all": {"label": "Delete All Keys", "emoji": "🗑️", "custom_emoji_id": None},
    "del_platform": {"label": "Delete All Platform Keys", "emoji": "💥", "custom_emoji_id": None},
    "contact_owner": {"label": "Contact Owner", "emoji": "📞", "custom_emoji_id": None},
    "order_cancel": {"label": "Order Cancel", "emoji": "❌", "custom_emoji_id": None},
    "main_menu": {"label": "Main Menu", "emoji": "🧭", "custom_emoji_id": None},
    "back": {"label": "Back", "emoji": "🔙", "custom_emoji_id": None},
}

RELATED_FEATURE_GROUPS = {
    "purchase": ["android", "ios", "win_ios", "aurix_ios", "dur_5h", "dur_1d", "dur_2d", "dur_7d", "dur_30d"],
    "live_stock": ["android", "ios", "win_ios", "aurix_ios", "dur_5h", "dur_1d", "dur_2d", "dur_7d", "dur_30d"],
    "android": ["dur_5h", "dur_1d", "dur_2d", "dur_7d", "dur_30d"],
    "ios": ["win_ios", "aurix_ios", "dur_1d", "dur_7d", "dur_30d"],
    "super_admin": ["qr", "manager", "feature_editor", "plan_editor", "broadcast"],
    "qr": ["change_qr", "custom_qr", "edit_qr_text", "edit_qr_emoji", "reset_qr"],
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
# DYNAMIC PLANS (PRICE & DURATION EDITABLE FROM BOT)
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
# KEY GENERATOR HELPER (ANDROID & IOS)
# ============================================================
def generate_unique_license_key(platform):
    prefix = "R2F-AND" if platform == "android" else "R2F-IOS"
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
    for _ in range(max(1, min(int(count), 50))):
        key_str = generate_unique_license_key(platform)
        new_id = get_next_id("keys")
        try:
            keys_collection.insert_one({
                "id": new_id,
                "platform": platform,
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
# DYNAMIC FEATURE SYSTEM (AUTO PREMIUM EMOJI EVERYWHERE)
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
                    ceid = v.get("custom_emoji_id")
                    if isinstance(lbl, str) and lbl.strip():
                        features[k]["label"] = format_first_cap(lbl)
                    if isinstance(emo, str) and emo.strip():
                        features[k]["emoji"] = emo.strip()
                    if isinstance(ceid, str) and ceid.strip():
                        features[k]["custom_emoji_id"] = ceid.strip()
                    elif ceid is None:
                        features[k]["custom_emoji_id"] = None
    except Exception:
        pass
    return features

def update_feature_config(key, label=None, emoji=None, custom_emoji_id=None, clear_custom_emoji=False):
    features = get_features()
    if key not in features:
        return
    if label is not None and label.strip():
        features[key]["label"] = format_first_cap(label)
    if emoji is not None and emoji.strip():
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

def reset_all_features():
    settings_collection.update_one(
        {"_id": "custom_features"},
        {"$set": {"features": {k: v.copy() for k, v in DEFAULT_FEATURES.items()}}},
        upsert=True,
    )

def feat_cfg(key):
    default_item = DEFAULT_FEATURES.get(key, {"label": format_first_cap(key.replace("_", " ")), "emoji": "✦", "custom_emoji_id": None})
    cfg = get_features().get(key, default_item).copy()
    cfg["label"] = format_first_cap(cfg.get("label", ""))
    return cfg

def feat_text(key):
    f = feat_cfg(key)
    return f"{f['emoji']} {f['label']}".strip()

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

def ios_loader_feat(loader_key):
    fkey = IOS_LOADER_FEATURE_KEYS.get(loader_key, "ios")
    return feat_cfg(fkey)

def find_feature_key_by_button_text(text):
    cleaned = (text or "").strip()
    if not cleaned:
        return None
    features = get_features()
    for k, cfg in features.items():
        lbl = format_first_cap(cfg["label"])
        full_btn = f"{cfg['emoji']} {lbl}".strip()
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
            results.append((emo_char or "✦", str(ent.custom_emoji_id)))
    return results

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

def send_photo_with_custom_emojis(chat_id, photo, caption="", emoji_bindings=None, reply_markup=None):
    all_bindings = collect_all_feature_bindings(emoji_bindings)
    if all_bindings and caption:
        clean_caption = caption.replace("*", "").replace("`", "")
        rebuilt_entities = []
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

        return bot.send_photo(
            chat_id=chat_id,
            photo=photo,
            caption=clean_caption,
            caption_entities=rebuilt_entities if rebuilt_entities else None,
            reply_markup=reply_markup,
        )

    return bot.send_photo(
        chat_id=chat_id,
        photo=photo,
        caption=caption,
        reply_markup=reply_markup,
    )

# ============================================================
# CUSTOM QR EMOJI & QR TEXT CONFIG HELPERS
# ============================================================
def get_qr_config():
    qr_feat = feat_cfg("qr")
    cfg = {
        "emoji": qr_feat.get("emoji") or "⚡",
        "custom_emoji_id": qr_feat.get("custom_emoji_id"),
        "text_template": DEFAULT_QR_TEXT_TEMPLATE,
    }
    try:
        doc = loaders_collection.find_one({"loader_key": "qr_custom_config"})
        if doc:
            if isinstance(doc.get("emoji"), str) and doc["emoji"].strip():
                cfg["emoji"] = doc["emoji"].strip()
            if "custom_emoji_id" in doc:
                cid = str(doc["custom_emoji_id"]).strip() if doc.get("custom_emoji_id") else None
                cfg["custom_emoji_id"] = cid if cid else None
            if isinstance(doc.get("text_template"), str) and doc["text_template"].strip():
                cfg["text_template"] = doc["text_template"]
    except Exception:
        pass
    return cfg

def set_qr_emoji_config(emoji_char=None, custom_emoji_id=None, clear_ceid=False):
    current = get_qr_config()
    new_emo = emoji_char.strip() if (emoji_char and emoji_char.strip()) else current["emoji"]
    if clear_ceid:
        new_ceid = None
    elif custom_emoji_id is not None:
        cleaned = str(custom_emoji_id).strip()
        new_ceid = cleaned if cleaned else None
    else:
        new_ceid = current["custom_emoji_id"]

    loaders_collection.update_one(
        {"loader_key": "qr_custom_config"},
        {
            "$set": {
                "emoji": new_emo,
                "custom_emoji_id": new_ceid,
            }
        },
        upsert=True,
    )
    update_feature_config(
        "qr",
        emoji=new_emo,
        custom_emoji_id=new_ceid,
        clear_custom_emoji=clear_ceid,
    )

def set_qr_text_template(template_str):
    loaders_collection.update_one(
        {"loader_key": "qr_custom_config"},
        {"$set": {"text_template": template_str}},
        upsert=True,
    )

def reset_qr_customization():
    loaders_collection.delete_one({"loader_key": "qr_custom_config"})
    loaders_collection.delete_one({"loader_key": "static_upi_qr"})
    update_feature_config("qr", emoji="⚡", clear_custom_emoji=True)

def build_qr_caption(amount, platform, plan_display):
    qcfg = get_qr_config()
    q_emo = qcfg["emoji"]
    tmpl = qcfg["text_template"]
    try:
        rendered = tmpl.format(
            qr_emoji=q_emo,
            amount=amount,
            platform=format_first_cap(platform),
            plan=plan_display,
            upi_id=UPI_ID,
            upi_name=UPI_NAME,
            owner=OWNER_USERNAME,
        )
    except Exception:
        rendered = (
            f"{q_emo} Pay ₹{amount}\n"
            f"├ Platform: {format_first_cap(platform)}\n"
            f"├ Plan: {plan_display}\n"
            f"└ Upi: {UPI_ID}\n\n"
            f"{q_emo} Send Screenshot (Qr valid for 5 minutes)"
        )
    bindings = []
    if qcfg.get("custom_emoji_id"):
        bindings.append((q_emo, qcfg["custom_emoji_id"]))
    return rendered, bindings

def build_copy_key_button(license_key):
    try:
        copy_obj = types.CopyTextButton(text=license_key)
        return types.InlineKeyboardButton(text="📋 Copy Key", copy_text=copy_obj)
    except Exception:
        return types.InlineKeyboardButton(text="📋 Copy Key", callback_data=f"copykey_{license_key}")

def get_how_to_buy_text():
    return (
        f"{feat_text('how_to_buy')}\n\n"
        f"Tap {feat_text('purchase')}.\n\n"
        f"Select your platform ({feat_label('android')} / {feat_label('ios')}).\n\n"
        "Choose your preferred plan.\n\n"
        f"Scan the {feat_label('qr')} code and pay the exact amount within 5 minutes.\n\n"
        "Send your payment screenshot for verification.\n\n"
        "After Admin approval, your License Key will be delivered directly to your Telegram chat.\n\n"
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
# HELPER: SETUP LINKS (FIXED FOR ANDROID & IOS)
# ============================================================
def get_setup_link(platform):
    plat_key = f"setup_link_{(platform or 'android').strip().lower()}"
    doc = loaders_collection.find_one({"loader_key": plat_key})
    if doc and doc.get("setup_link"):
        link_val = str(doc["setup_link"]).strip()
        if link_val:
            return link_val
    return CHANNEL_LINK

def normalize_url(url_str):
    cleaned = (url_str or "").strip()
    if not cleaned:
        return CHANNEL_LINK
    if cleaned.startswith("http://") or cleaned.startswith("https://"):
        return cleaned
    if "." in cleaned and " " not in cleaned:
        return f"https://{cleaned}"
    return CHANNEL_LINK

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
            info_text = (
                f"{feat_emoji('support')} *User Ping*\n"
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
# BACKGROUND WORKER (AUTO DELETE EXPIRED QR AFTER 5 MIN)
# ============================================================
def send_timeout_failed_message(chat_id, user_id, order_id, qr_msg_id=None):
    time.sleep(300)
    try:
        row = orders_collection.find_one({"id": order_id}, {"status": 1})
        if row and row.get("status") in ["pending", "pending_admin"]:
            target_qr_id = qr_msg_id
            st = user_states.get(user_id)
            if st and st.get("order_id") == order_id:
                if st.get("qr_msg_id"):
                    target_qr_id = st["qr_msg_id"]
                del user_states[user_id]

            if target_qr_id:
                try:
                    bot.delete_message(chat_id, target_qr_id)
                except Exception:
                    pass

            try:
                send_formatted_with_custom_emojis(
                    chat_id,
                    f"{feat_emoji('order_cancel')} Time Expired (QR Auto Deleted)\n@{OWNER_USERNAME}",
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
    custom_id = f.get("custom_emoji_id")
    if custom_id:
        try:
            return types.KeyboardButton(
                text=label_cap,
                icon_custom_emoji_id=str(custom_id),
            )
        except TypeError:
            btn = types.KeyboardButton(text=f"{f['emoji']} {label_cap}".strip())
            try:
                btn.icon_custom_emoji_id = str(custom_id)
            except Exception:
                pass
            return btn
    return types.KeyboardButton(
        text=f"{f['emoji']} {label_cap}".strip()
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

def get_purchase_platform_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["android", "ios", "back"])
    return markup

def get_setup_platform_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["android", "ios", "back"])
    return markup

def get_super_admin_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["qr", "manager", "feature_editor", "plan_editor", "back"])
    return markup

def get_unified_loader_manager_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["upload_link", "add_key", "delete_key", "stock_mgr", "back"])
    return markup

def get_manager_platform_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["android", "ios", "back"])
    return markup

def get_qr_manager_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    add_line_by_line_rows(markup, ["change_qr", "custom_qr", "edit_qr_text", "edit_qr_emoji", "reset_qr", "back"])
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
# INLINE PLAN SENDERS & LIVE STOCK / PRICE LIST (WITH PREMIUM EMOJIS)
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

def format_inline_plan_emoji(df):
    emo = (df.get("emoji") or "⏳").strip()
    if df.get("custom_emoji_id"):
        return f"✨{emo}"
    return emo

def send_android_plans_inline(chat_id):
    markup = types.InlineKeyboardMarkup(row_width=1)
    plan_tuples = get_android_plans_tuples()
    extra_bindings = build_all_plan_emoji_bindings([dur for _, dur, _ in plan_tuples])
    for _, duration, amount in plan_tuples:
        df = dur_feat(duration)
        stock_count = keys_collection.count_documents(
            {"platform": "android", "duration": duration, "status": "unused"}
        )
        stock_tag = f"Stock: {stock_count}" if stock_count > 0 else "Out Of Stock"
        button_title = f"{format_inline_plan_emoji(df)} {df['label']} - ₹{amount} ({stock_tag})"
        cb_duration = duration.replace(" ", "_")
        markup.add(
            types.InlineKeyboardButton(
                button_title,
                callback_data=f"plan_android_{cb_duration}_{amount}",
            )
        )
    send_formatted_with_custom_emojis(
        chat_id,
        f"{feat_text('android')} — Plans\n{feat_emoji('purchase')} Choose a duration below:",
        emoji_bindings=extra_bindings,
        reply_markup=markup,
        parse_mode="Markdown",
    )

def send_ios_loaders_inline(chat_id):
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
        total_stock = sum(
            keys_collection.count_documents(
                {"platform": "ios", "duration": dur, "status": "unused"}
            )
            for _, dur, _ in plans
        )
        stock_tag = f"Stock: {total_stock}" if total_stock > 0 else "Out Of Stock"
        markup.add(
            types.InlineKeyboardButton(
                f"{lf['emoji']} {format_first_cap(loader_name)} ({stock_tag})",
                callback_data=f"ios_plan_{loader_key}",
            )
        )
    send_formatted_with_custom_emojis(
        chat_id,
        f"{feat_text('ios')} — Products\n{feat_emoji('purchase')} Choose a product below:",
        emoji_bindings=extra_bindings,
        reply_markup=markup,
        parse_mode="Markdown",
    )

def send_live_stock_and_prices(chat_id):
    extra_bindings = []
    lines = [f"{feat_text('live_stock')} & Prices\n"]
    lines.append(f"{feat_text('android')}")
    for _, duration, amount in get_android_plans_tuples():
        df = dur_feat(duration)
        if df.get("emoji") and df.get("custom_emoji_id"):
            extra_bindings.append((df["emoji"], df["custom_emoji_id"]))
        cnt = keys_collection.count_documents(
            {"platform": "android", "duration": duration, "status": "unused"}
        )
        status_txt = f"{cnt} Keys" if cnt > 0 else "Out Of Stock"
        lines.append(f"{df['emoji']} {df['label']} — ₹{amount} ({status_txt})")

    lines.append(f"\n{feat_text('ios')}")
    ios_map = get_ios_loader_plans_map()
    for loader_key, (loader_name, plans) in ios_map.items():
        lf = ios_loader_feat(loader_key)
        if lf.get("emoji") and lf.get("custom_emoji_id"):
            extra_bindings.append((lf["emoji"], lf["custom_emoji_id"]))
        lines.append(f"{lf['emoji']} {format_first_cap(loader_name)}")
        for _, duration, amount in plans:
            df = dur_feat(duration)
            if df.get("emoji") and df.get("custom_emoji_id"):
                extra_bindings.append((df["emoji"], df["custom_emoji_id"]))
            cnt = keys_collection.count_documents(
                {"platform": "ios", "duration": duration, "status": "unused"}
            )
            status_txt = f"{cnt} Keys" if cnt > 0 else "Out Of Stock"
            lines.append(f"  {df['emoji']} {df['label']} — ₹{amount} ({status_txt})")

    send_formatted_with_custom_emojis(
        chat_id,
        "\n".join(lines),
        emoji_bindings=extra_bindings,
        parse_mode="Markdown",
    )

# ============================================================
# START COMMAND (MINIMAL WELCOME TO <EXACT USER NAME>)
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
    user_name = get_raw_user_name(message.from_user)
    send_formatted_with_custom_emojis(
        message.chat.id,
        f"{feat_emoji('main_menu')} Welcome To {user_name}",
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
        send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('super_admin')} /block <id>", parse_mode="Markdown")
        return
    target_id = int(parts[1])
    if target_id == ADMIN_ID:
        send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('super_admin')} Admin Protected", parse_mode="Markdown")
        return
    blocked_collection.update_one({"user_id": target_id}, {"$set": {"user_id": target_id}}, upsert=True)
    send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('order_cancel')} User Blocked", parse_mode="Markdown")

@bot.message_handler(commands=["unblock"])
def cmd_unblock_user(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").strip().split()
    if len(parts) < 2 or not parts[1].isdigit():
        send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('super_admin')} /unblock <id>", parse_mode="Markdown")
        return
    target_id = int(parts[1])
    res = blocked_collection.delete_one({"user_id": target_id})
    if res.deleted_count > 0:
        send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('my_keys')} User Unblocked", parse_mode="Markdown")
    else:
        send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('support')} Not Found", parse_mode="Markdown")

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

        if st_type in ["waiting_upi_qr_photo", "waiting_custom_qr_amount", "waiting_qr_text_input", "waiting_qr_emoji_input"]:
            user_states[ADMIN_ID] = {"type": "qr_manager"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('qr')}*",
                parse_mode="Markdown",
                reply_markup=get_qr_manager_reply_keyboard(),
            )
            return

        if st_type in ["waiting_feat_edit_choice", "waiting_feat_new_name", "waiting_feat_new_emoji", "waiting_feat_custom_emoji_id"]:
            del user_states[ADMIN_ID]
            sa_feature_editor_handler(message)
            return

        if st_type in ["waiting_plan_new_price", "waiting_plan_new_duration"]:
            group_key = state.get("group_key", "android")
            del user_states[ADMIN_ID]
            send_plan_group_panel(message.chat.id, group_key)
            return

        if st_type in ["gen_key_menu", "waiting_gen_key_count"]:
            del user_states[ADMIN_ID]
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
            del user_states[ADMIN_ID]
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('super_admin')}*",
                parse_mode="Markdown",
                reply_markup=get_super_admin_reply_keyboard(),
            )
            return

    if user_id in user_states:
        if "qr_msg_id" in user_states[user_id] and user_states[user_id]["qr_msg_id"]:
            try:
                bot.delete_message(message.chat.id, user_states[user_id]["qr_msg_id"])
            except Exception:
                pass
        del user_states[user_id]

    send_formatted_with_custom_emojis(
        message.chat.id,
        f"*{feat_text('main_menu')}*",
        parse_mode="Markdown",
        reply_markup=get_main_menu_keyboard(user_id),
    )

# ============================================================
# PLATFORM SELECTION (PURCHASE / SETUP) - ANDROID & IOS
# ============================================================
@bot.message_handler(
    func=lambda message:
        find_feature_key_by_button_text(message.text) in ["android", "ios"]
        and user_states.get(message.from_user.id, {}).get("type") in ["purchase_platform", "setup_platform"]
)
def handle_platform_choice_button(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return
    state = user_states.get(user_id, {})
    st_type = state.get("type")
    fkey = find_feature_key_by_button_text(message.text)

    if st_type == "purchase_platform":
        del user_states[user_id]
        if fkey == "android":
            send_android_plans_inline(message.chat.id)
        elif fkey == "ios":
            send_ios_loaders_inline(message.chat.id)
        return

    if st_type == "setup_platform":
        del user_states[user_id]
        target_link = get_setup_link(fkey)
        plat_title = feat_text("android") if fkey == "android" else feat_text("ios")
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(types.InlineKeyboardButton(f"{plat_title} Setup Link", url=target_link))
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"Join our Official Channel and complete your setup to get started!\n\n{target_link}",
            reply_markup=markup,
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
        types.InlineKeyboardButton(f"{feat_text('ios')}", callback_data="genkey_plat_ios"),
    )
    send_formatted_with_custom_emojis(
        chat_id,
        f"*{feat_text('gen_key')}*\nPlatform चुनें (Android / Ios):",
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
            markup.add(
                types.InlineKeyboardButton(
                    f"{format_inline_plan_emoji(df)} {df['label']} (1 Key)",
                    callback_data=f"genkey_make_{plat}_{cb_d}_1",
                ),
                types.InlineKeyboardButton(
                    f"{format_inline_plan_emoji(df)} {df['label']} (Custom)",
                    callback_data=f"genkey_askcnt_{plat}_{cb_d}",
                ),
            )
        markup.add(types.InlineKeyboardButton("Back To Platform", callback_data="genkey_home"))
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"*{feat_text('gen_key')} — {format_first_cap(plat)}*\nDuration चुनें:",
            emoji_bindings=build_all_plan_emoji_bindings(durs),
            parse_mode="Markdown",
            reply_markup=markup,
        )
        return

    if payload.startswith("askcnt_"):
        rest = payload.replace("askcnt_", "", 1)
        plat = "android" if rest.startswith("android_") else "ios"
        dur = rest[len(plat) + 1:].replace("_", " ")
        user_states[ADMIN_ID] = {"type": "waiting_gen_key_count", "platform": plat, "duration": dur}
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"*{feat_text('gen_key')} ({format_first_cap(plat)} • {dur})*\nकितनी keys generate करनी हैं? (1 से 50 तक नंबर भेजें):",
            parse_mode="Markdown",
            reply_markup=get_back_reply_keyboard(),
        )
        return

    if payload.startswith("make_"):
        rest = payload.replace("make_", "", 1)
        plat = "android" if rest.startswith("android_") else "ios"
        tail = rest[len(plat) + 1:]
        last_us = tail.rfind("_")
        dur = tail[:last_us].replace("_", " ")
        cnt = int(tail[last_us + 1:])
        created_keys = create_and_store_keys(plat, dur, cnt)
        df = dur_feat(dur)
        keys_formatted = "\n".join(f"`{k}`" for k in created_keys)
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"*{feat_text('gen_key')} Done*\n"
            f"├ Platform: *{format_first_cap(plat)}*\n"
            f"├ Duration: *{df['emoji']} {df['label']}*\n"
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
        send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('order_cancel')} Access Denied", parse_mode="Markdown")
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
    qcfg = get_qr_config()
    ce_txt = f"`{qcfg['custom_emoji_id']}`" if qcfg.get("custom_emoji_id") else "`None`"
    send_formatted_with_custom_emojis(
        message.chat.id,
        f"*{feat_text('qr')}*\n"
        f"├ Emoji: {qcfg['emoji']} (Id: {ce_txt})\n"
        f"└ Custom Text:\n`{qcfg['text_template']}`",
        emoji_bindings=[(qcfg["emoji"], qcfg["custom_emoji_id"])] if qcfg.get("custom_emoji_id") else None,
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

# --- PLAN & PRICE EDITOR ---
def send_plan_editor_home(chat_id):
    user_states[ADMIN_ID] = {"type": "plan_editor"}
    pm = get_all_plans()
    lines = [f"*{feat_text('plan_editor')}*\nकिसी भी सेक्शन को चुनें और प्लान की **Price (₹)** या **Time (Duration)** बदलें:\n"]
    for gk, title in [("android", feat_text("android")), ("win_ios", feat_text("win_ios")), ("aurix_ios", feat_text("aurix_ios"))]:
        lines.append(f"*{title}:*")
        for p in pm[gk]:
            lines.append(f"  • {p['duration']} — ₹{p['amount']}")
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton(f"{feat_text('android')} Plans", callback_data="planedit_group_android"),
        types.InlineKeyboardButton(f"{feat_text('win_ios')} Plans", callback_data="planedit_group_win_ios"),
        types.InlineKeyboardButton(f"{feat_text('aurix_ios')} Plans", callback_data="planedit_group_aurix_ios"),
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
        parts = rest.split("_")
        gk = "win_ios" if rest.startswith("win_ios_") else ("aurix_ios" if rest.startswith("aurix_ios_") else parts[0])
        pid = rest[len(gk) + 1:]
        send_plan_item_panel(call.message.chat.id, gk, pid)
        return
    if payload.startswith("setprice_"):
        rest = payload.replace("setprice_", "", 1)
        gk = "win_ios" if rest.startswith("win_ios_") else ("aurix_ios" if rest.startswith("aurix_ios_") else rest.split("_")[0])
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
        gk = "win_ios" if rest.startswith("win_ios_") else ("aurix_ios" if rest.startswith("aurix_ios_") else rest.split("_")[0])
        pid = rest[len(gk) + 1:]
        user_states[ADMIN_ID] = {"type": "waiting_plan_new_duration", "group_key": gk, "plan_id": pid}
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"नया **Time / Duration** भेजें (उदाहरण: `5 Hour`, `12 Hour`, `1 Day`, `7 Day`, `30 Day`):",
            parse_mode="Markdown",
            reply_markup=get_back_reply_keyboard(),
        )

# --- FEATURE EDITOR ---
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
        related_lines.append(f"  • {rc['emoji']} *{rc['label']}* (`{rk}`) → Id: {cid_txt}")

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
                f"{rc['emoji']} {rc['label']}",
                callback_data=f"editfeat_mode_ceid_{rk}",
            )
        )
    markup.add(types.InlineKeyboardButton("All Features", callback_data="editfeat_back_list"))

    send_formatted_with_custom_emojis(
        chat_id,
        f"{feat_text('feature_editor')}: {curr['emoji']} *{curr['label']}* (`{fkey}`)\n"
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
        ce_status = f" → `{v['custom_emoji_id']}`" if v.get("custom_emoji_id") else ""
        summary_lines.append(f"• {v['emoji']} *{v['label']}* (`{k}`){ce_status}")

    markup = types.InlineKeyboardMarkup(row_width=2)
    for k, v in feats.items():
        markup.add(
            types.InlineKeyboardButton(f"{v['emoji']} {v['label']}", callback_data=f"editfeat_{k}")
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
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"{curr['emoji']} *{curr['label']}* (`{fkey}`) ke liye seedha **Premium Emoji** bhejein — Id khud set ho jayegi:\n"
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
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('gen_key')} *Valid Number भेजें (जैसे `1` या `5`)*", parse_mode="Markdown")
            return
        cnt = min(int(digits), 50)
        plat = state["platform"]
        dur = state["duration"]
        del user_states[ADMIN_ID]
        created_keys = create_and_store_keys(plat, dur, cnt)
        df = dur_feat(dur)
        keys_formatted = "\n".join(f"`{k}`" for k in created_keys)
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"*{feat_text('gen_key')} Done*\n"
            f"├ Platform: *{format_first_cap(plat)}*\n"
            f"├ Duration: *{df['emoji']} {df['label']}*\n"
            f"└ Generated (`{len(created_keys)}`):\n{keys_formatted}",
            emoji_bindings=build_duration_emoji_bindings(dur),
            parse_mode="Markdown",
            reply_markup=get_main_menu_keyboard(ADMIN_ID),
        )
        return

    if action_type == "waiting_plan_new_price":
        digits = re.sub(r"[^\d]", "", text)
        if not digits or int(digits) <= 0:
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('plan_editor')} *Valid Price (₹) भेजें*", parse_mode="Markdown")
            return
        new_amt = int(digits)
        gk = state["group_key"]
        pid = state["plan_id"]
        update_plan_config(gk, pid, amount=new_amt)
        del user_states[ADMIN_ID]
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{feat_emoji('plan_editor')} *Price Updated:* `₹{new_amt}`",
            parse_mode="Markdown",
        )
        send_plan_group_panel(message.chat.id, gk)
        return

    if action_type == "waiting_plan_new_duration":
        if not text:
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('plan_editor')} *Valid Time भेजें (जैसे `5 Hour` या `1 Day`)*", parse_mode="Markdown")
            return
        new_dur = " ".join(text.split())
        gk = state["group_key"]
        pid = state["plan_id"]
        update_plan_config(gk, pid, duration=new_dur)
        del user_states[ADMIN_ID]
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{feat_emoji('plan_editor')} *Time Updated:* `{new_dur}`",
            parse_mode="Markdown",
        )
        send_plan_group_panel(message.chat.id, gk)
        return

    if action_type == "waiting_feat_new_name":
        if not text:
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('feature_editor')} *Please Send A Name*", parse_mode="Markdown")
            return
        fkey = state["feat_key"]
        update_feature_config(fkey, label=text)
        curr = get_features()[fkey]
        user_states[ADMIN_ID] = {"type": "feature_editor"}
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{curr['emoji']} *{fkey}* name updated to: *{curr['label']}*",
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
                f"{emo_char} *{curr['label']}* (`{fkey}`) ke liye premium emoji auto-set ho gaya!\nId: `{ceid}`",
                emoji_bindings=[(emo_char, ceid)],
                reply_markup=get_super_admin_reply_keyboard(),
            )
            return

        if text.isdigit():
            update_feature_config(fkey, custom_emoji_id=text)
            curr = get_features()[fkey]
            user_states[ADMIN_ID] = {"type": "feature_editor"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"{curr['emoji']} *{fkey}* Custom Emoji Id set to `{text}` for *{curr['label']}*",
                parse_mode="Markdown",
                reply_markup=get_super_admin_reply_keyboard(),
            )
            return

        if text:
            update_feature_config(fkey, emoji=text)
            curr = get_features()[fkey]
            user_states[ADMIN_ID] = {"type": "feature_editor"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"{curr['emoji']} *{fkey}* emoji updated to: *{curr['label']}*",
                parse_mode="Markdown",
                reply_markup=get_super_admin_reply_keyboard(),
            )
            return

        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{feat_emoji('feature_editor')} Kripya **Premium Emoji** bhejein — Id apne aap lag jayegi.",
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
                f"नया QR Text भेजें। आप ये placeholders भी इस्तेमाल कर सकते हैं:\n"
                f"`{{qr_emoji}}`, `{{amount}}`, `{{platform}}`, `{{plan}}`, `{{upi_id}}`, `{{upi_name}}`\n\n"
                f"*Current Text:*\n`{qcfg['text_template']}`",
                parse_mode="Markdown",
                reply_markup=get_back_reply_keyboard(),
            )
        elif qr_act == "edit_qr_emoji":
            qcfg = get_qr_config()
            user_states[ADMIN_ID] = {"type": "waiting_qr_emoji_input"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('edit_qr_emoji')}*\n"
                f"QR caption के लिए **Premium Emoji**, normal emoji, या Emoji ID भेजें:\n"
                f"Current: {qcfg['emoji']} (`{qcfg.get('custom_emoji_id') or 'None'}`)",
                emoji_bindings=[(qcfg["emoji"], qcfg["custom_emoji_id"])] if qcfg.get("custom_emoji_id") else None,
                parse_mode="Markdown",
                reply_markup=get_back_reply_keyboard(),
            )
        elif qr_act == "reset_qr":
            reset_qr_customization()
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('reset_qr')} Done (QR Photo, Text & Emoji Reset)*",
                parse_mode="Markdown",
                reply_markup=get_qr_manager_reply_keyboard(),
            )
        return

    if action_type == "waiting_qr_text_input":
        if not text:
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"{feat_emoji('edit_qr_text')} *कृपया QR के लिए Text भेजें*",
                parse_mode="Markdown",
                reply_markup=get_back_reply_keyboard(),
            )
            return
        extracted = extract_custom_emoji_ids_from_message(message)
        if extracted:
            emo_char, ceid = extracted[0]
            set_qr_emoji_config(emoji_char=emo_char, custom_emoji_id=ceid)
        set_qr_text_template(text)
        user_states[ADMIN_ID] = {"type": "qr_manager"}
        preview_txt, preview_binds = build_qr_caption(100, "android", "1 Day")
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{feat_emoji('edit_qr_text')} *QR Text Saved! Preview:*\n\n{preview_txt}",
            emoji_bindings=preview_binds,
            parse_mode="Markdown",
            reply_markup=get_qr_manager_reply_keyboard(),
        )
        return

    if action_type == "waiting_qr_emoji_input":
        extracted = extract_custom_emoji_ids_from_message(message)
        if extracted:
            emo_char, ceid = extracted[0]
            set_qr_emoji_config(emoji_char=emo_char, custom_emoji_id=ceid)
            user_states[ADMIN_ID] = {"type": "qr_manager"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"{emo_char} *QR Custom Emoji Saved!*\nEmoji: {emo_char} | Id: `{ceid}`",
                emoji_bindings=[(emo_char, ceid)],
                reply_markup=get_qr_manager_reply_keyboard(),
            )
            return

        if text.isdigit():
            qcfg = get_qr_config()
            set_qr_emoji_config(emoji_char=qcfg["emoji"], custom_emoji_id=text)
            user_states[ADMIN_ID] = {"type": "qr_manager"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"{qcfg['emoji']} *QR Custom Emoji Id Saved:* `{text}`",
                emoji_bindings=[(qcfg["emoji"], text)],
                reply_markup=get_qr_manager_reply_keyboard(),
            )
            return

        if text:
            set_qr_emoji_config(emoji_char=text, custom_emoji_id=None, clear_ceid=True)
            user_states[ADMIN_ID] = {"type": "qr_manager"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"{text} *QR Emoji Updated To:* {text}",
                reply_markup=get_qr_manager_reply_keyboard(),
            )
            return

        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{feat_emoji('edit_qr_emoji')} *कृपया Premium Emoji या Emoji भेजें*",
            parse_mode="Markdown",
            reply_markup=get_back_reply_keyboard(),
        )
        return

    if action_type == "loader_manager":
        mgr_action = find_feature_key_by_button_text(text)
        if mgr_action == "upload_link":
            user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": "upload_setup_link"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('upload_link')}* — Select Platform:",
                parse_mode="Markdown",
                reply_markup=get_manager_platform_keyboard(),
            )
        elif mgr_action == "add_key":
            user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": "add_key"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('add_key')}* — Select Platform:",
                parse_mode="Markdown",
                reply_markup=get_manager_platform_keyboard(),
            )
        elif mgr_action == "delete_key":
            user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": "delete_key"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('delete_key')}* — Select Platform:",
                parse_mode="Markdown",
                reply_markup=get_manager_platform_keyboard(),
            )
        elif mgr_action == "stock_mgr":
            user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": "stock"}
            send_formatted_with_custom_emojis(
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
                send_formatted_with_custom_emojis(
                    message.chat.id,
                    f"{feat_text('android')} {feat_text('upload_link')}\nCurrent: `{curr}`\n\nSend new setup link:",
                    parse_mode="Markdown",
                    reply_markup=get_back_reply_keyboard(),
                )
            elif sub_action == "add_key":
                user_states[ADMIN_ID] = {"type": "waiting_select_key_dur", "platform": "android"}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in get_android_durations():
                    df = dur_feat(d)
                    markup.add(types.InlineKeyboardButton(f"{format_inline_plan_emoji(df)} {df['label']}", callback_data=f"admindur_android_{d.replace(' ', '_')}"))
                send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('add_key')} ({feat_text('android')})*:", parse_mode="Markdown", reply_markup=markup)
            elif sub_action == "delete_key":
                user_states[ADMIN_ID] = {"type": "delete_menu_choice", "platform": "android"}
                send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('delete_key')} ({feat_text('android')})*:", parse_mode="Markdown", reply_markup=get_delete_options_reply_keyboard())
            elif sub_action == "stock":
                user_states[ADMIN_ID] = {"type": "view_stock_select_dur", "platform": "android"}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in get_android_durations():
                    df = dur_feat(d)
                    markup.add(types.InlineKeyboardButton(f"{format_inline_plan_emoji(df)} {df['label']}", callback_data=f"admstock_android_{d.replace(' ', '_')}"))
                send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('stock_mgr')} ({feat_text('android')})*:", parse_mode="Markdown", reply_markup=markup)
            return

        if plat_fkey == "ios":
            if sub_action == "upload_setup_link":
                curr = get_setup_link("ios")
                user_states[ADMIN_ID] = {"type": "waiting_setup_link_input", "platform": "ios"}
                send_formatted_with_custom_emojis(
                    message.chat.id,
                    f"{feat_text('ios')} {feat_text('upload_link')}\nCurrent: `{curr}`\n\nSend new setup link:",
                    parse_mode="Markdown",
                    reply_markup=get_back_reply_keyboard(),
                )
            elif sub_action == "add_key":
                user_states[ADMIN_ID] = {"type": "waiting_select_key_dur", "platform": "ios"}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in get_ios_durations():
                    df = dur_feat(d)
                    markup.add(types.InlineKeyboardButton(f"{format_inline_plan_emoji(df)} {df['label']}", callback_data=f"admindur_ios_{d.replace(' ', '_')}"))
                send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('add_key')} ({feat_text('ios')})*:", parse_mode="Markdown", reply_markup=markup)
            elif sub_action == "delete_key":
                user_states[ADMIN_ID] = {"type": "delete_menu_choice", "platform": "ios"}
                send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('delete_key')} ({feat_text('ios')})*:", parse_mode="Markdown", reply_markup=get_delete_options_reply_keyboard())
            elif sub_action == "stock":
                user_states[ADMIN_ID] = {"type": "view_stock_select_dur", "platform": "ios"}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in get_ios_durations():
                    df = dur_feat(d)
                    markup.add(types.InlineKeyboardButton(f"{format_inline_plan_emoji(df)} {df['label']}", callback_data=f"admstock_ios_{d.replace(' ', '_')}"))
                send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('stock_mgr')} ({feat_text('ios')})*:", parse_mode="Markdown", reply_markup=markup)
            return

    if action_type == "waiting_setup_link_input":
        platform = state.get("platform", "android")
        if not text or "." not in text:
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"{feat_emoji('upload_link')} *Valid Link भेजें (जैसे `https://t.me/...` या `https://example.com`)*",
                parse_mode="Markdown",
                reply_markup=get_back_reply_keyboard(),
            )
            return
        final_url = normalize_url(text)
        loaders_collection.update_one(
            {"loader_key": f"setup_link_{platform}"},
            {"$set": {"setup_link": final_url}},
            upsert=True,
        )
        saved_doc = loaders_collection.find_one({"loader_key": f"setup_link_{platform}"})
        user_states[ADMIN_ID] = {"type": "loader_manager"}
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{feat_emoji('upload_link')} *{format_first_cap(platform)} Setup Link Saved*\n`{saved_doc.get('setup_link', final_url)}`",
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
        if res.deleted_count > 0:
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('del_single')} *Key Deleted*", parse_mode="Markdown")
        else:
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('del_single')} *Not Found*", parse_mode="Markdown")
        return

    if action_type == "waiting_delete_all_select_dur":
        platform = state["platform"]
        matched_dur = None
        all_durs = list(dict.fromkeys(get_android_durations() + get_ios_durations() + list(DURATION_FEATURE_KEYS.keys())))
        for d in all_durs:
            df = dur_feat(d)
            if text.lower() in [f"{df['emoji']} {df['label']}".lower(), d.lower(), df["label"].lower()]:
                matched_dur = d
                break
        if matched_dur:
            res = keys_collection.delete_many({"platform": platform, "duration": matched_dur})
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('del_all')} *Tier Wiped* (`{res.deleted_count}`)", parse_mode="Markdown")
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
        if total_users == 0:
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('broadcast')} *No Users*", parse_mode="Markdown")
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
                time.sleep(0.04)
            except Exception:
                fail_count += 1
        bot.edit_message_text(
            f"{feat_emoji('broadcast')} Broadcast Done\nSent: {sent_count} | Failed: {fail_count}",
            chat_id=message.chat.id,
            message_id=status_msg.message_id,
        )
        return

    if action_type == "waiting_upi_qr_photo":
        if not message.photo:
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('change_qr')} *Send Photo*", parse_mode="Markdown")
            return
        file_id = message.photo[-1].file_id
        loaders_collection.update_one({"loader_key": "static_upi_qr"}, {"$set": {"file_id": file_id}}, upsert=True)
        send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('change_qr')} *Qr Saved*", parse_mode="Markdown")
        return

    if action_type == "waiting_custom_qr_amount":
        try:
            amount = int(text)
            if amount <= 0:
                raise ValueError("Invalid amount")
            unique_tr = f"R2FCUST{int(time.time())}"
            upi_url = f"upi://pay?pa={UPI_ID}&pn={UPI_NAME}&am={amount}.00&cu=INR&tr={unique_tr}"
            qr_payload = build_qr_payload(upi_url, f"custom_{amount}")
            cap_txt, cap_binds = build_qr_caption(amount, "custom", f"Custom ₹{amount}")
            send_photo_with_custom_emojis(
                message.chat.id,
                photo=qr_payload,
                caption=cap_txt,
                emoji_bindings=cap_binds,
            )
        except Exception:
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('custom_qr')} *Invalid Amount*", parse_mode="Markdown")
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
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('add_single')} *Key Added*", parse_mode="Markdown")
        except DuplicateKeyError:
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('add_single')} *Duplicate Key*", parse_mode="Markdown")
        except Exception:
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('add_single')} *Save Failed*", parse_mode="Markdown")
        return

    if action_type == "waiting_bulk_keys":
        duration = state["duration"]
        platform = state.get("platform", "android")
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        if not lines:
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('add_bulk')} *Empty List*", parse_mode="Markdown")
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
            f"{feat_emoji('add_bulk')} *Bulk Added*\nAdded: `{added_count}` | Skipped: `{duplicate_count}`",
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
    lines = [f"• {emo} → `{cid}`" for emo, cid in extracted]
    send_formatted_with_custom_emojis(
        message.chat.id,
        f"{feat_emoji('feature_editor')} *Custom Emoji Ids Found:*\n" + "\n".join(lines),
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
    parts = call.data.split("_")
    platform = parts[1]
    duration = "_".join(parts[2:]).replace("_", " ")
    df = dur_feat(duration)

    user_states[ADMIN_ID] = {"type": "waiting_key_method", "platform": platform, "duration": duration}
    send_formatted_with_custom_emojis(
        call.message.chat.id,
        f"{feat_emoji('add_key')} *{format_first_cap(platform)} • {df['emoji']} {df['label']}*",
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
    parts = call.data.split("_")
    platform = parts[1]
    dur = "_".join(parts[2:]).replace("_", " ")
    df = dur_feat(dur)

    unused_keys = list(
        keys_collection.find({"platform": platform, "duration": dur, "status": "unused"}, {"license_key": 1})
    )
    total_count = len(unused_keys)
    if total_count == 0:
        send_formatted_with_custom_emojis(call.message.chat.id, f"{feat_emoji('stock_mgr')} *No Stock*", parse_mode="Markdown")
        return

    keys_text_list = [f"{idx}. `{k_doc['license_key']}`" for idx, k_doc in enumerate(unused_keys, 1)]
    chunk_size = 30
    for i in range(0, total_count, chunk_size):
        chunk = keys_text_list[i:i + chunk_size]
        chunk_str = "\n".join(chunk)
        msg_content = f"{feat_text('stock_mgr')} ({format_first_cap(platform)} • {df['emoji']} {df['label']}) — `{total_count}`\n\n{chunk_str}"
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

    if user_id in user_states:
        del user_states[user_id]

    action = find_feature_key_by_button_text(message.text)

    if action == "purchase":
        user_states[user_id] = {"type": "purchase_platform"}
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{feat_text('purchase')} — Products\nChoose a platform below:",
            reply_markup=get_purchase_platform_keyboard(),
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

        if not valid_keys:
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('my_keys')} *No Keys*", parse_mode="Markdown")
            return

        for key in valid_keys:
            key_id = key["id"]
            platform = format_first_cap(key.get("platform", "android"))
            duration = key["duration"]
            df = dur_feat(duration)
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
                f"{feat_text('my_keys')} • {platform} • {df['emoji']} {df['label']}\n"
                f"{feat_emoji('dur_1d')} {date_str}\n"
                f"{feat_emoji('add_key')} `{license_key}`",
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
        user_states[user_id] = {"type": "setup_platform"}
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"*{feat_text('setup')}*",
            reply_markup=get_setup_platform_keyboard(),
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
            f"{feat_text('support')}\nContact: @{OWNER_USERNAME}",
            reply_markup=get_support_reply_keyboard(),
            parse_mode="Markdown",
        )
        return

# ============================================================
# IOS PLANS CALLBACK
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("ios_plan_"))
def handle_ios_plan_selection(call):
    if is_blocked(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    loader_key = call.data.replace("ios_plan_", "")
    ios_map = get_ios_loader_plans_map()
    if loader_key not in ios_map:
        bot.answer_callback_query(call.id)
        return

    bot.answer_callback_query(call.id)
    loader_title, plans = ios_map[loader_key]
    lf = ios_loader_feat(loader_key)
    extra_bindings = []
    if lf.get("emoji") and lf.get("custom_emoji_id"):
        extra_bindings.append((lf["emoji"], lf["custom_emoji_id"]))
    for emo, ceid in build_all_plan_emoji_bindings([dur for _, dur, _ in plans]):
        if (emo, ceid) not in extra_bindings:
            extra_bindings.append((emo, ceid))

    markup = types.InlineKeyboardMarkup(row_width=1)
    for _, duration, amount in plans:
        df = dur_feat(duration)
        stock_count = keys_collection.count_documents(
            {"platform": "ios", "duration": duration, "status": "unused"}
        )
        stock_tag = f"Stock: {stock_count}" if stock_count > 0 else "Out Of Stock"
        btn_text = f"{format_inline_plan_emoji(df)} {format_first_cap(loader_title)} • {df['label']} - ₹{amount} ({stock_tag})"
        cb_dur = duration.replace(" ", "_")
        markup.add(
            types.InlineKeyboardButton(
                btn_text,
                callback_data=f"plan_ios_{loader_key}_{cb_dur}_{amount}",
            )
        )
    send_formatted_with_custom_emojis(
        call.message.chat.id,
        f"{lf['emoji']} {format_first_cap(loader_title)}\n{feat_emoji('purchase')} Select a duration / plan:",
        emoji_bindings=extra_bindings,
        reply_markup=markup,
        parse_mode="Markdown",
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
    btn_key = find_feature_key_by_button_text(text)
    if btn_key == "back":
        if user_id in user_states:
            del user_states[user_id]
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"*{feat_text('main_menu')}*",
            parse_mode="Markdown",
            reply_markup=get_main_menu_keyboard(user_id),
        )
        return
    if btn_key == "contact_owner":
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton(f"{feat_text('contact_owner')}", url=f"https://t.me/{OWNER_USERNAME}"))
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{feat_text('contact_owner')}: https://t.me/{OWNER_USERNAME}",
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
            bot.edit_message_text(f"{feat_emoji('del_single')} Key Deleted", call.message.chat.id, call.message.message_id)
        except Exception:
            pass

# ============================================================
# HANDLE PLAN (PURCHASE) - ANDROID & IOS
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("plan_"))
def handle_plan(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        bot.answer_callback_query(call.id)
        return

    bot.answer_callback_query(call.id)
    parts = call.data.split("_")
    platform = parts[1]
    amount = int(parts[-1])

    if platform == "ios" and len(parts) >= 5 and parts[2] in ["win", "aurix"]:
        lkey = f"{parts[2]}_ios"
        lf = ios_loader_feat(lkey)
        duration = "_".join(parts[4:-1]).replace("_", " ")
        df = dur_feat(duration)
        plan_display = f"{lf['emoji']} {lf['label']} • {df['emoji']} {df['label']}"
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
    caption_text, qr_bindings = build_qr_caption(amount, platform, plan_display)
    sent_msg = None
    try:
        if static_qr_doc and "file_id" in static_qr_doc:
            sent_msg = send_photo_with_custom_emojis(
                chat_id=call.message.chat.id,
                photo=static_qr_doc["file_id"],
                caption=caption_text,
                emoji_bindings=qr_bindings,
                reply_markup=get_payment_reply_keyboard(),
            )
        else:
            qr_payload = build_qr_payload(upi_url, f"order_{order_id}")
            sent_msg = send_photo_with_custom_emojis(
                chat_id=call.message.chat.id,
                photo=qr_payload,
                caption=caption_text,
                emoji_bindings=qr_bindings,
                reply_markup=get_payment_reply_keyboard(),
            )
    except Exception as e:
        print(f"QR SEND ERROR: {e}")
        sent_msg = send_formatted_with_custom_emojis(
            chat_id=call.message.chat.id,
            text=f"{caption_text}\n{upi_url}",
            emoji_bindings=qr_bindings + build_duration_emoji_bindings(duration),
            reply_markup=get_payment_reply_keyboard(),
        )
    qr_msg_id = sent_msg.message_id if sent_msg else None
    user_states[user_id] = {
        "type": "plan",
        "order_id": order_id,
        "platform": platform,
        "duration": duration,
        "plan_display": plan_display,
        "amount": amount,
        "timestamp": current_time,
        "qr_msg_id": qr_msg_id,
    }
    threading.Thread(
        target=send_timeout_failed_message,
        args=(call.message.chat.id, user_id, order_id, qr_msg_id),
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
        if find_feature_key_by_button_text(text) == "order_cancel" or "ORDER CANCEL" in text.upper():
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
        send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('qr')} *Send Screenshot*", parse_mode="Markdown", reply_markup=get_payment_reply_keyboard())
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
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"{feat_emoji('dur_1d')} *Verifying Payment*",
            emoji_bindings=build_duration_emoji_bindings(duration),
            parse_mode="Markdown",
            reply_markup=get_main_menu_keyboard(user_id),
        )
        markup = types.InlineKeyboardMarkup(row_width=2)
        markup.add(
            types.InlineKeyboardButton("Approve", callback_data=f"adm_yes_{order_id}"),
            types.InlineKeyboardButton("Reject", callback_data=f"adm_no_{order_id}"),
        )
        user_info = message.from_user
        username_str = f"@{user_info.username}" if user_info.username else "NO USERNAME"
        first_name = get_raw_user_name(user_info)
        admin_text = (
            f"{feat_emoji('purchase')} New Payment\n"
            f"├ User: {first_name} ({username_str})\n"
            f"├ Id: {user_id}\n"
            f"├ Platform: {format_first_cap(platform)}\n"
            f"├ Plan: {plan_display}\n"
            f"└ Amount: ₹{amount}"
        )
        try:
            bot.send_photo(
                ADMIN_ID,
                photo=message.photo[-1].file_id,
                caption=admin_text,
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
    platform = row.get("platform", "android")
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
        key_row = keys_collection.find_one(
            {"platform": platform, "duration": duration, "status": "unused"},
            {"id": 1, "license_key": 1},
        )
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
        try:
            bot.edit_message_caption(
                f"{call.message.caption}\n\n"
                f"{feat_emoji('my_keys')} Approved\n"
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

            send_formatted_with_custom_emojis(
                user_id,
                f"{feat_emoji('my_keys')} *Payment Approved*\n"
                f"├ *Platform:* *{format_first_cap(platform)}*\n"
                f"├ *Plan:* *{plan_display}*\n"
                f"└ *Key:* `{license_key}`\n\n"
                f"{feat_text('contact_owner')} @{OWNER_USERNAME}",
                emoji_bindings=build_duration_emoji_bindings(duration),
                parse_mode="Markdown",
                reply_markup=key_markup,
            )

            setup_url = get_setup_link(platform)
            setup_markup = types.InlineKeyboardMarkup(row_width=1)
            setup_markup.add(types.InlineKeyboardButton(f"{feat_text('setup')} Link", url=setup_url))

            send_formatted_with_custom_emojis(
                user_id,
                f"{feat_text('setup')}\n{setup_url}",
                parse_mode="Markdown",
                reply_markup=setup_markup,
            )
        except Exception:
            pass
    else:
        orders_collection.delete_one({"id": order_id})
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_caption(
                f"{call.message.caption}\n\n{feat_emoji('order_cancel')} Rejected",
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
            )
        except Exception:
            pass
        try:
            send_formatted_with_custom_emojis(
                user_id,
                f"{feat_emoji('order_cancel')} *Payment Rejected*",
                parse_mode="Markdown",
                reply_markup=get_main_menu_keyboard(user_id),
            )
        except Exception:
            pass

# ============================================================
# CANCEL ORDER
# ============================================================
@bot.message_handler(
    func=lambda message:
        find_feature_key_by_button_text(message.text) == "order_cancel"
        or "ORDER CANCEL" in (message.text or "").upper()
)
def handle_cancel_button(message):
    user_id = message.from_user.id
    if is_blocked(user_id):
        return

    if user_id not in user_states:
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"*{feat_text('main_menu')}*",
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
    send_formatted_with_custom_emojis(
        message.chat.id,
        f"*{feat_text('order_cancel')}*",
        parse_mode="Markdown",
        reply_markup=get_main_menu_keyboard(user_id),
    )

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
    reset_msg = (
        f"{feat_emoji('my_keys')} *Reset Request*\n"
        f"├ *User:* `{user_id}`\n"
        f"└ *Key:* `{license_key}`"
    )
    send_formatted_with_custom_emojis(ADMIN_ID, reset_msg, parse_mode="Markdown")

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
        send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('support')} *Reply User*", parse_mode="Markdown")
        return

    admin_text = (message.text or "").strip().lower()
    if admin_text == "block":
        if target_user_id == ADMIN_ID:
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('super_admin')} *Admin Protected*", parse_mode="Markdown")
            return
        try:
            blocked_collection.update_one({"user_id": target_user_id}, {"$set": {"user_id": target_user_id}}, upsert=True)
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('order_cancel')} *User Blocked*", parse_mode="Markdown")
        except Exception:
            send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('order_cancel')} *Block Failed*", parse_mode="Markdown")
        return

    try:
        bot.copy_message(chat_id=target_user_id, from_chat_id=message.chat.id, message_id=message.id)
    except Exception:
        send_formatted_with_custom_emojis(message.chat.id, f"{feat_emoji('order_cancel')} *Send Failed*", parse_mode="Markdown")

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

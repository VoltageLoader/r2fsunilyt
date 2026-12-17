import io
import os
import random
import re
import string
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

# ============================================================
# CONFIGURATION
# ============================================================
TOKEN = os.environ.get("BOT_TOKEN")
MONGODB_URI = os.environ.get("MONGODB_URI")

FAMGATEWAY_BASE_URL = "https://famgateway.in"
FAM_API_KEY = os.environ.get("FAM_API_KEY", "fam_bf363d2dcbdc43ca63e8fcefdc5e886a133d09f3").strip()

if not TOKEN:
    raise ValueError("BOT_TOKEN ENVIRONMENT VARIABLE IS NOT SET")

if not MONGODB_URI:
    raise ValueError("MONGODB_URI ENVIRONMENT VARIABLE IS NOT SET")

ADMIN_ID = 6795305850
UPI_ID = "r2fsunilyt@fam"
UPI_NAME = "R2FSUNILYT"
OWNER_USERNAME = "R2FSUNILYT"

DEFAULT_QR_TEXT_TEMPLATE = (
    "PAYMENT DETAILS\n\n"
    "AMOUNT: ₹{amount}\n"
    "PLATFORM: {platform}\n"
    "PLAN: {plan}\n"
    'UPI ID: "{upi_id}"\n\n'
    "AUTO VERIFICATION ACTIVE\n"
    "QR VALID FOR 5 MINUTES"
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

def two_word_toast(msg):
    words = [w for w in str(msg or "").strip().split() if w]
    if not words:
        return "Done Now"
    if len(words) == 1:
        return f"{words[0][:14]} Ok"
    return f"{words[0][:14]} {words[1][:14]}"

def toast_ok(call, text="Done Now"):
    try:
        bot.answer_callback_query(call.id, text=two_word_toast(text))
    except Exception:
        pass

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
# EDITABLE FEATURES & TEXTS (NO DEFAULT EMOJIS)
# ============================================================
DEFAULT_FEATURES = {
    "welcome_msg": {"label": "Welcome {name}", "emoji": "", "custom_emoji_id": None},
    "purchase_header": {"label": "Select Store For {name}", "emoji": "", "custom_emoji_id": None},

    "purchase": {"label": "Purchase Key", "emoji": "", "custom_emoji_id": None},
    "my_keys": {"label": "My Keys", "emoji": "", "custom_emoji_id": None},
    "how_to_buy": {"label": "How To Buy", "emoji": "", "custom_emoji_id": None},
    "setup": {"label": "Setup", "emoji": "", "custom_emoji_id": None},
    "live_stock": {"label": "Live Stock", "emoji": "", "custom_emoji_id": None},
    "support": {"label": "Contact Support", "emoji": "", "custom_emoji_id": None},
    "super_admin": {"label": "Super Admin", "emoji": "", "custom_emoji_id": None},
    "broadcast": {"label": "Broadcast", "emoji": "", "custom_emoji_id": None},
    "gen_key": {"label": "Generate Key", "emoji": "", "custom_emoji_id": None},

    "android": {"label": "Android", "emoji": "", "custom_emoji_id": None},
    "ios": {"label": "Ios", "emoji": "", "custom_emoji_id": None},
    "win_ios": {"label": "Win Ios", "emoji": "", "custom_emoji_id": None},
    "aurix_ios": {"label": "Aurix Ios", "emoji": "", "custom_emoji_id": None},

    "dur_5h": {"label": "5 Hour", "emoji": "", "custom_emoji_id": None},
    "dur_1d": {"label": "1 Day", "emoji": "", "custom_emoji_id": None},
    "dur_2d": {"label": "2 Day", "emoji": "", "custom_emoji_id": None},
    "dur_7d": {"label": "7 Day", "emoji": "", "custom_emoji_id": None},
    "dur_30d": {"label": "30 Day", "emoji": "", "custom_emoji_id": None},

    "qr": {"label": "Qr Code Manager", "emoji": "", "custom_emoji_id": None},
    "manager": {"label": "Loader Manager", "emoji": "", "custom_emoji_id": None},
    "feature_editor": {"label": "Feature Editor", "emoji": "", "custom_emoji_id": None},
    "plan_editor": {"label": "Plan Price Editor", "emoji": "", "custom_emoji_id": None},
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
    "del_platform": {"label": "Delete Platform Keys", "emoji": "", "custom_emoji_id": None},
    "contact_owner": {"label": "Contact Owner", "emoji": "", "custom_emoji_id": None},
    "order_cancel": {"label": "Order Cancel", "emoji": "", "custom_emoji_id": None},
    "main_menu": {"label": "Main Menu", "emoji": "", "custom_emoji_id": None},
    "back": {"label": "Back", "emoji": "", "custom_emoji_id": None},
}

FEATURE_EDITOR_GRID_KEYS = [
    "welcome_msg", "purchase_header",
    "purchase", "my_keys",
    "how_to_buy", "setup",
    "live_stock", "support",
    "super_admin", "broadcast",
    "gen_key", "android",
    "ios", "win_ios",
    "aurix_ios", "dur_5h",
    "dur_1d", "dur_2d",
    "dur_7d", "dur_30d",
    "qr", "manager",
    "feature_editor", "plan_editor",
    "upload_link", "add_key",
    "delete_key", "stock_mgr",
    "change_qr", "custom_qr",
    "edit_qr_text", "reset_qr",
    "add_single", "add_bulk",
    "del_single", "del_all",
    "del_platform", "contact_owner",
    "order_cancel", "main_menu",
    "back",
]

RELATED_FEATURE_GROUPS = {
    "purchase": ["purchase_header", "android", "ios", "win_ios", "aurix_ios", "dur_5h", "dur_1d", "dur_2d", "dur_7d", "dur_30d"],
    "live_stock": ["android", "ios", "win_ios", "aurix_ios", "dur_5h", "dur_1d", "dur_2d", "dur_7d", "dur_30d"],
    "android": ["dur_5h", "dur_1d", "dur_2d", "dur_7d", "dur_30d"],
    "ios": ["win_ios", "aurix_ios", "dur_1d", "dur_7d", "dur_30d"],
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
    loaders_collection.create_index([("loader_key", ASCENDING)], unique=True, name="unique_loader_key")
    blocked_collection.create_index([("user_id", ASCENDING)], unique=True, name="unique_blocked_user")
    users_collection.create_index([("user_id", ASCENDING)], unique=True, name="unique_user_id")
    print("MONGODB CONNECTED SUCCESSFULLY!")
except Exception as e:
    raise RuntimeError(f"MONGODB CONNECTION FAILED: {e}")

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
# KEY GENERATOR HELPER
# ============================================================
def generate_unique_license_key(platform):
    prefix = "R2F-AND" if platform == "android" else "R2F-IOS"
    alphabet = string.ascii_uppercase + string.digits
    for _ in range(50):
        part1 = "".join(random.choices(alphabet, k=5))
        part2 = "".join(random.choices(alphabet, k=5))
        candidate = f"{prefix}-{part1}-{part2}"
        if not keys_collection.find_one({"license_key": candidate}, {"_id": 1}):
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
# DYNAMIC FEATURE SYSTEM (CACHED)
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
                if k in features and isinstance(v, dict):
                    lbl = v.get("label")
                    emo = v.get("emoji")
                    ceid = v.get("custom_emoji_id")
                    if isinstance(lbl, str) and lbl.strip():
                        features[k]["label"] = lbl.strip()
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
        features[key]["label"] = label.strip()
    if emoji is not None:
        features[key]["emoji"] = emoji.strip()
    if clear_custom_emoji:
        features[key]["custom_emoji_id"] = None
        features[key]["emoji"] = ""
    elif custom_emoji_id is not None:
        cleaned_id = str(custom_emoji_id).strip()
        features[key]["custom_emoji_id"] = cleaned_id if cleaned_id else None

    _FEATURES_CACHE["data"] = features
    _FEATURES_CACHE["expires_at"] = time.time() + 60.0

    settings_collection.update_one(
        {"_id": "custom_features"},
        {"$set": {"features": features}},
        upsert=True,
    )

def reset_all_features():
    reset_map = {k: v.copy() for k, v in DEFAULT_FEATURES.items()}
    _FEATURES_CACHE["data"] = reset_map
    _FEATURES_CACHE["expires_at"] = time.time() + 60.0
    settings_collection.update_one(
        {"_id": "custom_features"},
        {"$set": {"features": reset_map}},
        upsert=True,
    )

def feat_cfg(key):
    default_item = DEFAULT_FEATURES.get(key, {"label": format_first_cap(key.replace("_", " ")), "emoji": "", "custom_emoji_id": None})
    return get_features().get(key, default_item).copy()

def feat_text(key, user_name=None):
    f = feat_cfg(key)
    lbl = f.get("label", "")
    if user_name is not None:
        lbl = lbl.replace("{name}", str(user_name)).replace("{user}", str(user_name))
    emo = (f.get("emoji") or "").strip()
    return f"{emo} {lbl}".strip() if emo else lbl.strip()

def feat_emoji(key):
    return (feat_cfg(key).get("emoji") or "").strip()

def feat_label(key, user_name=None):
    lbl = feat_cfg(key).get("label", "")
    if user_name is not None:
        lbl = lbl.replace("{name}", str(user_name)).replace("{user}", str(user_name))
    return lbl.strip()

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

def is_order_cancel_text(text):
    cleaned = (text or "").strip().lower()
    if not cleaned:
        return False
    if cleaned == "order cancel" or "order cancel" in cleaned:
        return True
    cfg = feat_cfg("order_cancel")
    lbl = (cfg.get("label") or "Order Cancel").strip().lower()
    emo = (cfg.get("emoji") or "").strip().lower()
    full_btn = f"{emo} {lbl}".strip()
    return cleaned in {lbl, full_btn}

def find_feature_key_by_button_text(text):
    cleaned = (text or "").strip()
    if not cleaned:
        return None
    if is_order_cancel_text(cleaned):
        return "order_cancel"
    features = get_features()
    for k, cfg in features.items():
        lbl = (cfg.get("label") or "").strip()
        emo = (cfg.get("emoji") or "").strip()
        full_btn = f"{emo} {lbl}".strip()
        if cleaned.lower() in [full_btn.lower(), lbl.lower(), format_first_cap(lbl).lower()]:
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
        "order_id": order_ref,
    }
    rendered, custom_ents = render_template_and_entities(
        qcfg["text_template"],
        token_map=qcfg.get("token_map") or [],
        context_vars=ctx,
    )
    if order_ref and "ORDER ID:" not in rendered.upper():
        rendered = f"{rendered}\nORDER ID: `{order_ref}`"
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
        f"Select {feat_label('android')} / {feat_label('ios')}.\n\n"
        "Choose plan.\n\n"
        f"Scan {feat_label('qr')} and pay within 5 minutes.\n\n"
        "Auto verification active.\n\n"
        "Key delivered automatically.\n\n"
        f"{feat_text('contact_owner')}: @{OWNER_USERNAME}"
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
        raise RuntimeError("FAM_API_KEY missing")

    url = f"{FAMGATEWAY_BASE_URL}/api/create-order"
    payload = {
        "api_key": FAM_API_KEY,
        "amount": float(amount),
        "customer_name": str(customer_name or "User"),
    }
    resp = http_session.post(url, headers=_fam_headers(), json=payload, timeout=7)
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
        "upi_id": d.get("upi_id") or UPI_ID,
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
# HELPER: SETUP LINKS (ONLY BOT-CONFIGURED)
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

# ============================================================
# HELPER: CHECK IF USER IS BLOCKED
# ============================================================
def is_blocked(user_id):
    if user_id == ADMIN_ID:
        return False
    return blocked_collection.find_one({"user_id": user_id}, {"_id": 1}) is not None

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
# AUTO PAYMENT VERIFICATION & KEY DELIVERY
# ============================================================
def auto_fulfill_order(order_id, chat_id=None, qr_msg_id=None, payment_info=None):
    locked_order = orders_collection.find_one_and_update(
        {"id": order_id, "status": "pending"},
        {"$set": {"status": "processing"}},
        return_document=True,
    )
    if not locked_order:
        return False, "already_handled"

    user_id = locked_order["user_id"]
    platform = locked_order.get("platform", "android")
    duration = locked_order["duration"]
    plan_display = locked_order.get("plan_display", duration)

    key_row = keys_collection.find_one(
        {"platform": platform, "duration": duration, "status": "unused"},
        {"id": 1, "license_key": 1},
    )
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
    utr_val = (payment_info or {}).get("utr") or ""
    utr_line = f"\n├ UTR: `{utr_val}`" if utr_val else ""

    key_markup = types.InlineKeyboardMarkup(row_width=1)
    key_markup.add(build_copy_key_button(license_key))

    send_formatted_with_custom_emojis(
        user_id,
        f"{feat_text('my_keys')}\n"
        f"├ Platform: *{format_first_cap(platform)}*\n"
        f"├ Plan: *{plan_display}*\n"
        f"├ Key: `{license_key}`{utr_line}\n\n"
        f"{feat_text('contact_owner')} @{OWNER_USERNAME}",
        emoji_bindings=build_duration_emoji_bindings(duration),
        parse_mode="Markdown",
        reply_markup=key_markup,
    )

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
                send_formatted_with_custom_emojis(
                    ADMIN_ID,
                    f"{feat_text('my_keys')}\n"
                    f"├ Order: `{gateway_order_id}`\n"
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
                send_formatted_with_custom_emojis(
                    chat_id,
                    f"{feat_text('order_cancel')}\n@{OWNER_USERNAME}",
                    parse_mode="Markdown",
                    reply_markup=get_main_menu_keyboard(user_id),
                )
            except Exception:
                pass
    except Exception as e:
        print(f"TIMEOUT WORKER ERROR: {e}")

# ============================================================
# KEYBOARDS (2 OPTIONS PER ROW, USER-SET EMOJIS ONLY)
# ============================================================
def build_reply_keyboard_button(feat_key):
    f = feat_cfg(feat_key)
    label_str = (f.get("label") or "").strip()
    emo = (f.get("emoji") or "").strip()
    custom_id = f.get("custom_emoji_id")
    display_text = f"{emo} {label_str}".strip() if emo else label_str
    if custom_id:
        try:
            return types.KeyboardButton(
                text=display_text,
                icon_custom_emoji_id=str(custom_id),
            )
        except TypeError:
            btn = types.KeyboardButton(text=display_text)
            try:
                btn.icon_custom_emoji_id = str(custom_id)
            except Exception:
                pass
            return btn
    return types.KeyboardButton(text=display_text)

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
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(
        types.InlineKeyboardButton(feat_text("android"), callback_data="shop_android"),
        types.InlineKeyboardButton(feat_text("ios"), callback_data="shop_ios"),
    )
    return markup

def get_setup_platform_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(
        types.InlineKeyboardButton(feat_text("android"), callback_data="setup_android"),
        types.InlineKeyboardButton(feat_text("ios"), callback_data="setup_ios"),
    )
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
    emo = (df.get("emoji") or "").strip()
    return f"{emo} " if emo else ""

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
        button_title = f"{format_inline_plan_prefix(df)}{df['label']} - ₹{amount} ({stock_tag})"
        cb_duration = duration.replace(" ", "_")
        markup.add(
            types.InlineKeyboardButton(
                button_title,
                callback_data=f"plan_android_{cb_duration}_{amount}",
            )
        )
    send_formatted_with_custom_emojis(
        chat_id,
        f"{feat_text('android')} - {feat_text('purchase')}",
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
        prefix = f"{lf['emoji']} " if lf.get("emoji") else ""
        markup.add(
            types.InlineKeyboardButton(
                f"{prefix}{lf.get('label') or format_first_cap(loader_name)} ({stock_tag})",
                callback_data=f"ios_plan_{loader_key}",
            )
        )
    send_formatted_with_custom_emojis(
        chat_id,
        f"{feat_text('ios')} - {feat_text('purchase')}",
        emoji_bindings=extra_bindings,
        reply_markup=markup,
        parse_mode="Markdown",
    )

def send_live_stock_and_prices(chat_id):
    extra_bindings = []
    lines = [f"{feat_text('live_stock')}\n"]
    lines.append(f"{feat_text('android')}")
    for _, duration, amount in get_android_plans_tuples():
        df = dur_feat(duration)
        if df.get("emoji") and df.get("custom_emoji_id"):
            extra_bindings.append((df["emoji"], df["custom_emoji_id"]))
        cnt = keys_collection.count_documents(
            {"platform": "android", "duration": duration, "status": "unused"}
        )
        status_txt = f"{cnt} Keys" if cnt > 0 else "Out Of Stock"
        prefix = f"{df['emoji']} " if df.get("emoji") else ""
        lines.append(f"{prefix}{df['label']} - ₹{amount} ({status_txt})")

    lines.append(f"\n{feat_text('ios')}")
    ios_map = get_ios_loader_plans_map()
    for loader_key, (loader_name, plans) in ios_map.items():
        lf = ios_loader_feat(loader_key)
        if lf.get("emoji") and lf.get("custom_emoji_id"):
            extra_bindings.append((lf["emoji"], lf["custom_emoji_id"]))
        l_pref = f"{lf['emoji']} " if lf.get("emoji") else ""
        lines.append(f"{l_pref}{lf.get('label') or format_first_cap(loader_name)}")
        for _, duration, amount in plans:
            df = dur_feat(duration)
            if df.get("emoji") and df.get("custom_emoji_id"):
                extra_bindings.append((df["emoji"], df["custom_emoji_id"]))
            cnt = keys_collection.count_documents(
                {"platform": "ios", "duration": duration, "status": "unused"}
            )
            status_txt = f"{cnt} Keys" if cnt > 0 else "Out Of Stock"
            d_pref = f"{df['emoji']} " if df.get("emoji") else ""
            lines.append(f"  {d_pref}{df['label']} - ₹{amount} ({status_txt})")

    send_formatted_with_custom_emojis(
        chat_id,
        "\n".join(lines),
        emoji_bindings=extra_bindings,
        parse_mode="Markdown",
    )

# ============================================================
# START COMMAND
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
        feat_text("welcome_msg", user_name=user_name),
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
        send_formatted_with_custom_emojis(message.chat.id, "/block <id>", parse_mode="Markdown")
        return
    target_id = int(parts[1])
    if target_id == ADMIN_ID:
        send_formatted_with_custom_emojis(message.chat.id, "Admin Protected", parse_mode="Markdown")
        return
    blocked_collection.update_one({"user_id": target_id}, {"$set": {"user_id": target_id}}, upsert=True)
    send_formatted_with_custom_emojis(message.chat.id, "User Blocked", parse_mode="Markdown")

@bot.message_handler(commands=["unblock"])
def cmd_unblock_user(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").strip().split()
    if len(parts) < 2 or not parts[1].isdigit():
        send_formatted_with_custom_emojis(message.chat.id, "/unblock <id>", parse_mode="Markdown")
        return
    target_id = int(parts[1])
    res = blocked_collection.delete_one({"user_id": target_id})
    if res.deleted_count > 0:
        send_formatted_with_custom_emojis(message.chat.id, "User Unblocked", parse_mode="Markdown")
    else:
        send_formatted_with_custom_emojis(message.chat.id, "Not Found", parse_mode="Markdown")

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
# INLINE STORE + SETUP CALLBACKS
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data in ["shop_android", "shop_ios"])
def handle_store_platform_callback(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        toast_ok(call, "Blocked User")
        return
    toast_ok(call, "Store Opened")
    user_states[user_id] = {"type": "purchase_platform"}
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
    if call.data == "shop_android":
        send_android_plans_inline(call.message.chat.id)
    else:
        send_ios_loaders_inline(call.message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data in ["setup_android", "setup_ios"])
def handle_setup_platform_callback(call):
    if is_blocked(call.from_user.id):
        toast_ok(call, "Blocked User")
        return
    platform = "android" if call.data == "setup_android" else "ios"
    target_link = get_setup_link(platform)
    title = feat_label("android") if platform == "android" else feat_label("ios")
    toast_ok(call, "Setup Ready")
    if target_link:
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(types.InlineKeyboardButton(f"{feat_text('setup')} - {title}", url=target_link))
        try:
            bot.edit_message_text(
                f"*{title}*\n{target_link}",
                call.message.chat.id, call.message.message_id,
                reply_markup=markup, parse_mode="Markdown",
            )
        except Exception:
            send_formatted_with_custom_emojis(
                call.message.chat.id,
                f"*{title}*\n{target_link}",
                reply_markup=markup, parse_mode="Markdown",
            )
    else:
        msg = f"*{title}*\n@{OWNER_USERNAME}"
        try:
            bot.edit_message_text(msg, call.message.chat.id, call.message.message_id, parse_mode="Markdown")
        except Exception:
            send_formatted_with_custom_emojis(call.message.chat.id, msg, parse_mode="Markdown")

# ============================================================
# BROADCAST FEATURE HANDLER (ADMIN)
# ============================================================
@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "broadcast")
def broadcast_prompt(message):
    user_states[ADMIN_ID] = {"type": "waiting_broadcast_message"}
    send_formatted_with_custom_emojis(
        message.chat.id,
        f"*{feat_text('broadcast')}*",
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
        types.InlineKeyboardButton(feat_text("android"), callback_data="genkey_plat_android"),
        types.InlineKeyboardButton(feat_text("ios"), callback_data="genkey_plat_ios"),
    )
    send_formatted_with_custom_emojis(
        chat_id,
        f"*{feat_text('gen_key')}*",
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
        toast_ok(call, "Admin Only")
        return
    payload = call.data.replace("genkey_", "", 1)

    if payload == "home":
        toast_ok(call, "Back Menu")
        send_generate_key_home(call.message.chat.id)
        return

    if payload.startswith("plat_"):
        toast_ok(call, "Select Plan")
        plat = payload.replace("plat_", "", 1)
        durs = get_android_durations() if plat == "android" else get_ios_durations()
        markup = types.InlineKeyboardMarkup(row_width=2)
        for d in durs:
            df = dur_feat(d)
            cb_d = d.replace(" ", "_")
            pref = f"{df['emoji']} " if df.get("emoji") else ""
            markup.add(
                types.InlineKeyboardButton(
                    f"{pref}{df['label']} (1)",
                    callback_data=f"genkey_make_{plat}_{cb_d}_1",
                ),
                types.InlineKeyboardButton(
                    f"{pref}{df['label']} (Count)",
                    callback_data=f"genkey_askcnt_{plat}_{cb_d}",
                ),
            )
        markup.add(types.InlineKeyboardButton(feat_text("back"), callback_data="genkey_home"))
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"*{feat_text('gen_key')}*",
            emoji_bindings=build_all_plan_emoji_bindings(durs),
            parse_mode="Markdown",
            reply_markup=markup,
        )
        return

    if payload.startswith("askcnt_"):
        toast_ok(call, "Enter Count")
        rest = payload.replace("askcnt_", "", 1)
        plat = "android" if rest.startswith("android_") else "ios"
        dur = rest[len(plat) + 1:].replace("_", " ")
        user_states[ADMIN_ID] = {"type": "waiting_gen_key_count", "platform": plat, "duration": dur}
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"*{feat_text('gen_key')} ({dur})*",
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
        toast_ok(call, "Keys Created")
        df = dur_feat(dur)
        keys_formatted = "\n".join(f"`{k}`" for k in created_keys)
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"*{feat_text('gen_key')}*\n"
            f"├ {df['label']}\n"
            f"└ `{len(created_keys)}`:\n{keys_formatted}",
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
        send_formatted_with_custom_emojis(message.chat.id, "Access Denied", parse_mode="Markdown")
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
    lines = [f"*{feat_text('plan_editor')}*\n"]
    for gk, title in [("android", feat_text("android")), ("win_ios", feat_text("win_ios")), ("aurix_ios", feat_text("aurix_ios"))]:
        lines.append(f"*{title}:*")
        for p in pm[gk]:
            lines.append(f"  {p['duration']} — ₹{p['amount']}")
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton(feat_text("android"), callback_data="planedit_group_android"),
        types.InlineKeyboardButton(feat_text("win_ios"), callback_data="planedit_group_win_ios"),
        types.InlineKeyboardButton(feat_text("aurix_ios"), callback_data="planedit_group_aurix_ios"),
        types.InlineKeyboardButton("Reset Plans", callback_data="planedit_reset_all"),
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
                f"{p['duration']} — ₹{p['amount']}",
                callback_data=f"planedit_item_{group_key}_{pid}",
            )
        )
    markup.add(types.InlineKeyboardButton(feat_text("back"), callback_data="planedit_home"))
    send_formatted_with_custom_emojis(
        chat_id,
        f"*{feat_text('plan_editor')}*",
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
        types.InlineKeyboardButton("Edit Price", callback_data=f"planedit_setprice_{group_key}_{plan_id}"),
        types.InlineKeyboardButton("Edit Time", callback_data=f"planedit_setdur_{group_key}_{plan_id}"),
    )
    markup.add(types.InlineKeyboardButton(feat_text("back"), callback_data=f"planedit_group_{group_key}"))
    send_formatted_with_custom_emojis(
        chat_id,
        f"*{feat_text('plan_editor')}*\n"
        f"├ Time: *{target['duration']}*\n"
        f"└ Price: *₹{target['amount']}*",
        parse_mode="Markdown",
        reply_markup=markup,
    )

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "plan_editor")
def sa_plan_editor_handler(message):
    send_plan_editor_home(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("planedit_"))
def handle_plan_editor_callback(call):
    if call.from_user.id != ADMIN_ID:
        toast_ok(call, "Admin Only")
        return
    payload = call.data.replace("planedit_", "", 1)
    if payload == "home":
        toast_ok(call, "Back Menu")
        send_plan_editor_home(call.message.chat.id)
        return
    if payload == "reset_all":
        reset_all_plans()
        toast_ok(call, "Plans Reset")
        send_plan_editor_home(call.message.chat.id)
        return
    if payload.startswith("group_"):
        toast_ok(call, "Section Opened")
        gk = payload.replace("group_", "", 1)
        send_plan_group_panel(call.message.chat.id, gk)
        return
    if payload.startswith("item_"):
        toast_ok(call, "Plan Selected")
        rest = payload.replace("item_", "", 1)
        parts = rest.split("_")
        gk = "win_ios" if rest.startswith("win_ios_") else ("aurix_ios" if rest.startswith("aurix_ios_") else parts[0])
        pid = rest[len(gk) + 1:]
        send_plan_item_panel(call.message.chat.id, gk, pid)
        return
    if payload.startswith("setprice_"):
        toast_ok(call, "Send Price")
        rest = payload.replace("setprice_", "", 1)
        gk = "win_ios" if rest.startswith("win_ios_") else ("aurix_ios" if rest.startswith("aurix_ios_") else rest.split("_")[0])
        pid = rest[len(gk) + 1:]
        user_states[ADMIN_ID] = {"type": "waiting_plan_new_price", "group_key": gk, "plan_id": pid}
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            "Price (₹):",
            parse_mode="Markdown",
            reply_markup=get_back_reply_keyboard(),
        )
        return
    if payload.startswith("setdur_"):
        toast_ok(call, "Send Time")
        rest = payload.replace("setdur_", "", 1)
        gk = "win_ios" if rest.startswith("win_ios_") else ("aurix_ios" if rest.startswith("aurix_ios_") else rest.split("_")[0])
        pid = rest[len(gk) + 1:]
        user_states[ADMIN_ID] = {"type": "waiting_plan_new_duration", "group_key": gk, "plan_id": pid}
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            "Time:",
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
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(
        types.InlineKeyboardButton("Edit Text", callback_data=f"editfeat_mode_name_{fkey}"),
        types.InlineKeyboardButton("Clear Emoji", callback_data=f"editfeat_clear_ceid_{fkey}"),
    )
    for i in range(0, len(related_keys), 2):
        pair = related_keys[i:i + 2]
        row_btns = []
        for rk in pair:
            rc = feats[rk]
            r_pref = f"{rc['emoji']} " if rc.get("emoji") else ""
            row_btns.append(
                types.InlineKeyboardButton(
                    f"{r_pref}{rc['label']}",
                    callback_data=f"editfeat_mode_ceid_{rk}",
                )
            )
        markup.row(*row_btns)
    markup.add(types.InlineKeyboardButton(feat_text("back"), callback_data="editfeat_back_list"))

    pref = f"{curr['emoji']} " if curr.get("emoji") else ""
    cid_txt = f"`{curr['custom_emoji_id']}`" if curr.get("custom_emoji_id") else "`None`"
    send_formatted_with_custom_emojis(
        chat_id,
        f"*{feat_text('feature_editor')}*\n"
        f"├ {pref}*{curr['label']}* (`{fkey}`)\n"
        f"└ Emoji Id: {cid_txt}",
        parse_mode="Markdown",
        reply_markup=markup,
    )

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and find_feature_key_by_button_text(message.text) == "feature_editor")
def sa_feature_editor_handler(message):
    user_states[ADMIN_ID] = {"type": "feature_editor"}
    feats = get_features()

    markup = types.InlineKeyboardMarkup(row_width=2)
    ordered_keys = [k for k in FEATURE_EDITOR_GRID_KEYS if k in feats] + [
        k for k in feats.keys() if k not in FEATURE_EDITOR_GRID_KEYS
    ]
    for i in range(0, len(ordered_keys), 2):
        pair = ordered_keys[i:i + 2]
        row_btns = []
        for k in pair:
            v = feats[k]
            pref = f"{v['emoji']} " if v.get("emoji") else ""
            row_btns.append(
                types.InlineKeyboardButton(f"{pref}{v['label']}", callback_data=f"editfeat_{k}")
            )
        markup.row(*row_btns)

    markup.add(types.InlineKeyboardButton("Reset All", callback_data="editfeat_reset_all"))
    send_formatted_with_custom_emojis(
        message.chat.id,
        f"*{feat_text('feature_editor')}*",
        parse_mode="Markdown",
        reply_markup=markup,
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("editfeat_"))
def handle_edit_feature_callback(call):
    if call.from_user.id != ADMIN_ID:
        toast_ok(call, "Admin Only")
        return

    payload = call.data.replace("editfeat_", "", 1)
    if payload == "back_list":
        toast_ok(call, "Editor List")
        sa_feature_editor_handler(call.message)
        return

    if payload == "reset_all":
        reset_all_features()
        toast_ok(call, "All Reset")
        user_states[ADMIN_ID] = {"type": "feature_editor"}
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"*{feat_text('feature_editor')}*",
            parse_mode="Markdown",
            reply_markup=get_super_admin_reply_keyboard(),
        )
        return

    if payload.startswith("mode_name_"):
        toast_ok(call, "Send Text")
        fkey = payload.replace("mode_name_", "", 1)
        curr = get_features().get(fkey, DEFAULT_FEATURES[fkey])
        user_states[ADMIN_ID] = {"type": "waiting_feat_new_name", "feat_key": fkey}
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"`{curr['label']}`",
            parse_mode="Markdown",
            reply_markup=get_back_reply_keyboard(),
        )
        return

    if payload.startswith("mode_ceid_"):
        toast_ok(call, "Send Emoji")
        fkey = payload.replace("mode_ceid_", "", 1)
        curr = get_features().get(fkey, DEFAULT_FEATURES[fkey])
        user_states[ADMIN_ID] = {"type": "waiting_feat_custom_emoji_id", "feat_key": fkey}
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"*{curr['label']}*",
            parse_mode="Markdown",
            reply_markup=get_back_reply_keyboard(),
        )
        return

    if payload.startswith("clear_ceid_"):
        fkey = payload.replace("clear_ceid_", "", 1)
        update_feature_config(fkey, clear_custom_emoji=True)
        toast_ok(call, "Emoji Cleared")
        send_feature_edit_panel(call.message.chat.id, fkey)
        return

    fkey = payload
    if fkey not in DEFAULT_FEATURES:
        toast_ok(call, "Not Found")
        return

    toast_ok(call, "Edit Opened")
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
            send_formatted_with_custom_emojis(message.chat.id, "Invalid Number", parse_mode="Markdown")
            return
        cnt = min(int(digits), 50)
        plat = state["platform"]
        dur = state["duration"]
        user_states.pop(ADMIN_ID, None)
        created_keys = create_and_store_keys(plat, dur, cnt)
        df = dur_feat(dur)
        keys_formatted = "\n".join(f"`{k}`" for k in created_keys)
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"*{feat_text('gen_key')}*\n"
            f"├ {df['label']}\n"
            f"└ `{len(created_keys)}`:\n{keys_formatted}",
            emoji_bindings=build_duration_emoji_bindings(dur),
            parse_mode="Markdown",
            reply_markup=get_main_menu_keyboard(ADMIN_ID),
        )
        return

    if action_type == "waiting_plan_new_price":
        digits = re.sub(r"[^\d]", "", text)
        if not digits or int(digits) <= 0:
            send_formatted_with_custom_emojis(message.chat.id, "Invalid Price", parse_mode="Markdown")
            return
        new_amt = int(digits)
        gk = state["group_key"]
        pid = state["plan_id"]
        update_plan_config(gk, pid, amount=new_amt)
        user_states.pop(ADMIN_ID, None)
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"*₹{new_amt}*",
            parse_mode="Markdown",
        )
        send_plan_group_panel(message.chat.id, gk)
        return

    if action_type == "waiting_plan_new_duration":
        if not text:
            send_formatted_with_custom_emojis(message.chat.id, "Invalid Time", parse_mode="Markdown")
            return
        new_dur = " ".join(text.split())
        gk = state["group_key"]
        pid = state["plan_id"]
        update_plan_config(gk, pid, duration=new_dur)
        user_states.pop(ADMIN_ID, None)
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"*{new_dur}*",
            parse_mode="Markdown",
        )
        send_plan_group_panel(message.chat.id, gk)
        return

    if action_type == "waiting_feat_new_name":
        if not text:
            send_formatted_with_custom_emojis(message.chat.id, "Empty Text", parse_mode="Markdown")
            return
        fkey = state["feat_key"]
        update_feature_config(fkey, label=text)
        curr = get_features()[fkey]
        user_states[ADMIN_ID] = {"type": "feature_editor"}
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"*{curr['label']}*",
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
                f"{emo_char} *{curr['label']}* (`{ceid}`)",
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
                f"*{curr['label']}* (`{text}`)",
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
                f"{text} *{curr['label']}*",
                parse_mode="Markdown",
                reply_markup=get_super_admin_reply_keyboard(),
            )
            return

        send_formatted_with_custom_emojis(
            message.chat.id,
            "Send Emoji",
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
                f"`{{amount}}`, `{{platform}}`, `{{plan}}`, `{{upi_id}}`\n\n"
                f"`{qcfg['text_template']}`",
                parse_mode="Markdown",
                reply_markup=get_back_reply_keyboard(),
            )
        elif qr_act == "reset_qr":
            reset_qr_customization()
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('reset_qr')}*",
                parse_mode="Markdown",
                reply_markup=get_qr_manager_reply_keyboard(),
            )
        return

    if action_type == "waiting_qr_text_input":
        if not text and not extract_custom_emoji_tokens_from_message(message):
            send_formatted_with_custom_emojis(
                message.chat.id,
                "Empty Text",
                parse_mode="Markdown",
                reply_markup=get_back_reply_keyboard(),
            )
            return
        tmpl_with_tokens, token_map = build_template_from_message_with_tokens(message)
        set_qr_text_and_emojis(tmpl_with_tokens, token_map=token_map)
        user_states[ADMIN_ID] = {"type": "qr_manager"}
        preview_txt, preview_binds, _ = build_qr_caption(35, "android", "5 Hour")
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"*{feat_text('edit_qr_text')}*\n\n{preview_txt}",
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
                f"*{feat_text('upload_link')}*",
                parse_mode="Markdown",
                reply_markup=get_manager_platform_keyboard(),
            )
        elif mgr_action == "add_key":
            user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": "add_key"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('add_key')}*",
                parse_mode="Markdown",
                reply_markup=get_manager_platform_keyboard(),
            )
        elif mgr_action == "delete_key":
            user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": "delete_key"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('delete_key')}*",
                parse_mode="Markdown",
                reply_markup=get_manager_platform_keyboard(),
            )
        elif mgr_action == "stock_mgr":
            user_states[ADMIN_ID] = {"type": "waiting_loader_action_platform", "sub_action": "stock"}
            send_formatted_with_custom_emojis(
                message.chat.id,
                f"*{feat_text('stock_mgr')}*",
                parse_mode="Markdown",
                reply_markup=get_manager_platform_keyboard(),
            )
        return

    if action_type == "waiting_loader_action_platform":
        sub_action = state["sub_action"]
        plat_fkey = find_feature_key_by_button_text(text)
        if plat_fkey == "android":
            if sub_action == "upload_setup_link":
                curr = get_setup_link("android") or "None"
                user_states[ADMIN_ID] = {"type": "waiting_setup_link_input", "platform": "android"}
                send_formatted_with_custom_emojis(
                    message.chat.id,
                    f"{feat_text('android')} {feat_text('upload_link')}\n`{curr}`",
                    parse_mode="Markdown",
                    reply_markup=get_back_reply_keyboard(),
                )
            elif sub_action == "add_key":
                user_states[ADMIN_ID] = {"type": "waiting_select_key_dur", "platform": "android"}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in get_android_durations():
                    df = dur_feat(d)
                    pref = f"{df['emoji']} " if df.get("emoji") else ""
                    markup.add(types.InlineKeyboardButton(f"{pref}{df['label']}", callback_data=f"admindur_android_{d.replace(' ', '_')}"))
                send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('add_key')}*", parse_mode="Markdown", reply_markup=markup)
            elif sub_action == "delete_key":
                user_states[ADMIN_ID] = {"type": "delete_menu_choice", "platform": "android"}
                send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('delete_key')}*", parse_mode="Markdown", reply_markup=get_delete_options_reply_keyboard())
            elif sub_action == "stock":
                user_states[ADMIN_ID] = {"type": "view_stock_select_dur", "platform": "android"}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in get_android_durations():
                    df = dur_feat(d)
                    pref = f"{df['emoji']} " if df.get("emoji") else ""
                    markup.add(types.InlineKeyboardButton(f"{pref}{df['label']}", callback_data=f"admstock_android_{d.replace(' ', '_')}"))
                send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('stock_mgr')}*", parse_mode="Markdown", reply_markup=markup)
            return

        if plat_fkey == "ios":
            if sub_action == "upload_setup_link":
                curr = get_setup_link("ios") or "None"
                user_states[ADMIN_ID] = {"type": "waiting_setup_link_input", "platform": "ios"}
                send_formatted_with_custom_emojis(
                    message.chat.id,
                    f"{feat_text('ios')} {feat_text('upload_link')}\n`{curr}`",
                    parse_mode="Markdown",
                    reply_markup=get_back_reply_keyboard(),
                )
            elif sub_action == "add_key":
                user_states[ADMIN_ID] = {"type": "waiting_select_key_dur", "platform": "ios"}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in get_ios_durations():
                    df = dur_feat(d)
                    pref = f"{df['emoji']} " if df.get("emoji") else ""
                    markup.add(types.InlineKeyboardButton(f"{pref}{df['label']}", callback_data=f"admindur_ios_{d.replace(' ', '_')}"))
                send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('add_key')}*", parse_mode="Markdown", reply_markup=markup)
            elif sub_action == "delete_key":
                user_states[ADMIN_ID] = {"type": "delete_menu_choice", "platform": "ios"}
                send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('delete_key')}*", parse_mode="Markdown", reply_markup=get_delete_options_reply_keyboard())
            elif sub_action == "stock":
                user_states[ADMIN_ID] = {"type": "view_stock_select_dur", "platform": "ios"}
                markup = types.InlineKeyboardMarkup(row_width=2)
                for d in get_ios_durations():
                    df = dur_feat(d)
                    pref = f"{df['emoji']} " if df.get("emoji") else ""
                    markup.add(types.InlineKeyboardButton(f"{pref}{df['label']}", callback_data=f"admstock_ios_{d.replace(' ', '_')}"))
                send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('stock_mgr')}*", parse_mode="Markdown", reply_markup=markup)
            return

    if action_type == "waiting_setup_link_input":
        platform = state.get("platform", "android")
        if not text or "." not in text:
            send_formatted_with_custom_emojis(
                message.chat.id,
                "Invalid Link",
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
            f"*{feat_text('upload_link')}*\n`{saved_doc.get('setup_link', final_url)}`",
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
            send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('del_single')}*", parse_mode="Markdown")
        else:
            send_formatted_with_custom_emojis(message.chat.id, "Not Found", parse_mode="Markdown")
        return

    if action_type == "waiting_delete_all_select_dur":
        platform = state["platform"]
        matched_dur = None
        all_durs = list(dict.fromkeys(get_android_durations() + get_ios_durations() + list(DURATION_FEATURE_KEYS.keys())))
        for d in all_durs:
            df = dur_feat(d)
            pref = f"{df['emoji']} " if df.get("emoji") else ""
            if text.lower() in [f"{pref}{df['label']}".strip().lower(), d.lower(), df["label"].lower()]:
                matched_dur = d
                break
        if matched_dur:
            res = keys_collection.delete_many({"platform": platform, "duration": matched_dur})
            send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('del_all')}* (`{res.deleted_count}`)", parse_mode="Markdown")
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
            send_formatted_with_custom_emojis(message.chat.id, "No Users", parse_mode="Markdown")
            return
        sent_count = 0
        fail_count = 0
        status_msg = send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('broadcast')}*", parse_mode="Markdown")
        for u in users:
            uid = u["user_id"]
            if uid == ADMIN_ID or is_blocked(uid):
                continue
            try:
                bot.copy_message(chat_id=uid, from_chat_id=message.chat.id, message_id=message.id)
                sent_count += 1
                time.sleep(0.025)
            except Exception:
                fail_count += 1
        bot.edit_message_text(
            f"{feat_label('broadcast')}\nSent: {sent_count} | Failed: {fail_count}",
            chat_id=message.chat.id,
            message_id=status_msg.message_id,
        )
        return

    if action_type == "waiting_upi_qr_photo":
        if not message.photo:
            send_formatted_with_custom_emojis(message.chat.id, "Send Photo", parse_mode="Markdown")
            return
        file_id = message.photo[-1].file_id
        loaders_collection.update_one({"loader_key": "static_upi_qr"}, {"$set": {"file_id": file_id}}, upsert=True)
        send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('change_qr')}*", parse_mode="Markdown")
        return

    if action_type == "waiting_custom_qr_amount":
        try:
            amount = int(text)
            if amount <= 0:
                raise ValueError("Invalid amount")
            fg_order = famgateway_create_order(amount, customer_name="CustomQR")
            payable_amt = fg_order["payable_amount"]
            qr_photo = fg_order.get("qr_url") or build_qr_payload(
                fg_order.get("upi_intent") or f"upi://pay?pa={UPI_ID}&pn={UPI_NAME}&am={payable_amt}&cu=INR",
                f"custom_{amount}",
            )
            cap_txt, cap_binds, cap_ents = build_qr_caption(
                payable_amt,
                "custom",
                f"₹{amount}",
                order_ref=fg_order["gateway_order_id"],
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
            send_formatted_with_custom_emojis(message.chat.id, f"`{e}`", parse_mode="Markdown")
        return

    if text.startswith("/"):
        user_states.pop(user_id, None)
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
            send_formatted_with_custom_emojis(message.chat.id, f"*{feat_text('add_single')}*", parse_mode="Markdown")
        except DuplicateKeyError:
            send_formatted_with_custom_emojis(message.chat.id, "Duplicate Key", parse_mode="Markdown")
        except Exception:
            send_formatted_with_custom_emojis(message.chat.id, "Save Failed", parse_mode="Markdown")
        return

    if action_type == "waiting_bulk_keys":
        duration = state["duration"]
        platform = state.get("platform", "android")
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        if not lines:
            send_formatted_with_custom_emojis(message.chat.id, "Empty List", parse_mode="Markdown")
            return
        added_count, duplicate_count = 0, 0
        for key in lines:
            try:
                existing = keys_collection.find_one({"platform": platform, "license_key": key}, {"_id": 1})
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
            f"*{feat_text('add_bulk')}*\nAdded: `{added_count}` | Skipped: `{duplicate_count}`",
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
    lines = [f"{emo} `{cid}`" for emo, cid in extracted]
    send_formatted_with_custom_emojis(
        message.chat.id,
        "\n".join(lines),
        emoji_bindings=extracted,
        parse_mode="Markdown",
    )

# ============================================================
# INLINE CALLBACKS FOR ADMIN DURATION & STOCK
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("admindur_"))
def handle_admin_duration_inline(call):
    if call.from_user.id != ADMIN_ID:
        toast_ok(call, "Admin Only")
        return
    toast_ok(call, "Choose Method")
    parts = call.data.split("_")
    platform = parts[1]
    duration = "_".join(parts[2:]).replace("_", " ")
    df = dur_feat(duration)

    user_states[ADMIN_ID] = {"type": "waiting_key_method", "platform": platform, "duration": duration}
    pref = f"{df['emoji']} " if df.get("emoji") else ""
    send_formatted_with_custom_emojis(
        call.message.chat.id,
        f"*{feat_text('add_key')}*\n{pref}{df['label']}",
        emoji_bindings=build_duration_emoji_bindings(duration),
        parse_mode="Markdown",
        reply_markup=get_key_method_reply_keyboard(),
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("admstock_"))
def handle_admin_stock_inline(call):
    if call.from_user.id != ADMIN_ID:
        toast_ok(call, "Admin Only")
        return
    parts = call.data.split("_")
    platform = parts[1]
    dur = "_".join(parts[2:]).replace("_", " ")
    df = dur_feat(dur)

    unused_keys = list(
        keys_collection.find({"platform": platform, "duration": dur, "status": "unused"}, {"license_key": 1})
    )
    total_count = len(unused_keys)
    if total_count == 0:
        toast_ok(call, "No Stock")
        send_formatted_with_custom_emojis(call.message.chat.id, "No Stock", parse_mode="Markdown")
        return

    toast_ok(call, "Stock Loaded")
    keys_text_list = [f"{idx}. `{k_doc['license_key']}`" for idx, k_doc in enumerate(unused_keys, 1)]
    pref = f"{df['emoji']} " if df.get("emoji") else ""
    chunk_size = 30
    for i in range(0, total_count, chunk_size):
        chunk = keys_text_list[i:i + chunk_size]
        chunk_str = "\n".join(chunk)
        msg_content = f"*{feat_text('stock_mgr')}* ({pref}{df['label']}) — `{total_count}`\n\n{chunk_str}"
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
        user_states[user_id] = {"type": "purchase_platform"}
        u_name = get_raw_user_name(message.from_user)
        send_formatted_with_custom_emojis(
            message.chat.id,
            feat_text("purchase_header", user_name=u_name),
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
            send_formatted_with_custom_emojis(message.chat.id, "No Keys", parse_mode="Markdown")
            return

        for key in valid_keys:
            key_id = key["id"]
            platform = format_first_cap(key.get("platform", "android"))
            duration = key["duration"]
            df = dur_feat(duration)
            license_key = key["license_key"]
            assigned_at = key.get("assigned_at", current_time)
            date_str = time.strftime("%d-%m-%Y %H:%M", time.localtime(assigned_at))
            pref = f"{df['emoji']} " if df.get("emoji") else ""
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
                f"*{feat_text('my_keys')}*\n"
                f"├ {platform} • {pref}{df['label']}\n"
                f"├ {date_str}\n"
                f"└ `{license_key}`",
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
            f"*{feat_text('support')}*\n@{OWNER_USERNAME}",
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
        toast_ok(call, "Blocked User")
        return
    loader_key = call.data.replace("ios_plan_", "")
    ios_map = get_ios_loader_plans_map()
    if loader_key not in ios_map:
        toast_ok(call, "Not Found")
        return

    toast_ok(call, "Plans Loaded")
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
    loader_title, plans = ios_map[loader_key]
    lf = ios_loader_feat(loader_key)
    extra_bindings = []
    if lf.get("emoji") and lf.get("custom_emoji_id"):
        extra_bindings.append((lf["emoji"], lf["custom_emoji_id"]))
    for emo, ceid in build_all_plan_emoji_bindings([dur for _, dur, _ in plans]):
        if (emo, ceid) not in extra_bindings:
            extra_bindings.append((emo, ceid))

    l_pref = f"{lf['emoji']} " if lf.get("emoji") else ""
    l_lbl = lf.get("label") or format_first_cap(loader_title)

    markup = types.InlineKeyboardMarkup(row_width=1)
    for _, duration, amount in plans:
        df = dur_feat(duration)
        stock_count = keys_collection.count_documents(
            {"platform": "ios", "duration": duration, "status": "unused"}
        )
        stock_tag = f"Stock: {stock_count}" if stock_count > 0 else "Out Of Stock"
        btn_text = f"{format_inline_plan_prefix(df)}{l_lbl} • {df['label']} - ₹{amount} ({stock_tag})"
        cb_dur = duration.replace(" ", "_")
        markup.add(
            types.InlineKeyboardButton(
                btn_text,
                callback_data=f"plan_ios_{loader_key}_{cb_dur}_{amount}",
            )
        )
    send_formatted_with_custom_emojis(
        call.message.chat.id,
        f"*{l_pref}{l_lbl}*",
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
        markup.add(types.InlineKeyboardButton(feat_text("contact_owner"), url=f"https://t.me/{OWNER_USERNAME}"))
        send_formatted_with_custom_emojis(
            message.chat.id,
            f"https://t.me/{OWNER_USERNAME}",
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
        toast_ok(call, "Blocked User")
        return

    try:
        key_id = int(call.data.split("_")[1])
    except Exception:
        toast_ok(call, "Invalid Id")
        return
    result = keys_collection.delete_one({"id": key_id, "assigned_to": user_id})
    toast_ok(call, "Key Deleted")
    if result.deleted_count > 0:
        try:
            bot.edit_message_text("Key Deleted", call.message.chat.id, call.message.message_id)
        except Exception:
            pass

# ============================================================
# HANDLE PLAN (QR ONLY — NO LINK / NO EXTRA MESSAGE)
# ============================================================
@bot.callback_query_handler(func=lambda call: call.data.startswith("plan_"))
def handle_plan(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        toast_ok(call, "Blocked User")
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
        lf = ios_loader_feat(lkey)
        duration = "_".join(parts[4:-1]).replace("_", " ")
        df = dur_feat(duration)
        l_pref = f"{lf['emoji']} " if lf.get("emoji") else ""
        d_pref = f"{df['emoji']} " if df.get("emoji") else ""
        plan_display = f"{l_pref}{lf['label']} • {d_pref}{df['label']}"
    else:
        duration = "_".join(parts[2:-1]).replace("_", " ")
        df = dur_feat(duration)
        d_pref = f"{df['emoji']} " if df.get("emoji") else ""
        plan_display = f"{d_pref}{df['label']}"

    unused_cnt = keys_collection.count_documents(
        {"platform": platform, "duration": duration, "status": "unused"}
    )
    if unused_cnt <= 0:
        toast_ok(call, "Out Stock")
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"*Out Of Stock* ({format_first_cap(platform)} • {df['label']})",
            parse_mode="Markdown",
        )
        return

    try:
        fg_order = famgateway_create_order(
            amount=amount,
            customer_name=get_raw_user_name(call.from_user),
        )
    except Exception as e:
        toast_ok(call, "Gateway Error")
        send_formatted_with_custom_emojis(
            call.message.chat.id,
            f"`{e}`",
            parse_mode="Markdown",
        )
        return

    toast_ok(call, "Qr Ready")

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
        "platform": platform,
        "duration": duration,
        "plan_display": plan_display,
        "amount": amount,
        "payable_amount": payable_amount,
        "created_at": current_time,
        "status": "pending",
    })

    caption_text, qr_bindings, qr_custom_ents = build_qr_caption(
        payable_amount,
        platform,
        plan_display,
        order_ref=gateway_order_id,
        upi_vpa=gw_upi_id,
    )

    sent_msg = None
    try:
        photo_target = qr_url or build_qr_payload(
            upi_intent or f"upi://pay?pa={gw_upi_id}&pn={UPI_NAME}&am={payable_amount}&cu=INR&tr={gateway_order_id}",
            f"order_{order_id}",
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
        "platform": platform,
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
        toast_ok(call, "Admin Only")
        return

    parts = call.data.split("_")
    action = parts[1]
    order_id = int(parts[2])
    row = orders_collection.find_one({"id": order_id})
    if not row:
        toast_ok(call, "Order Missing")
        return
    user_id = row["user_id"]
    platform = row.get("platform", "android")
    duration = row["duration"]
    plan_display = row.get("plan_display", duration)
    status = row["status"]
    if status not in ["pending", "pending_admin"]:
        toast_ok(call, "Already Done")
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
            toast_ok(call, "Out Stock")
            return
        key_id = key_row["id"]
        license_key = key_row["license_key"]
        assigned_key = keys_collection.find_one_and_update(
            {"id": key_id, "status": "unused"},
            {"$set": {"status": "used", "assigned_to": user_id, "assigned_at": time.time()}},
            return_document=True,
        )
        if not assigned_key:
            toast_ok(call, "Key Taken")
            return
        orders_collection.update_one({"id": order_id}, {"$set": {"status": "approved"}})
        toast_ok(call, "Order Approved")
        try:
            bot.edit_message_caption(
                f"{call.message.caption}\n\n"
                f"Approved\n"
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
                f"*{feat_text('my_keys')}*\n"
                f"├ *{format_first_cap(platform)}*\n"
                f"├ *{plan_display}*\n"
                f"└ `{license_key}`\n\n"
                f"{feat_text('contact_owner')} @{OWNER_USERNAME}",
                emoji_bindings=build_duration_emoji_bindings(duration),
                parse_mode="Markdown",
                reply_markup=key_markup,
            )

        except Exception:
            pass
    else:
        orders_collection.delete_one({"id": order_id})
        toast_ok(call, "Order Rejected")
        try:
            bot.edit_message_caption(
                f"{call.message.caption}\n\nRejected",
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
            )
        except Exception:
            pass
        try:
            send_formatted_with_custom_emojis(
                user_id,
                f"*{feat_text('order_cancel')}*",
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
    toast_ok(call, "Key Copied")
    try:
        bot.send_message(call.message.chat.id, f"`{license_key}`", parse_mode="Markdown")
    except Exception:
        pass

@bot.callback_query_handler(func=lambda call: call.data.startswith("reset_"))
def handle_reset_key(call):
    user_id = call.from_user.id
    if is_blocked(user_id):
        toast_ok(call, "Blocked User")
        return

    license_key = call.data.replace("reset_", "")
    toast_ok(call, "Reset Sent")
    reset_msg = (
        f"*{feat_text('my_keys')}*\n"
        f"├ User: `{user_id}`\n"
        f"└ Key: `{license_key}`"
    )
    send_formatted_with_custom_emojis(ADMIN_ID, reset_msg, parse_mode="Markdown")

# ============================================================
# CATCH-ALL: FORWARD USER MESSAGES TO ADMIN
# ============================================================
@bot.message_handler(
    func=lambda message:
        message.from_user.id != ADMIN_ID
        and message.from_user.id not in user_states
        and not is_order_cancel_text(message.text),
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
        send_formatted_with_custom_emojis(message.chat.id, "Reply User", parse_mode="Markdown")
        return

    admin_text = (message.text or "").strip().lower()
    if admin_text == "block":
        if target_user_id == ADMIN_ID:
            send_formatted_with_custom_emojis(message.chat.id, "Admin Protected", parse_mode="Markdown")
            return
        try:
            blocked_collection.update_one({"user_id": target_user_id}, {"$set": {"user_id": target_user_id}}, upsert=True)
            send_formatted_with_custom_emojis(message.chat.id, "User Blocked", parse_mode="Markdown")
        except Exception:
            send_formatted_with_custom_emojis(message.chat.id, "Block Failed", parse_mode="Markdown")
        return

    try:
        bot.copy_message(chat_id=target_user_id, from_chat_id=message.chat.id, message_id=message.id)
    except Exception:
        send_formatted_with_custom_emojis(message.chat.id, "Send Failed", parse_mode="Markdown")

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
    bot.infinity_polling(timeout=25, long_polling_timeout=25, skip_pending=True)

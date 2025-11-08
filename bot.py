# exact_style_mono_bot.py
# Requirements:
# pip install pyTelegramBotAPI requests

import re
import json
import time
import threading
from io import BytesIO

import requests
import telebot

# ====== CONFIG ======
BOT_TOKEN = "8515698108:AAHZKY5RhqcQ7vBDgbdI3ck8assbIQ0lR2s"   # <-- put your bot token here
BASE_API = "https://database-tgbot.m2hgamerz-prince.workers.dev"  # <-- no trailing slash
AUTO_DELETE_SECONDS = 600   # 10 minutes
CACHE_TTL = 60
MAX_SHOW = 8

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
simple_cache = {}

# ===== helpers =====
def build_api_url(phone):
    return f"{BASE_API}/?mobile={phone}"

def clean_address(addr):
    if not addr:
        return ""
    s = str(addr)
    s = s.replace("!f-", " ").replace("!f", " ").replace("!pocket-", " ").replace("!!", " ").replace("!", ", ")
    s = re.sub(r"\s{2,}", " ", s).strip()
    s = re.sub(r'^[, ]+|[, ]+$', '', s)
    return s

def extract_records(resp_json):
    if not resp_json:
        return []
    if isinstance(resp_json, dict):
        r = resp_json.get("result")
        if isinstance(r, dict) and isinstance(r.get("result"), list):
            return r.get("result", [])
        if isinstance(r, list):
            return r
        if isinstance(resp_json.get("result"), list):
            return resp_json.get("result")
    if isinstance(resp_json, list):
        return resp_json
    return []

def dedupe(records):
    seen = set()
    out = []
    for rec in records:
        mobile = str(rec.get("mobile", "")).strip()
        idnum = str(rec.get("id_number", "")).strip()
        key = (mobile, idnum)
        if key in seen:
            continue
        seen.add(key)
        out.append(rec)
    return out

def safe_get(rec, *keys):
    for k in keys:
        v = rec.get(k)
        if v:
            return v
    return None

def escape_html(text):
    if text is None:
        return ""
    return (str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&#39;"))

def mono(val):
    """Escape & wrap in code tag for monospace copy."""
    return f"<code>{escape_html(val)}</code>"

def build_block(rec):
    """Build one block in requested format."""
    lines = []

    link = safe_get(rec, 'link', 'profile_link', 'url')
    if link:
        lines.append(f"ᯓ ʟɪɴᴋ » {mono(link)}")

    login = safe_get(rec, 'login', 'provider', 'service')
    if login:
        lines.append(f"ᯓ ʟᴏɢɪɴ » {mono(login)}")

    username = safe_get(rec, 'name', 'username')
    if username:
        lines.append(f"ᯓ ᴜѕᴇʀɴᴀᴍᴇ » {mono(username.strip())}")

    mobile = rec.get('mobile')
    if mobile:
        lines.append(f"ᯓ ᴘʜᴏɴᴇ » {mono(mobile.strip())}")

    email = rec.get('email')
    if email:
        lines.append(f"ᯓ ᴇᴍᴀɪʟ » {mono(email.strip())}")

    pwd = safe_get(rec, 'password', 'pass', 'pwd')
    if pwd:
        lines.append(f"ᯓ ᴘᴀꜱꜱᴡᴏʀᴅ » {mono(pwd)}")

    country = rec.get('country')
    if country:
        lines.append(f"ᯓ ᴄᴏᴜɴᴛʀʏ » {mono(country)}")

    # dialcode detection
    dial = rec.get('dialcode') or rec.get('dial_code') or rec.get('country_code')
    if not dial and mobile:
        digits = re.sub(r"[^\d]", "", str(mobile))
        if len(digits) == 10:
            dial = "+91"
    if dial:
        lines.append(f"ᯓ ᴅɪᴀʟᴄᴏᴅᴇ » {mono(dial)}")

    ip = rec.get('ip')
    if ip:
        lines.append(f"ᯓ ɪᴘ » {mono(ip)}")

    dev = safe_get(rec, 'dev', 'developer', 'helper', 'dev_by')
    if dev:
        lines.append(f"ᯓ ᴅᴇᴠ » {mono(dev)}")

    # address last
    addr = rec.get('address')
    if addr:
        addr_clean = clean_address(addr)
        if addr_clean:
            lines.append(f"ᯓ ᴀᴅᴅʀᴇss » {mono(addr_clean)}")

    return "\n".join(lines)

def build_final_text(records, phone):
    header = "ʜɪ ɴᴇᴡ ʜɪᴛ 🖤."
    parts = [header, ""]
    parts.append(f"ᯓ ᴘʜᴏɴᴇ » {mono(phone)}")
    parts.append("")

    for rec in records[:MAX_SHOW]:
        block = build_block(rec)
        if block:
            parts.append(block)
            parts.append("")

    if len(records) > MAX_SHOW:
        parts.append(f"ᯓ ᴏᴛʜᴇʀs » {mono(str(len(records) - MAX_SHOW))} more (use file download)")

    parts.append("")
    parts.append("ᯓ ᴅᴇᴠ » @SCARYBOLYOWNER")
    parts.append("⚠️ᴅᴀᴛᴀ ᴡɪʟʟ ʙᴇ ᴀᴜᴛᴏ-ᴅᴇʟᴇᴛᴇᴅ ɪɴ 10 ᴍɪɴᴜᴛᴇs [ᴄᴏᴘʏ ɪꜰ ɴᴇᴇᴅᴇᴅ].")

    return "\n".join(part for part in parts if part is not None)

# auto-delete
def schedule_delete(chat_id, message_id, delay=AUTO_DELETE_SECONDS):
    def _del():
        time.sleep(delay)
        try:
            bot.delete_message(chat_id, message_id)
        except Exception:
            pass
    threading.Thread(target=_del, daemon=True).start()

# ===== handlers =====
@bot.message_handler(commands=['start','help'])
def cmd_start(m):
    bot.send_message(m.chat.id,
                     "👋 Send a mobile number Example: 9812345678\n"
                     "")

@bot.message_handler(func=lambda m: True, content_types=['text'])
def handle_lookup(m):
    chat_id = m.chat.id
    text = m.text.strip()
    digits = re.sub(r"[^\d]", "", text)
    if len(digits) < 10:
        bot.send_message(chat_id, "⚠️ Please send a valid mobile number (at least 10 digits).")
        return

    phone = digits
    now = time.time()
    cached = simple_cache.get(phone)
    if cached and (now - cached[0]) < CACHE_TTL:
        full_json = cached[1]
    else:
        bot.send_message(chat_id, f"⏳ Fetching data for Database No. {mono(phone)} ...")
        try:
            r = requests.get(build_api_url(phone), timeout=12)
        except Exception as e:
            bot.send_message(chat_id, f"🚫 API request failed: {escape_html(str(e))}")
            return

        if r.status_code == 404:
            bot.send_message(chat_id, "❌ No record found for this number.")
            return
        if r.status_code != 200:
            bot.send_message(chat_id, f"⚠️ API error: HTTP {r.status_code}")
            return

        try:
            full_json = r.json()
        except Exception:
            txt = r.text or "(empty)"
            if len(txt) > 3500:
                bio = BytesIO(txt.encode("utf-8"))
                bio.name = f"lookup_{phone}.txt"
                bot.send_document(chat_id, bio)
                return
            else:
                sent = bot.send_message(chat_id, f"ʜɪ ɴᴇᴡ ʜɪᴛ.\n\n{escape_html(txt)}\n\n⚠️ Copy this, it auto-deletes in 10 minutes.")
                schedule_delete(chat_id, sent.message_id)
                return

        simple_cache[phone] = (now, full_json)

    records = extract_records(full_json)
    records = dedupe(records)

    if not records:
        bot.send_message(chat_id, "🔎 No records found for this number.")
        return

    out = build_final_text(records, phone)
    if len(out) > 3500:
        # send full JSON file and note
        text_bytes = json.dumps(full_json, ensure_ascii=False, indent=2).encode("utf-8")
        bio = BytesIO(text_bytes)
        bio.name = f"lookup_{phone}.json"
        bot.send_document(chat_id, bio)
        note = bot.send_message(chat_id, f"📂 Found {len(records)} records for {mono(phone)}. Full data sent as file.\n⚠️ This note will auto-delete in 10 minutes.")
        schedule_delete(chat_id, note.message_id)
        return

    sent = bot.send_message(chat_id, out, disable_web_page_preview=True)
    schedule_delete(chat_id, sent.message_id)

# ===== run =====
if __name__ == "__main__":
    print("✅ Server Run Successfully...")
    bot.infinity_polling(timeout=60, long_polling_timeout=60)
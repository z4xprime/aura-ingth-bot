"""
AURA // INGTH — AI Creator Growth Bot (@AuraIngthBot)
Multi-Language (EN, Hinglish, HI, MR, TA, RU, TE, BN) + 5-Key Gemini Auto-Failover +
Anti-Cheat (20s Watch Timer, Live Clock Check, Filename Blocker, SHA-256 Duplicate Check).
"""

import asyncio
import base64
import hashlib
import html
import json
import logging
import os
import re
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType, ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

load_dotenv()

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("AuraIngthBot")
logging.getLogger("httpx").setLevel(logging.WARNING)

# ==============================================================================
# CONFIGURATION
# ==============================================================================
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
GEMINI_MODELS = [
    m.strip()
    for m in os.getenv(
        "GEMINI_MODELS",
        "gemini-2.5-flash-lite,gemini-2.5-flash,gemini-2.0-flash",
    ).split(",")
    if m.strip()
]

SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "").strip()
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").strip().rstrip("/")
PORT = int(os.getenv("PORT", "10000"))

GROUP_CHAT_ID = os.getenv("GROUP_CHAT_ID", "").strip()
ADMIN_IDS = {
    int(x.strip())
    for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
}

CREDITS_PER_DROP = 3
MIN_WATCH_SECONDS = int(os.getenv("MIN_WATCH_SECONDS", "20"))
IST = timezone(timedelta(hours=5, minutes=30))
USER_WATCH_TIMERS: Dict[int, float] = {}

NICHES = [
    "Tech & AI",
    "Gaming",
    "Vlogs & Lifestyle",
    "Comedy & Memes",
    "Education & Finance",
    "Art & Edits",
]

NICHE_EXAMPLES = {
    "Tech & AI": "Top 3 free AI tools jo 10 ghante ka kaam 5 minute me kar dein",
    "Gaming": "Free Fire headshot sensitivity & secret 1v4 clutch trick",
    "Vlogs & Lifestyle": "24 hours budget solo mini-vlog challenge",
    "Comedy & Memes": "POV: Jab exam se ek raat pehle dost bole syllabus kitna hai",
    "Education & Finance": "Students 500 per month se smart investing kaise start karein",
    "Art & Edits": "Normal photo ko 30 sec me cinematic dark aesthetic reel me kaise badlein",
}

# Language Code -> (Button Label, Full Name for AI Prompt)
LANGUAGES = {
    "hinglish": ("🇮🇳 Hinglish", "Hinglish (Hindi written in English script)"),
    "en": ("🇬🇧 English", "English"),
    "hi": ("🇮🇳 हिन्दी", "Hindi (Devanagari)"),
    "mr": ("🇮🇳 मराठी", "Marathi"),
    "ta": ("🇮🇳 தமிழ்", "Tamil"),
    "ru": ("🇷🇺 Русский", "Russian"),
    "te": ("🇮🇳 తెలుగు", "Telugu"),
    "bn": ("🇮🇳 বাংলা", "Bengali"),
}

UI_TEXT = {
    "hinglish": {
        "welcome": (
            "✦ <b>Welcome to AURA // INGTH AI</b> ✦\n\n"
            "Chhote creators ka AI-powered growth circle — <b>Zero Spam, 100% Real Reach</b>.\n"
            "• <code>/support</code> → 3 videos lo (20s timer start)\n"
            "• Fresh full screenshot bhejo → AI verify karke <b>+1 Credit</b> dega\n"
            "• <b>3 Credits</b> = <code>/drop &lt;link&gt;</code>\n"
            "• Language badalne ke liye: <code>/lang</code>\n\n"
            "👇 <b>Pehle apni Language ya Niche select karo:</b>"
        ),
        "lang_saved": "✅ Language set: <b>{lang}</b>\nAb apna <b>Niche</b> select karo:",
        "niche_saved": "✅ Niche set: <b>{niche}</b>\n\nAb <code>/support</code> dabao ya <code>/coach &lt;idea&gt;</code> try karo!",
        "timer_wait": "⏱️ <b>Itni jaldi nahi!</b> Video poora dekho — abhi <b>{rem}s</b> baaki hain watch timer me.",
        "verifying": "🔍 AI live time, authenticity aur duplicate check kar raha hai...",
        "dup": "❌ <b>Duplicate Screenshot!</b> Yeh pehle submit ho chuka hai. Naya fresh screenshot bhejo.",
        "fake_file": "🚫 <b>Downloaded/Fake File Detected!</b>\n• {note}\nApne phone se seedha fresh screenshot lekar bhejo.",
    },
    "en": {
        "welcome": (
            "✦ <b>Welcome to AURA // INGTH AI</b> ✦\n\n"
            "AI-powered growth circle for small creators — <b>Zero Spam, Real Reach</b>.\n"
            "• <code>/support</code> → Get 3 videos (20s watch timer starts)\n"
            "• Send a fresh uncropped screenshot → AI verifies & gives <b>+1 Credit</b>\n"
            "• <b>3 Credits</b> = <code>/drop &lt;link&gt;</code>\n"
            "• Change language anytime: <code>/lang</code>\n\n"
            "👇 <b>Select your Language or Niche:</b>"
        ),
        "lang_saved": "✅ Language set: <b>{lang}</b>\nNow select your <b>Niche</b>:",
        "niche_saved": "✅ Niche set: <b>{niche}</b>\n\nTap <code>/support</code> to earn credits or try <code>/coach &lt;idea&gt;</code>!",
        "timer_wait": "⏱️ <b>Too fast!</b> Watch the full video — <b>{rem}s</b> left on your watch timer.",
        "verifying": "🔍 AI is verifying live clock, authenticity & duplicates...",
        "dup": "❌ <b>Duplicate Screenshot!</b> Already submitted before. Send a fresh screenshot.",
        "fake_file": "🚫 <b>Downloaded/Fake File Detected!</b>\n• {note}\nSend a fresh native screenshot directly from your phone.",
    },
    "hi": {
        "welcome": (
            "✦ <b>AURA // INGTH AI में आपका स्वागत है</b> ✦\n\n"
            "छोटे क्रिएटर्स की AI ग्रोथ कम्युनिटी — <b>ज़ीरो स्पैम, असली रीच</b>।\n"
            "• <code>/support</code> → 3 वीडियो लें (20s टाइमर शुरू)\n"
            "• फ्रेश फुल स्क्रीनशॉट भेजें → AI वेरिफ़ाई करके <b>+1 Credit</b> देगा\n"
            "• <b>3 Credits</b> = <code>/drop &lt;link&gt;</code>\n"
            "• भाषा बदलने के लिए: <code>/lang</code>\n\n"
            "👇 <b>अपनी भाषा या Niche चुनें:</b>"
        ),
        "lang_saved": "✅ भाषा सेट हुई: <b>{lang}</b>\nअब अपना <b>Niche</b> चुनें:",
        "niche_saved": "✅ Niche सेट हुआ: <b>{niche}</b>\n\nअब <code>/support</code> दबाएं या <code>/coach &lt;idea&gt;</code> ट्राई करें!",
        "timer_wait": "⏱️ <b>इतनी जल्दी नहीं!</b> वीडियो पूरा देखें — वॉच टाइमर में अभी <b>{rem}s</b> बाकी हैं।",
        "verifying": "🔍 AI लाइव टाइम, असलियत और डुप्लीकेट चेक कर रहा है...",
        "dup": "❌ <b>डुप्लीकेट स्क्रीनशॉट!</b> यह पहले जमा हो चुका है। नया फ्रेश स्क्रीनशॉट भेजें।",
        "fake_file": "🚫 <b>डाउनलोडेड/फ़ेक फ़ाइल पकड़ी गई!</b>\n• {note}\nसीधे फोन से नया स्क्रीनशॉट लेकर भेजें।",
    },
    "mr": {
        "welcome": (
            "✦ <b>AURA // INGTH AI मध्ये स्वागत आहे</b> ✦\n\n"
            "छोट्या क्रिएटर्सची AI ग्रोथ कम्युनिटी — <b>झिरो स्पॅम, खरी रीच</b>.\n"
            "• <code>/support</code> → 3 व्हिडिओ घ्या (20s टायमर सुरू)\n"
            "• फ्रेश फुल स्क्रीनशॉट पाठवा → AI व्हेरिफाय करून <b>+1 Credit</b> देईल\n"
            "• <b>3 Credits</b> = <code>/drop &lt;link&gt;</code>\n"
            "• भाषा बदलण्यासाठी: <code>/lang</code>\n\n"
            "👇 <b>तुमची भाषा किंवा Niche निवडा:</b>"
        ),
        "lang_saved": "✅ भाषा सेट झाली: <b>{lang}</b>\nआता तुमचा <b>Niche</b> निवडा:",
        "niche_saved": "✅ Niche सेट झाला: <b>{niche}</b>\n\nआता <code>/support</code> दाबा किंवा <code>/coach &lt;idea&gt;</code> वापरून पहा!",
        "timer_wait": "⏱️ <b>एवढी घाई नको!</b> व्हिडिओ पूर्ण पहा — वॉच टायमरमध्ये <b>{rem}s</b> बाकी आहेत.",
        "verifying": "🔍 AI लाईव्ह वेळ, खरेपणा आणि डुप्लिकेट तपासत आहे...",
        "dup": "❌ <b>डुप्लिकेट स्क्रीनशॉट!</b> हा आधीच वापरला आहे. नवीन फ्रेश स्क्रीनशॉट पाठवा.",
        "fake_file": "🚫 <b>डाउनलोड/बनावट फाईल आढळली!</b>\n• {note}\nथेट फोनवरून फ्रेश स्क्रीनशॉट पाठवा.",
    },
    "ta": {
        "welcome": (
            "✦ <b>AURA // INGTH AI-க்கு வரவேற்கிறோம்</b> ✦\n\n"
            "சிறு படைப்பாளர்களுக்கான AI வளர்ச்சி குழு — <b>ஸ்பேம் இல்லை, உண்மையான ரீச்</b>.\n"
            "• <code>/support</code> → 3 வீடியோக்கள் (20s டைமர்)\n"
            "• புதிய முழு ஸ்கிரீன்ஷாட் அனுப்பவும் → AI சரிபார்த்து <b>+1 Credit</b> தரும்\n"
            "• <b>3 Credits</b> = <code>/drop &lt;link&gt;</code>\n"
            "• மொழி மாற்ற: <code>/lang</code>\n\n"
            "👇 <b>உங்கள் மொழி அல்லது Niche தேர்ந்தெடுக்கவும்:</b>"
        ),
        "lang_saved": "✅ மொழி அமைக்கப்பட்டது: <b>{lang}</b>\nஇப்போது உங்கள் <b>Niche</b> தேர்ந்தெடுக்கவும்:",
        "niche_saved": "✅ Niche அமைக்கப்பட்டது: <b>{niche}</b>\n\n<code>/support</code> அல்லது <code>/coach &lt;idea&gt;</code> முயற்சிக்கவும்!",
        "timer_wait": "⏱️ <b>அவசரப்பட வேண்டாம்!</b> வீடியோவை முழுமையாகப் பார்க்கவும் — <b>{rem}s</b> மீதமுள்ளது.",
        "verifying": "🔍 AI நேரம், உண்மைத்தன்மை மற்றும் நகல் சரிபார்க்கிறது...",
        "dup": "❌ <b>நகல் ஸ்கிரீன்ஷாட்!</b> இது முன்பே அனுப்பப்பட்டது. புதிய ஸ்கிரீன்ஷாட் அனுப்பவும்.",
        "fake_file": "🚫 <b>பதிவிறக்கிய/போலி கோப்பு!</b>\n• {note}\nஉங்கள் போனிலிருந்து நேரடி ஸ்கிரீன்ஷாட் அனுப்பவும்.",
    },
    "ru": {
        "welcome": (
            "✦ <b>Добро пожаловать в AURA // INGTH AI</b> ✦\n\n"
            "AI-сообщество роста для небольших авторов — <b>Без спама, живые охваты</b>.\n"
            "• <code>/support</code> → Получи 3 видео (таймер 20 сек)\n"
            "• Отправь свежий полный скриншот → AI проверит и даст <b>+1 Credit</b>\n"
            "• <b>3 Credits</b> = <code>/drop &lt;ссылка&gt;</code>\n"
            "• Сменить язык: <code>/lang</code>\n\n"
            "👇 <b>Выбери язык или нишу:</b>"
        ),
        "lang_saved": "✅ Язык установлен: <b>{lang}</b>\nТеперь выбери свою <b>нишу</b>:",
        "niche_saved": "✅ Ниша выбрана: <b>{niche}</b>\n\nНажми <code>/support</code> или попробуй <code>/coach &lt;идея&gt;</code>!",
        "timer_wait": "⏱️ <b>Слишком быстро!</b> Досмотри видео — осталось <b>{rem}с</b> до конца таймера.",
        "verifying": "🔍 AI проверяет время, подлинность и дубликаты...",
        "dup": "❌ <b>Дубликат скриншота!</b> Он уже был отправлен. Отправь свежий скриншот.",
        "fake_file": "🚫 <b>Обнаружен скачанный/поддельный файл!</b>\n• {note}\nОтправь свежий скриншот напрямую с телефона.",
    },
    "te": {
        "welcome": (
            "✦ <b>AURA // INGTH AI కి స్వాగతం</b> ✦\n\n"
            "చిన్న క్రియేటర్ల కోసం AI గ్రోత్ కమ్యూనిటీ — <b>జీరో స్పామ్, రియల్ రీచ్</b>.\n"
            "• <code>/support</code> → 3 వీడియోలు పొందండి (20s టైమర్)\n"
            "• ఫ్రెష్ ఫుల్ స్క్రీన్‌షాట్ పంపండి → AI వెరిఫై చేసి <b>+1 Credit</b> ఇస్తుంది\n"
            "• <b>3 Credits</b> = <code>/drop &lt;link&gt;</code>\n"
            "• భాష మార్చడానికి: <code>/lang</code>\n\n"
            "👇 <b>మీ భాష లేదా Niche ఎంచుకోండి:</b>"
        ),
        "lang_saved": "✅ భాష సెట్ అయింది: <b>{lang}</b>\nఇప్పుడు మీ <b>Niche</b> ఎంచుకోండి:",
        "niche_saved": "✅ Niche సెట్ అయింది: <b>{niche}</b>\n\n<code>/support</code> లేదా <code>/coach &lt;idea&gt;</code> ప్రయత్నించండి!",
        "timer_wait": "⏱️ <b>ఇంత త్వరగా కాదు!</b> వీడియో పూర్తిగా చూడండి — <b>{rem}s</b> మిగిలి ఉంది.",
        "verifying": "🔍 AI లైవ్ సమయం, అసలైనది మరియు డూప్లికేట్ చెక్ చేస్తోంది...",
        "dup": "❌ <b>డూప్లికేట్ స్క్రీన్‌షాట్!</b> ఇది ముందే పంపబడింది. కొత్త స్క్రీన్‌షాట్ పంపండి.",
        "fake_file": "🚫 <b>డౌన్‌లోడ్ చేసిన/నకిలీ ఫైల్!</b>\n• {note}\nఫోన్ నుండి నేరుగా ఫ్రెష్ స్క్రీన్‌షాట్ పంపండి.",
    },
    "bn": {
        "welcome": (
            "✦ <b>AURA // INGTH AI-এ স্বাগতম</b> ✦\n\n"
            "ছোট ক্রিয়েটরদের AI গ্রোথ কমিউনিটি — <b>জিরো স্প্যাম, আসল রিচ</b>।\n"
            "• <code>/support</code> → ৩টি ভিডিও নিন (20s টাইমার)\n"
            "• ফ্রেশ ফুল স্ক্রিনশট পাঠান → AI ভেরিফাই করে <b>+1 Credit</b> দেবে\n"
            "• <b>3 Credits</b> = <code>/drop &lt;link&gt;</code>\n"
            "• ভাষা বদলাতে: <code>/lang</code>\n\n"
            "👇 <b>আপনার ভাষা বা Niche বেছে নিন:</b>"
        ),
        "lang_saved": "✅ ভাষা সেট হয়েছে: <b>{lang}</b>\nএখন আপনার <b>Niche</b> বেছে নিন:",
        "niche_saved": "✅ Niche সেট হয়েছে: <b>{niche}</b>\n\n<code>/support</code> বা <code>/coach &lt;idea&gt;</code> ব্যবহার করুন!",
        "timer_wait": "⏱️ <b>এত তাড়াতাড়ি নয়!</b> ভিডিও পুরো দেখুন — টাইমারে আরও <b>{rem}s</b> বাকি।",
        "verifying": "🔍 AI লাইভ সময়, আসল স্ক্রিনশট ও ডুপ্লিকেট চেক করছে...",
        "dup": "❌ <b>ডুপ্লিকেট স্ক্রিনশট!</b> এটি আগে জমা দেওয়া হয়েছে। নতুন স্ক্রিনশট পাঠান।",
        "fake_file": "🚫 <b>ডাউনলোড করা/ভুয়া ফাইল!</b>\n• {note}\nসরাসরি ফোন থেকে ফ্রেশ স্ক্রিনশট পাঠান।",
    },
}

VIDEO_URL_PATTERN = re.compile(
    r"(https?://(?:www\.|m\.)?(?:instagram\.com/(?:reel|p|tv)/[^\s]+|"
    r"(?:youtube\.com/(?:watch\?v=|shorts/)|youtu\.be/)[^\s]+))",
    re.IGNORECASE,
)

SUSPICIOUS_FILENAME_RE = re.compile(
    r"(whatsapp|download|fb_img|pinterest|canva|picsart|snapseed|photoshop|"
    r"edited|remini|telegram|received_|images\s*\(\d+\)|unnamed|fake|copy)",
    re.IGNORECASE,
)
GENUINE_SCREENSHOT_NAME_RE = re.compile(
    r"^(screenshot|screen_shot|scr_|img_\d{8}|photo_\d{4})",
    re.IGNORECASE,
)


def inspect_filename(filename: Optional[str]) -> Dict[str, Any]:
    if not filename:
        return {"blocked": False, "note": "Compressed photo (no filename metadata)."}
    if SUSPICIOUS_FILENAME_RE.search(filename):
        return {
            "blocked": True,
            "note": f"Suspicious downloaded/forwarded filename: '{filename}'",
        }
    if GENUINE_SCREENSHOT_NAME_RE.search(filename):
        return {
            "blocked": False,
            "note": f"Filename matches native screenshot pattern: '{filename}'",
        }
    return {
        "blocked": False,
        "note": f"Non-standard filename '{filename}' — inspect carefully for download/edit signs.",
    }


BATCH_SIZE = int(os.getenv("BATCH_SIZE", "10"))
FOUNDING_LIMIT = int(os.getenv("FOUNDING_LIMIT", "30"))
REFS_FOR_BONUS = 2
REF_BONUS_CREDITS = 3


def parse_meta(raw: Optional[str]) -> Dict[str, str]:
    meta: Dict[str, str] = {}
    for part in (raw or "").split("|"):
        if ":" in part:
            k, v = part.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta


def encode_meta(meta: Dict[str, str]) -> str:
    return "|".join(f"{k}:{v}" for k, v in meta.items() if v != "")


def extract_lang(user_row: Optional[Dict[str, Any]]) -> str:
    if not user_row:
        return "hinglish"
    code = parse_meta(user_row.get("social_handle")).get("lang", "hinglish")
    return code if code in LANGUAGES else "hinglish"


def extract_refs(user_row: Optional[Dict[str, Any]]) -> int:
    if not user_row:
        return 0
    try:
        return int(parse_meta(user_row.get("social_handle")).get("refs", "0"))
    except ValueError:
        return 0


def t(lang: str, key: str, **kwargs: Any) -> str:
    bundle = UI_TEXT.get(lang, UI_TEXT["hinglish"])
    return bundle.get(key, UI_TEXT["hinglish"][key]).format(**kwargs)


# ==============================================================================
# 5-KEY GEMINI POOL WITH AUTO-FAILOVER, COOLDOWN & HEALTH CHECKER
# ==============================================================================
@dataclass
class KeySlot:
    name: str
    key: str
    status: str = "READY"
    cooldown_until: float = 0.0
    ok_count: int = 0
    fail_count: int = 0
    last_latency_ms: int = 0
    last_model: str = ""
    last_error: str = ""

    @property
    def masked(self) -> str:
        return "***" if len(self.key) <= 10 else f"{self.key[:5]}…{self.key[-4:]}"

    def is_available(self) -> bool:
        return self.status != "INVALID" and time.time() >= self.cooldown_until


class GeminiKeyPool:
    def __init__(self) -> None:
        self.slots: List[KeySlot] = []
        self._rr_index = 0
        self._load_keys()

    def _load_keys(self) -> None:
        seen = set()
        for i in range(1, 6):
            val = os.getenv(f"GEMINI_API_KEY_{i}", "").strip()
            if val and val not in seen:
                self.slots.append(KeySlot(name=f"KEY_{i}", key=val))
                seen.add(val)
        extra_raw = os.getenv("GEMINI_API_KEYS", "")
        if os.getenv("GEMINI_API_KEY", "").strip():
            extra_raw = f"{os.getenv('GEMINI_API_KEY').strip()},{extra_raw}"
        for idx, raw in enumerate(extra_raw.split(","), start=1):
            val = raw.strip()
            if val and val not in seen:
                self.slots.append(KeySlot(name=f"KEY_EXTRA_{idx}", key=val))
                seen.add(val)
        logger.info("GeminiKeyPool loaded %d key(s) | Models: %s", len(self.slots), ", ".join(GEMINI_MODELS))

    def _ordered_slots(self) -> List[KeySlot]:
        if not self.slots:
            return []
        start = self._rr_index % len(self.slots)
        self._rr_index = (self._rr_index + 1) % len(self.slots)
        return self.slots[start:] + self.slots[:start]

    async def generate(self, payload: Dict[str, Any], timeout: int = 30) -> str:
        if not self.slots:
            raise RuntimeError("No GEMINI_API_KEY_1..5 configured.")
        last_err = "All Gemini keys failed or hit quota."
        async with httpx.AsyncClient(timeout=timeout) as client:
            for model in GEMINI_MODELS:
                for slot in self._ordered_slots():
                    if not slot.is_available():
                        continue
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={slot.key}"
                    t0 = time.perf_counter()
                    try:
                        r = await client.post(url, json=payload)
                        ms = int((time.perf_counter() - t0) * 1000)
                        if r.status_code == 200:
                            text = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                            slot.status = "OK"
                            slot.cooldown_until = 0.0
                            slot.ok_count += 1
                            slot.last_latency_ms = ms
                            slot.last_model = model
                            slot.last_error = ""
                            return text
                        if r.status_code == 429:
                            slot.status = "COOLDOWN"
                            slot.cooldown_until = time.time() + 65
                            slot.fail_count += 1
                            slot.last_error = f"429 Quota ({model})"
                            last_err = slot.last_error
                            continue
                        if r.status_code in (401, 403):
                            slot.status = "INVALID"
                            slot.fail_count += 1
                            slot.last_error = f"{r.status_code} Invalid Key"
                            last_err = slot.last_error
                            continue
                        if r.status_code == 404:
                            last_err = f"404 {model}"
                            break
                        slot.status = "ERROR"
                        slot.cooldown_until = time.time() + 20
                        slot.fail_count += 1
                        slot.last_error = f"HTTP {r.status_code}"
                        last_err = slot.last_error
                    except Exception as exc:
                        slot.status = "ERROR"
                        slot.cooldown_until = time.time() + 15
                        slot.fail_count += 1
                        slot.last_error = str(exc)[:60]
                        last_err = slot.last_error
        raise RuntimeError(last_err)

    async def probe_all_keys(self) -> List[str]:
        if not self.slots:
            return ["❌ No Gemini API keys configured."]
        model = GEMINI_MODELS[0]
        test_payload = {
            "contents": [{"parts": [{"text": "Reply OK"}]}],
            "generationConfig": {"maxOutputTokens": 4, "temperature": 0},
        }
        lines = [f"⚡ <b>Live Key Probe</b> (Model: <code>{model}</code>)\n"]
        async with httpx.AsyncClient(timeout=15) as client:
            for slot in self.slots:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={slot.key}"
                t0 = time.perf_counter()
                try:
                    r = await client.post(url, json=test_payload)
                    ms = int((time.perf_counter() - t0) * 1000)
                    if r.status_code == 200:
                        slot.status, slot.cooldown_until, slot.last_latency_ms, slot.last_error = "OK", 0.0, ms, ""
                        lines.append(f"✅ <b>{slot.name}</b> (<code>{slot.masked}</code>) — Working ({ms}ms)")
                    elif r.status_code == 429:
                        slot.status, slot.cooldown_until, slot.last_error = "COOLDOWN", time.time() + 65, "429 Quota"
                        lines.append(f"⏳ <b>{slot.name}</b> (<code>{slot.masked}</code>) — Quota Full (429)")
                    elif r.status_code in (401, 403):
                        slot.status, slot.last_error = "INVALID", f"HTTP {r.status_code}"
                        lines.append(f"❌ <b>{slot.name}</b> (<code>{slot.masked}</code>) — Invalid ({r.status_code})")
                    else:
                        lines.append(f"⚠️ <b>{slot.name}</b> (<code>{slot.masked}</code>) — HTTP {r.status_code}")
                except Exception:
                    lines.append(f"⚠️ <b>{slot.name}</b> (<code>{slot.masked}</code>) — Timeout/Err")
        return lines

    def format_status(self) -> str:
        if not self.slots:
            return "❌ No <code>GEMINI_API_KEY_1..5</code> configured."
        now = time.time()
        lines = [
            "◈ <b>AURA // INGTH — Gemini Key Pool</b>",
            f"• <b>Models:</b> <code>{' → '.join(GEMINI_MODELS)}</code>\n",
        ]
        for slot in self.slots:
            if slot.status == "INVALID":
                badge = "❌ INVALID"
            elif slot.cooldown_until > now:
                badge = f"⏳ COOLDOWN ({int(slot.cooldown_until - now)}s)"
            elif slot.status == "OK":
                badge = f"✅ ACTIVE ({slot.last_latency_ms}ms)"
            else:
                badge = f"🟢 {slot.status}"
            err = f" | {slot.last_error}" if slot.last_error else ""
            lines.append(f"• <b>{slot.name}</b> (<code>{slot.masked}</code>): {badge} [OK:{slot.ok_count}/Fail:{slot.fail_count}]{err}")
        lines.append("\nLive probe: <code>/aistatus check</code>")
        return "\n".join(lines)


gemini_pool = GeminiKeyPool()


# ==============================================================================
# DATABASE LAYER (Supabase REST + SQLite Fallback)
# ==============================================================================
class Database:
    def __init__(self) -> None:
        self.use_supabase = bool(SUPABASE_URL and SUPABASE_KEY)
        self.sqlite_path = os.getenv("SQLITE_PATH", "aura_ingth.db")
        if not self.use_supabase:
            self._init_sqlite()

    def _sb_headers(self) -> Dict[str, str]:
        return {
            "apikey": SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }

    def _init_sqlite(self) -> None:
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY, username TEXT, full_name TEXT,
                    niche TEXT, social_handle TEXT, credits INTEGER DEFAULT 0,
                    total_supports INTEGER DEFAULT 0, total_drops INTEGER DEFAULT 0, created_at TEXT
                );
                CREATE TABLE IF NOT EXISTS videos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
                    username TEXT, niche TEXT NOT NULL, url TEXT NOT NULL, created_at TEXT
                );
                CREATE TABLE IF NOT EXISTS proofs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
                    image_hash TEXT UNIQUE NOT NULL, verdict TEXT, created_at TEXT
                );
                """
            )

    async def get_user(self, user_id: int) -> Optional[Dict[str, Any]]:
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.get(
                    f"{SUPABASE_URL}/rest/v1/users",
                    headers=self._sb_headers(),
                    params={"user_id": f"eq.{user_id}", "limit": 1},
                )
                r.raise_for_status()
                rows = r.json()
                return rows[0] if rows else None
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
            return dict(row) if row else None

    async def upsert_user(
        self,
        user_id: int,
        username: str,
        full_name: str,
        niche: Optional[str] = None,
        social_handle: Optional[str] = None,
    ) -> Dict[str, Any]:
        existing = await self.get_user(user_id)
        now = datetime.now(timezone.utc).isoformat()
        data = {
            "user_id": user_id,
            "username": username or "",
            "full_name": full_name or "Creator",
            "niche": niche if niche is not None else (existing["niche"] if existing else None),
            "social_handle": social_handle if social_handle is not None else (existing["social_handle"] if existing else "lang:hinglish"),
            "credits": existing["credits"] if existing else 0,
            "total_supports": existing["total_supports"] if existing else 0,
            "total_drops": existing["total_drops"] if existing else 0,
            "created_at": existing["created_at"] if existing else now,
        }
        if self.use_supabase:
            headers = self._sb_headers()
            headers["Prefer"] = "resolution=merge-duplicates,return=representation"
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.post(f"{SUPABASE_URL}/rest/v1/users", headers=headers, json=data)
                r.raise_for_status()
                return r.json()[0]
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute(
                """
                INSERT INTO users (user_id, username, full_name, niche, social_handle, credits, total_supports, total_drops, created_at)
                VALUES (:user_id, :username, :full_name, :niche, :social_handle, :credits, :total_supports, :total_drops, :created_at)
                ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, full_name=excluded.full_name,
                niche=excluded.niche, social_handle=excluded.social_handle
                """,
                data,
            )
        return data

    async def update_credits(self, user_id: int, delta_credits: int = 0, delta_supports: int = 0, delta_drops: int = 0) -> int:
        user = await self.get_user(user_id)
        if not user:
            return 0
        nc = max(0, int(user["credits"]) + delta_credits)
        ns = int(user["total_supports"]) + delta_supports
        nd = int(user["total_drops"]) + delta_drops
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.patch(
                    f"{SUPABASE_URL}/rest/v1/users",
                    headers=self._sb_headers(),
                    params={"user_id": f"eq.{user_id}"},
                    json={"credits": nc, "total_supports": ns, "total_drops": nd},
                )
                r.raise_for_status()
            return nc
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute("UPDATE users SET credits=?, total_supports=?, total_drops=? WHERE user_id=?", (nc, ns, nd, user_id))
        return nc

    async def add_video(self, user_id: int, username: str, niche: str, url: str) -> None:
        payload = {"user_id": user_id, "username": username or "creator", "niche": niche, "url": url, "created_at": datetime.now(timezone.utc).isoformat()}
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.post(f"{SUPABASE_URL}/rest/v1/videos", headers=self._sb_headers(), json=payload)
                r.raise_for_status()
            return
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute("INSERT INTO videos (user_id, username, niche, url, created_at) VALUES (:user_id, :username, :niche, :url, :created_at)", payload)

    async def get_videos_to_support(self, user_id: int, niche: Optional[str], limit: int = 3) -> List[Dict[str, Any]]:
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                params = {"user_id": f"neq.{user_id}", "order": "id.desc", "limit": limit}
                if niche:
                    params["niche"] = f"eq.{niche}"
                r = await client.get(f"{SUPABASE_URL}/rest/v1/videos", headers=self._sb_headers(), params=params)
                r.raise_for_status()
                rows = r.json()
                if len(rows) < limit and niche:
                    r2 = await client.get(f"{SUPABASE_URL}/rest/v1/videos", headers=self._sb_headers(), params={"user_id": f"neq.{user_id}", "order": "id.desc", "limit": limit})
                    r2.raise_for_status()
                    seen = {v["id"] for v in rows}
                    for v in r2.json():
                        if v["id"] not in seen and len(rows) < limit:
                            rows.append(v)
                return rows
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = [dict(r) for r in conn.execute("SELECT * FROM videos WHERE user_id != ? AND niche = ? ORDER BY id DESC LIMIT ?", (user_id, niche, limit)).fetchall()] if niche else []
            if len(rows) < limit:
                seen = {v["id"] for v in rows}
                for r in conn.execute("SELECT * FROM videos WHERE user_id != ? ORDER BY id DESC LIMIT ?", (user_id, limit)).fetchall():
                    d = dict(r)
                    if d["id"] not in seen and len(rows) < limit:
                        rows.append(d)
            return rows

    async def proof_hash_exists(self, image_hash: str) -> bool:
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.get(f"{SUPABASE_URL}/rest/v1/proofs", headers=self._sb_headers(), params={"image_hash": f"eq.{image_hash}", "limit": 1})
                r.raise_for_status()
                return len(r.json()) > 0
        with sqlite3.connect(self.sqlite_path) as conn:
            return conn.execute("SELECT 1 FROM proofs WHERE image_hash = ?", (image_hash,)).fetchone() is not None

    async def save_proof(self, user_id: int, image_hash: str, verdict: str) -> None:
        payload = {"user_id": user_id, "image_hash": image_hash, "verdict": verdict[:200], "created_at": datetime.now(timezone.utc).isoformat()}
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.post(f"{SUPABASE_URL}/rest/v1/proofs", headers=self._sb_headers(), json=payload)
                r.raise_for_status()
            return
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute("INSERT INTO proofs (user_id, image_hash, verdict, created_at) VALUES (:user_id, :image_hash, :verdict, :created_at)", payload)

    async def get_leaderboard(self, limit: int = 10) -> List[Dict[str, Any]]:
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.get(f"{SUPABASE_URL}/rest/v1/users", headers=self._sb_headers(), params={"order": "total_supports.desc", "limit": limit})
                r.raise_for_status()
                return r.json()
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(r) for r in conn.execute("SELECT * FROM users ORDER BY total_supports DESC LIMIT ?", (limit,)).fetchall()]

    async def find_collab_partner(self, user_id: int, niche: str) -> Optional[Dict[str, Any]]:
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.get(f"{SUPABASE_URL}/rest/v1/users", headers=self._sb_headers(), params={"user_id": f"neq.{user_id}", "niche": f"eq.{niche}", "order": "total_supports.desc", "limit": 10})
                r.raise_for_status()
                rows = r.json()
                return rows[0] if rows else None
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM users WHERE user_id != ? AND niche = ? ORDER BY RANDOM() LIMIT 1", (user_id, niche)).fetchone()
            return dict(row) if row else None


    async def count_users(self) -> int:
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.get(
                    f"{SUPABASE_URL}/rest/v1/users",
                    headers=self._sb_headers(),
                    params={"select": "user_id", "limit": 1000},
                )
                r.raise_for_status()
                return len(r.json())
        with sqlite3.connect(self.sqlite_path) as conn:
            return int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])

    async def count_videos(self) -> int:
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.get(
                    f"{SUPABASE_URL}/rest/v1/videos",
                    headers=self._sb_headers(),
                    params={"select": "id", "limit": 5000},
                )
                r.raise_for_status()
                return len(r.json())
        with sqlite3.connect(self.sqlite_path) as conn:
            return int(conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0])

    async def get_recent_videos(self, limit: int = 10) -> List[Dict[str, Any]]:
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.get(
                    f"{SUPABASE_URL}/rest/v1/videos",
                    headers=self._sb_headers(),
                    params={"order": "id.desc", "limit": limit},
                )
                r.raise_for_status()
                return r.json()
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]

    async def set_social_handle(self, user_id: int, social_handle: str) -> None:
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.patch(
                    f"{SUPABASE_URL}/rest/v1/users",
                    headers=self._sb_headers(),
                    params={"user_id": f"eq.{user_id}"},
                    json={"social_handle": social_handle},
                )
                r.raise_for_status()
            return
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute("UPDATE users SET social_handle=? WHERE user_id=?", (social_handle, user_id))


db = Database()


# ==============================================================================
# AI HELPERS (Multi-Language + Anti-Cheat Vision)
# ==============================================================================
async def gemini_text(prompt: str) -> str:
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.7, "maxOutputTokens": 600},
    }
    return await gemini_pool.generate(payload, timeout=25)


async def gemini_verify_screenshot(
    image_bytes: bytes, mime_type: str, filename_note: str, lang: str
) -> Dict[str, Any]:
    now_ist = datetime.now(IST)
    now_utc = datetime.now(timezone.utc)
    lang_name = LANGUAGES.get(lang, LANGUAGES["hinglish"])[1]

    b64_img = base64.b64encode(image_bytes).decode("utf-8")
    system_prompt = (
        "You are the strict anti-cheat AI verifier for the AURA // INGTH creator community.\n"
        f"CURRENT TIME: {now_ist.strftime('%H:%M')} IST ({now_ist.strftime('%I:%M %p').lstrip('0')} IST) | "
        f"{now_utc.strftime('%H:%M')} UTC | Date: {now_ist.strftime('%d %b %Y')}.\n"
        f"FILE METADATA CHECK: {filename_note}\n"
        f"USER PREFERRED LANGUAGE: {lang_name}\n\n"
        "Perform ALL 4 checks strictly:\n"
        "1. LIVE TIME CHECK: Inspect the phone top status-bar clock. It must be visible (not cropped out). "
        "For Indian users check ±15 min of IST; for international/Russian users check that the minutes match "
        "within ±15 min of current UTC/local clock (reject clearly old/cropped screenshots).\n"
        "2. AUTHENTIC SCREENSHOT CHECK: Must be a genuine full-screen phone screenshot of Instagram Reels/Post "
        "or YouTube Shorts/Video. REJECT downloaded images, WhatsApp/Telegram forwards, gallery viewer borders, "
        "edited/photoshopped images, or cropped screenshots hiding the status bar.\n"
        "3. MULTILINGUAL ENGAGEMENT CHECK: Must show a Like (red heart/thumbs up) AND/OR a genuine comment "
        "(at least 4-5 meaningful words in ANY language: English, Hindi, Hinglish, Marathi, Tamil, Russian, Telugu, Bengali, etc.). "
        "REJECT spam like 'Nice', 'OP', 'Sub4Sub', or emoji-only comments.\n"
        "4. Write the 'reason' strictly in the user's preferred language ({lang_name}).\n\n"
        'Respond strictly in JSON: {"approved": true/false, "detected_time": "HH:MM or none", "reason": "short 1-line reason"}'
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": system_prompt},
                    {"inline_data": {"mime_type": mime_type, "data": b64_img}},
                ]
            }
        ],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
    }
    raw_text = await gemini_pool.generate(payload, timeout=30)
    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        return {"approved": False, "detected_time": "none", "reason": "Unclear screenshot. Send a fresh uncropped screenshot."}


# ==============================================================================
# KEYBOARDS & COMMAND HANDLERS
# ==============================================================================
def lang_keyboard() -> InlineKeyboardMarkup:
    items = list(LANGUAGES.items())
    rows = []
    for i in range(0, len(items), 2):
        rows.append([
            InlineKeyboardButton(text=label, callback_data=f"lang:{code}")
            for code, (label, _) in items[i : i + 2]
        ])
    return InlineKeyboardMarkup(rows)


def niche_keyboard() -> InlineKeyboardMarkup:
    rows = []
    for i in range(0, len(NICHES), 2):
        rows.append([InlineKeyboardButton(text=n, callback_data=f"niche:{n}") for n in NICHES[i : i + 2]])
    rows.append([InlineKeyboardButton(text="🌐 Change Language", callback_data="open_lang")])
    return InlineKeyboardMarkup(rows)


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user or not update.message:
        return
    existing = await db.get_user(user.id)
    is_new = existing is None
    meta = parse_meta(existing.get("social_handle") if existing else None)
    if "lang" not in meta:
        meta["lang"] = "hinglish"

    ref_notice = ""
    if is_new and context.args and context.args[0].startswith("ref_"):
        raw_ref = context.args[0].split("ref_", 1)[1].strip()
        if raw_ref.isdigit() and int(raw_ref) != user.id:
            ref_id = int(raw_ref)
            referrer = await db.get_user(ref_id)
            if referrer:
                meta["refby"] = str(ref_id)
                rmeta = parse_meta(referrer.get("social_handle"))
                if "lang" not in rmeta:
                    rmeta["lang"] = extract_lang(referrer)
                new_refs = extract_refs(referrer) + 1
                rmeta["refs"] = str(new_refs)
                await db.set_social_handle(ref_id, encode_meta(rmeta))
                if new_refs % REFS_FOR_BONUS == 0:
                    bal = await db.update_credits(ref_id, delta_credits=REF_BONUS_CREDITS)
                    try:
                        await context.bot.send_message(
                            chat_id=ref_id,
                            text=(
                                f"🎉 <b>Referral Milestone Unlocked!</b>\n"
                                f"<b>{new_refs}</b> creators joined via your link — "
                                f"<b>+{REF_BONUS_CREDITS} Priority Credits</b> added! (Total: <b>{bal}</b>)\n"
                                "Use <code>/drop &lt;link&gt;</code> now! 🚀"
                            ),
                            parse_mode=ParseMode.HTML,
                        )
                    except Exception:
                        pass
                else:
                    rem = REFS_FOR_BONUS - (new_refs % REFS_FOR_BONUS)
                    try:
                        await context.bot.send_message(
                            chat_id=ref_id,
                            text=(
                                f"👋 <b>1 New Creator Joined via Your Link!</b> (Total: <b>{new_refs}</b>)\n"
                                f"Invite <b>{rem}</b> more creator to unlock <b>+{REF_BONUS_CREDITS} Priority Credits</b>! (<code>/invite</code>)"
                            ),
                            parse_mode=ParseMode.HTML,
                        )
                    except Exception:
                        pass

    await db.upsert_user(user.id, user.username or "", user.full_name, social_handle=encode_meta(meta))

    if is_new:
        total_u = await db.count_users()
        if total_u <= FOUNDING_LIMIT:
            await db.update_credits(user.id, delta_credits=CREDITS_PER_DROP)
            ref_notice = (
                f"\n🎁 <b>Founding Member #{total_u}/{FOUNDING_LIMIT} Bonus:</b> "
                f"<b>+{CREDITS_PER_DROP} Free Credits</b> unlocked so you can <code>/drop</code> right away!"
            )

    first_name = html.escape(user.first_name or "Creator")
    intro = (
        f"✦ <b>𝗔𝗨𝗥𝗔 // 𝗜𝗡𝗚𝗧𝗛 ᴀɪ</b> ✦\n\n"
        f"Hey <b>{first_name}</b>! 👋\n"
        "<i>Zero Spam • AI-Powered Creator Growth Engine</i>"
        f"{ref_notice}\n\n"
        "🌐 <b>Choose your Language / अपनी भाषा चुनें / Выберите язык:</b>"
    )
    await update.message.reply_text(
        intro, parse_mode=ParseMode.HTML, reply_markup=lang_keyboard()
    )


async def cmd_lang(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    await update.message.reply_text(
        "🌐 <b>Choose your Language / अपनी भाषा चुनें / Выберите язык:</b>",
        parse_mode=ParseMode.HTML,
        reply_markup=lang_keyboard(),
    )


async def cb_open_lang(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q:
        return
    await q.answer()
    await q.edit_message_text(
        "🌐 <b>Choose your Language / अपनी भाषा चुनें / Выберите язык:</b>",
        parse_mode=ParseMode.HTML,
        reply_markup=lang_keyboard(),
    )


async def cb_lang_select(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q or not q.from_user:
        return
    await q.answer()
    code = q.data.split("lang:", 1)[1]
    if code not in LANGUAGES:
        code = "hinglish"
    u = q.from_user
    existing_u = await db.get_user(u.id)
    umeta = parse_meta(existing_u.get("social_handle") if existing_u else None)
    umeta["lang"] = code
    await db.upsert_user(u.id, u.username or "", u.full_name, social_handle=encode_meta(umeta))
    label = LANGUAGES[code][0]
    welcome_card = f"✅ <b>{label}</b>\n\n{t(code, 'welcome')}"
    await q.edit_message_text(
        welcome_card,
        parse_mode=ParseMode.HTML,
        reply_markup=niche_keyboard(),
    )


async def cb_niche_select(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q or not q.from_user:
        return
    await q.answer()
    niche = q.data.split("niche:", 1)[1]
    u = q.from_user
    row = await db.upsert_user(u.id, u.username or "", u.full_name, niche=niche)
    lang = extract_lang(row)
    ex = NICHE_EXAMPLES.get(niche, NICHE_EXAMPLES["Tech & AI"])
    await q.edit_message_text(
        f"{t(lang, 'niche_saved', niche=niche)}\n\n💡 <b>Example ({niche}):</b>\n<code>/coach {ex}</code>",
        parse_mode=ParseMode.HTML,
    )


async def cmd_credits(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return
    u = await db.get_user(update.effective_user.id)
    if not u:
        await update.message.reply_text("Run /start first.")
        return
    lang_label = LANGUAGES[extract_lang(u)][0]
    needed = max(0, CREDITS_PER_DROP - int(u["credits"]))
    status = "🔥 Ready to <code>/drop</code>!" if needed == 0 else f"⚡ Need <b>{needed}</b> more credit(s) to drop."
    await update.message.reply_text(
        f"◈ <b>AURA // INGTH — Creator Card</b>\n\n"
        f"• <b>Creator:</b> {html.escape(str(u['full_name']))}\n"
        f"• <b>Language:</b> {lang_label} (<code>/lang</code>)\n"
        f"• <b>Niche:</b> {u['niche'] or 'Not set (/start)'}\n"
        f"• <b>Credits:</b> <code>{u['credits']}</code>\n"
        f"• <b>Supports:</b> <code>{u['total_supports']}</code> | <b>Drops:</b> <code>{u['total_drops']}</code> | <b>Invites:</b> <code>{extract_refs(u)}</code>\n\n"
        f"{status}",
        parse_mode=ParseMode.HTML,
    )


async def cmd_support(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return
    u = await db.get_user(update.effective_user.id)
    if not u or not u.get("niche"):
        await update.message.reply_text("Run /start to choose your Language & Niche first.")
        return
    videos = await db.get_videos_to_support(update.effective_user.id, u["niche"], limit=3)
    if not videos:
        total_v = await db.count_videos()
        pos = total_v % BATCH_SIZE
        await update.message.reply_text(
            f"⏳ <b>Founding Batch filling up ({pos}/{BATCH_SIZE})!</b>\n\n"
            "• Have credits? Use <code>/drop &lt;link&gt;</code> to lock your slot!\n"
            "• Share your <code>/invite</code> link (2 invites = <b>+3 Priority Credits</b>).\n"
            f"⚡ Once <b>{BATCH_SIZE} creators</b> join, Power Hour auto-starts &amp; notifies everyone!",
            parse_mode=ParseMode.HTML,
        )
        return
    USER_WATCH_TIMERS[update.effective_user.id] = time.time()
    lines = [f"⚡ <b>Support Queue ({u['niche']})</b>\n"]
    for idx, v in enumerate(videos, 1):
        handle = f"@{v['username']}" if v.get("username") else "Creator"
        lines.append(f"{idx}. {handle} ({v['niche']})\n{v['url']}\n")
    lines.append(
        f"⏱️ <b>Watch Timer Started ({MIN_WATCH_SECONDS}s min):</b>\n"
        "Watch fully + post a 5+ word comment (in any language), then send an <b>uncropped fresh screenshot</b> "
        "(top phone clock visible) right here for <b>+1 Credit</b>!"
    )
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML, disable_web_page_preview=True)


async def cmd_proof(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    await update.message.reply_text(
        f"✧ Send your <b>Fresh Full Screenshot</b> (top phone clock visible) here after watching for at least <b>{MIN_WATCH_SECONDS}s</b>."
    )


async def handle_proof_submission(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    user = update.effective_user
    if not msg or not user:
        return
    if update.effective_chat and update.effective_chat.type != ChatType.PRIVATE:
        return

    u = await db.get_user(user.id) or await db.upsert_user(user.id, user.username or "", user.full_name)
    lang = extract_lang(u)

    last_ts = USER_WATCH_TIMERS.get(user.id)
    if last_ts is not None:
        elapsed = int(time.time() - last_ts)
        if elapsed < MIN_WATCH_SECONDS:
            await msg.reply_text(t(lang, "timer_wait", rem=MIN_WATCH_SECONDS - elapsed), parse_mode=ParseMode.HTML)
            return

    filename: Optional[str] = None
    mime_type = "image/jpeg"
    if msg.document:
        filename = msg.document.file_name
        mime_type = msg.document.mime_type or "image/png"
        file_id = msg.document.file_id
    elif msg.photo:
        file_id = msg.photo[-1].file_id
    else:
        return

    fname_check = inspect_filename(filename)
    if fname_check["blocked"]:
        await msg.reply_text(t(lang, "fake_file", note=fname_check["note"]), parse_mode=ParseMode.HTML)
        return

    wait_msg = await msg.reply_text(t(lang, "verifying"))
    try:
        tg_file = await context.bot.get_file(file_id)
        image_bytes = bytes(await tg_file.download_as_bytearray())
        img_hash = hashlib.sha256(image_bytes).hexdigest()

        if await db.proof_hash_exists(img_hash):
            await wait_msg.edit_text(t(lang, "dup"), parse_mode=ParseMode.HTML)
            return

        result = await gemini_verify_screenshot(image_bytes, mime_type, fname_check["note"], lang)
        if result.get("approved"):
            await db.save_proof(user.id, img_hash, result.get("reason", "Approved"))
            new_balance = await db.update_credits(user.id, delta_credits=1, delta_supports=1)
            USER_WATCH_TIMERS[user.id] = time.time()
            detected_t = result.get("detected_time", "Verified")
            extra = "\n\n🔥 <b>3 Credits reached!</b> Use <code>/drop &lt;link&gt;</code> now." if new_balance >= CREDITS_PER_DROP else ""
            await wait_msg.edit_text(
                f"✅ <b>Proof Verified! +1 Credit</b>\n"
                f"• <b>Clock:</b> <code>{detected_t}</code>\n"
                f"• <b>AI Note:</b> {result.get('reason', 'OK')}\n"
                f"• <b>Total Credits:</b> <b>{new_balance}</b>{extra}",
                parse_mode=ParseMode.HTML,
            )
        else:
            await wait_msg.edit_text(
                f"❌ <b>Proof Rejected</b>\n"
                f"• <b>Detected Clock:</b> <code>{result.get('detected_time', 'none')}</code>\n"
                f"• <b>Reason:</b> {result.get('reason', 'Invalid proof')}",
                parse_mode=ParseMode.HTML,
            )
    except Exception as exc:
        logger.exception("Proof error: %s", exc)
        await wait_msg.edit_text("⚠️ Temporary AI verification error. Please try again.")


async def cmd_drop(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return
    user = update.effective_user
    u = await db.get_user(user.id)
    if not u or not u.get("niche"):
        await update.message.reply_text("Run /start first.")
        return
    if not context.args:
        await update.message.reply_text("▲ Usage: <code>/drop https://www.instagram.com/reel/...</code>", parse_mode=ParseMode.HTML)
        return
    match = VIDEO_URL_PATTERN.search(" ".join(context.args))
    if not match:
        await update.message.reply_text("❌ Send a valid Instagram Reel/Post or YouTube Short/Video URL.")
        return
    if int(u["credits"]) < CREDITS_PER_DROP:
        await update.message.reply_text(
            f"🔒 Need <b>{CREDITS_PER_DROP} Credits</b> (you have <b>{u['credits']}</b>). Run <code>/support</code> first!",
            parse_mode=ParseMode.HTML,
        )
        return

    video_url = match.group(1)
    new_credits = await db.update_credits(user.id, delta_credits=-CREDITS_PER_DROP, delta_drops=1)
    await db.add_video(user.id, user.username or user.full_name, u["niche"], video_url)
    boost_card = (
        f"▲ <b>NEW BOOST DROP — {u['niche']}</b>\n\n"
        f"• <b>Creator:</b> @{user.username if user.username else user.full_name}\n"
        f"• <b>Video:</b> {video_url}\n\n"
        "⚡ <i>Full watch + 5-word genuine comment → send fresh screenshot to @AuraIngthBot for +1 Credit!</i>"
    )
    total_v = await db.count_videos()
    batch_num = ((total_v - 1) // BATCH_SIZE) + 1
    pos_in_batch = ((total_v - 1) % BATCH_SIZE) + 1
    me = await context.bot.get_me()
    bot_uname = me.username or "AuraIngthBot"
    ref_link = f"https://t.me/{bot_uname}?start=ref_{user.id}"

    if pos_in_batch < BATCH_SIZE:
        batch_msg = (
            f"🚀 <b>Video Locked in Batch #{batch_num} ({pos_in_batch}/{BATCH_SIZE})!</b>\n"
            f"• <b>Remaining Credits:</b> <b>{new_credits}</b>\n"
            f"• <b>Auto-Boost Trigger:</b> Jaise hi <b>{BATCH_SIZE} creators</b> poore honge, "
            "bot sabko automatically Power Hour alert bhej dega!\n\n"
            f"⚡ <b>Fill Batch Faster (+3 Priority Credits per 2 invites):</b>\n<code>{ref_link}</code>"
        )
    else:
        batch_msg = (
            f"🔥 <b>BATCH #{batch_num} FULL ({BATCH_SIZE}/{BATCH_SIZE}) — POWER HOUR AUTO-STARTED!</b>\n"
            f"• <b>Remaining Credits:</b> <b>{new_credits}</b>\n"
            "Sab creators ko notification bhej di gayi hai! Run <code>/support</code> now! 🚀"
        )

    await update.message.reply_text(batch_msg, parse_mode=ParseMode.HTML, disable_web_page_preview=True)

    if pos_in_batch == BATCH_SIZE:
        batch_videos = await db.get_recent_videos(BATCH_SIZE)
        notified: set = set()
        for bv in batch_videos:
            b_uid = int(bv["user_id"])
            if b_uid in notified or b_uid == user.id:
                continue
            notified.add(b_uid)
            try:
                await context.bot.send_message(
                    chat_id=b_uid,
                    text=(
                        f"🔥 <b>BATCH #{batch_num} IS FULL ({BATCH_SIZE}/{BATCH_SIZE})!</b>\n\n"
                        "⚡ <b>Power Hour AUTO-STARTED!</b>\n"
                        "Run <code>/support</code> right now to support your batch creators &amp; earn credits for your next drop!"
                    ),
                    parse_mode=ParseMode.HTML,
                )
            except Exception:
                pass

    if GROUP_CHAT_ID:
        try:
            await context.bot.send_message(chat_id=int(GROUP_CHAT_ID), text=boost_card, parse_mode=ParseMode.HTML)
        except Exception as exc:
            logger.warning("Group post failed: %s", exc)

    lang = extract_lang(u)
    lang_name = LANGUAGES[lang][1]
    try:
        tip = await gemini_text(
            f"You are an Instagram Reels & YouTube Shorts growth coach. Reply strictly in {lang_name} "
            f"(under 120 words, plain clean text) for a small creator in the '{u['niche']}' niche who just dropped a new video ({video_url}). "
            "Give:\n1. 1 Scroll-Stopping Hook tip for their pinned comment\n2. 1 High-CTA Caption\n3. 5 Targeted Niche Hashtags"
        )
        await update.message.reply_text(
            f"❖ <b>Instant AI Boost Tip ({u['niche']})</b>\n\n{html.escape(tip)}",
            parse_mode=ParseMode.HTML,
        )
    except Exception as exc:
        logger.warning("Auto AI tip skipped: %s", exc)


async def cmd_coach(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return
    topic = " ".join(context.args).strip()
    u = await db.get_user(update.effective_user.id)
    if not topic:
        niche = (u.get("niche") if u else None) or "Tech & AI"
        ex = NICHE_EXAMPLES.get(niche, NICHE_EXAMPLES["Tech & AI"])
        await update.message.reply_text(
            f"❖ <b>AI Hook & Retention Coach ({niche})</b>\n\n"
            f"Try sending:\n<code>/coach {ex}</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    lang = extract_lang(u)
    lang_name = LANGUAGES[lang][1]
    wait_msg = await update.message.reply_text("❖ AI Coach analyzing...")
    prompt = (
        f"You are an expert short-form video growth coach for Instagram Reels & YouTube Shorts. "
        f"Reply strictly in {lang_name} (under 180 words) for this creator's idea/hook:\n'{topic}'\n\n"
        "Give:\n1. Retention Verdict (1 line)\n2. 3 Scroll-Stopping First-3-Second Hooks\n"
        "3. 1 High-Engagement Caption with CTA\n4. 5 Targeted Niche Hashtags"
    )
    try:
        reply = await gemini_text(prompt)
        await wait_msg.edit_text(f"❖ <b>AURA // INGTH AI Coach</b>\n\n{reply}", parse_mode=ParseMode.HTML)
    except Exception as exc:
        logger.exception("Coach error: %s", exc)
        await wait_msg.edit_text("⚠️ AI Coach busy, try again in 10s.")


async def cmd_collab(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return
    u = await db.get_user(update.effective_user.id)
    if not u or not u.get("niche"):
        await update.message.reply_text("Run /start first.")
        return
    partner = await db.find_collab_partner(update.effective_user.id, u["niche"])
    if not partner:
        await update.message.reply_text(f"⟡ More creators are joining <b>{u['niche']}</b> soon — check back for instant matches!", parse_mode=ParseMode.HTML)
        return
    lang_name = LANGUAGES[extract_lang(u)][1]
    partner_tag = f"@{partner['username']}" if partner.get("username") else partner["full_name"]
    try:
        idea = await gemini_text(
            f"Give 1 viral 30-second Instagram Collab Reel idea strictly in {lang_name} "
            f"for two small creators in '{u['niche']}' (under 80 words)."
        )
    except Exception:
        idea = "Create a split-screen 'Myth vs Reality' Collab Reel together!"
    await update.message.reply_text(
        f"⟡ <b>AI Collab Match Found!</b>\n• <b>Partner:</b> {partner_tag}\n• <b>Niche:</b> {u['niche']}\n\n<b>Idea:</b>\n{idea}",
        parse_mode=ParseMode.HTML,
    )


async def cmd_top(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    leaders = await db.get_leaderboard(limit=10)
    if not leaders:
        await update.message.reply_text("Leaderboard is empty yet — be the #1 supporter!")
        return
    medals = ["🥇", "🥈", "🥉"]
    lines = ["★ <b>AURA // INGTH — Top Supporters</b>\n"]
    for idx, row in enumerate(leaders):
        icon = medals[idx] if idx < 3 else f"{idx + 1}."
        name = html.escape(f"@{row['username']}" if row.get("username") else str(row["full_name"]))
        lines.append(f"{icon} {name} — <b>{row['total_supports']}</b> supports")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def cmd_invite(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return
    user = update.effective_user
    u = await db.get_user(user.id) or await db.upsert_user(user.id, user.username or "", user.full_name)
    refs = extract_refs(u)
    rem = REFS_FOR_BONUS - (refs % REFS_FOR_BONUS)
    me = await context.bot.get_me()
    bot_uname = me.username or "AuraIngthBot"
    ref_link = f"https://t.me/{bot_uname}?start=ref_{user.id}"
    await update.message.reply_text(
        f"🔗 <b>AURA // INGTH — Auto-Referral System</b>\n\n"
        f"• <b>Your Invites:</b> <code>{refs}</code>\n"
        f"• <b>Next Reward:</b> Invite <b>{rem}</b> more creator(s) → <b>+{REF_BONUS_CREDITS} Priority Credits</b>!\n\n"
        f"👇 <b>Your Personal Invite Link (Tap to Copy):</b>\n<code>{ref_link}</code>",
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def cmd_rules(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    await update.message.reply_text(
        "⌁ <b>AURA // INGTH — 3:1 Fair Growth Rules</b>\n\n"
        "1. Direct group link drops without <b>3 Credits</b> are auto-deleted.\n"
        f"2. Watch for at least <b>{MIN_WATCH_SECONDS}s+</b> (full watch) & leave a 5+ word genuine comment.\n"
        "3. Screenshot must be <b>fresh & uncropped</b> (top phone clock visible).\n"
        "4. Downloaded, WhatsApp-forwarded, or duplicate screenshots are rejected.\n"
        "5. Switch language anytime with <code>/lang</code>.",
        parse_mode=ParseMode.HTML,
    )


async def cmd_powerhour(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return
    if ADMIN_IDS and update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("🔒 Admin only.")
        return
    alert = (
        "⚡ <b>AURA // INGTH — POWER HOUR IS LIVE!</b> ⚡\n\n"
        "• 3 Credits ready? Run <code>/drop</code> in @AuraIngthBot!\n"
        "• Need credits? Run <code>/support</code> & send fresh screenshots!\n"
        "🔥 Top supporter wins <b>Creator of the Day</b>!"
    )
    target = int(GROUP_CHAT_ID) if GROUP_CHAT_ID else update.effective_chat.id
    await context.bot.send_message(chat_id=target, text=alert, parse_mode=ParseMode.HTML)


async def cmd_aistatus(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return
    if ADMIN_IDS and update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("🔒 Admin only.")
        return
    if context.args and context.args[0].lower() == "check":
        msg = await update.message.reply_text("🔍 Probing all Gemini keys...")
        await msg.edit_text("\n".join(await gemini_pool.probe_all_keys()), parse_mode=ParseMode.HTML)
    else:
        await update.message.reply_text(gemini_pool.format_status(), parse_mode=ParseMode.HTML)


ABUSE_WARNINGS: Dict[int, int] = {}


async def is_abusive_message(text: str) -> bool:
    prompt = (
        "You are a strict multilingual Telegram group moderator for a creator community. "
        "Decide if the following message contains profanity, swear words, slurs, sexual abuse, "
        "or harsh personal insults in ANY language (Hindi, Hinglish, English, Marathi, Tamil, "
        "Russian, Telugu, Bengali, etc., including censored or spaced spellings). "
        "Do NOT flag normal friendly creator/gaming talk (like 'killer edit', 'insane headshot'). "
        'Reply strictly in JSON: {"abusive": true/false}\n'
        f"Message: {text[:300]}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 20, "responseMimeType": "application/json"},
    }
    try:
        raw = await gemini_pool.generate(payload, timeout=10)
        return bool(json.loads(raw).get("abusive", False))
    except Exception:
        return False


async def group_link_gatekeeper(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user = update.message, update.effective_user
    if not msg or not user or not msg.text or user.id in ADMIN_IDS:
        return

    # 1. Unauthorized video link gatekeeper
    if VIDEO_URL_PATTERN.search(msg.text):
        try:
            await msg.delete()
            warn = await context.bot.send_message(
                chat_id=msg.chat_id,
                message_thread_id=msg.message_thread_id,
                text=f"🔒 {user.mention_html()}, earn <b>3 Credits</b> in @AuraIngthBot (<code>/support</code>) before posting links!",
                parse_mode=ParseMode.HTML,
            )
            await asyncio.sleep(20)
            await warn.delete()
        except Exception as exc:
            logger.warning("Gatekeeper error: %s", exc)
        return

    # 2. Multilingual AI Anti-Abuse Filter (1st Warning -> 2nd Strike Auto-Ban)
    if len(msg.text.strip()) >= 2 and await is_abusive_message(msg.text):
        try:
            await msg.delete()
            strikes = ABUSE_WARNINGS.get(user.id, 0) + 1
            ABUSE_WARNINGS[user.id] = strikes
            if strikes >= 2:
                await context.bot.ban_chat_member(chat_id=msg.chat_id, user_id=user.id)
                notice = await context.bot.send_message(
                    chat_id=msg.chat_id,
                    message_thread_id=msg.message_thread_id,
                    text=f"🚫 {user.mention_html()} has been <b>auto-banned</b> for repeated abusive language.",
                    parse_mode=ParseMode.HTML,
                )
            else:
                notice = await context.bot.send_message(
                    chat_id=msg.chat_id,
                    message_thread_id=msg.message_thread_id,
                    text=(
                        f"⚠️ <b>Warning 1/2</b> — {user.mention_html()}, abusive language is strictly "
                        "prohibited in <b>AURA // INGTH</b>. Next strike = instant auto-ban!"
                    ),
                    parse_mode=ParseMode.HTML,
                )
            await asyncio.sleep(20)
            await notice.delete()
        except Exception as exc:
            logger.warning("Anti-abuse moderation error (ensure bot has Delete + Ban rights): %s", exc)


def build_app() -> Application:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN missing!")
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("lang", cmd_lang))
    app.add_handler(CallbackQueryHandler(cb_open_lang, pattern=r"^open_lang$"))
    app.add_handler(CallbackQueryHandler(cb_lang_select, pattern=r"^lang:"))
    app.add_handler(CallbackQueryHandler(cb_niche_select, pattern=r"^niche:"))
    app.add_handler(CommandHandler("credits", cmd_credits))
    app.add_handler(CommandHandler("support", cmd_support))
    app.add_handler(CommandHandler("proof", cmd_proof))
    app.add_handler(CommandHandler("drop", cmd_drop))
    app.add_handler(CommandHandler("coach", cmd_coach))
    app.add_handler(CommandHandler("collab", cmd_collab))
    app.add_handler(CommandHandler("top", cmd_top))
    app.add_handler(CommandHandler("invite", cmd_invite))
    app.add_handler(CommandHandler("rules", cmd_rules))
    app.add_handler(CommandHandler("powerhour", cmd_powerhour))
    app.add_handler(CommandHandler("aistatus", cmd_aistatus))
    app.add_handler(MessageHandler((filters.PHOTO | filters.Document.IMAGE) & filters.ChatType.PRIVATE, handle_proof_submission))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUPS, group_link_gatekeeper))
    return app


def main() -> None:
    app = build_app()
    if WEBHOOK_URL:
        secret_path = f"webhook/{BOT_TOKEN.split(':')[0]}"
        app.run_webhook(
            listen="0.0.0.0",
            port=PORT,
            url_path=secret_path,
            webhook_url=f"{WEBHOOK_URL}/{secret_path}",
            drop_pending_updates=True,
        )
    else:
        app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()

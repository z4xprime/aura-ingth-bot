"""
AURA // INGTH — AI Creator Growth Bot (@AuraIngthBot)
Features:
  - 5-Key Gemini Auto-Failover Pool + Fastest-Model Cascade + Live Health Check (/aistatus)
  - 3:1 Fair Support Credit System + Group Link Gatekeeper
  - Anti-Cheat Proof Engine:
      1) 20-Second Minimum Watch Timer (/support -> /proof)
      2) SHA-256 Duplicate Screenshot Blocker
      3) Suspicious/Downloaded Filename Detector (for File/Document uploads)
      4) Strict Gemini Vision System Prompt: IST Status-Bar Clock Check (±15 min),
         Anti-Download/Anti-Crop Check & 5+ Word Genuine Comment Verification
  - AI Hook, Caption & Retention Coach (/coach) & Collab Matchmaker (/collab)
  - Dual DB: Supabase REST (Render Cloud) + SQLite fallback (Local/Termux)
"""

import asyncio
import base64
import hashlib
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
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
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

# Tracks when each user requested /support or last submitted a proof (in-memory timer)
USER_WATCH_TIMERS: Dict[int, float] = {}

NICHES = [
    "Tech & AI",
    "Gaming",
    "Vlogs & Lifestyle",
    "Comedy & Memes",
    "Education & Finance",
    "Art & Edits",
]

VIDEO_URL_PATTERN = re.compile(
    r"(https?://(?:www\.|m\.)?(?:instagram\.com/(?:reel|p|tv)/[^\s]+|"
    r"(?:youtube\.com/(?:watch\?v=|shorts/)|youtu\.be/)[^\s]+))",
    re.IGNORECASE,
)

# Filename heuristics for detecting downloaded/forwarded/edited files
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
    """Checks uploaded file name to catch downloaded/forwarded/edited fake proofs."""
    if not filename:
        return {"blocked": False, "note": "Compressed photo (no filename metadata)."}
    if SUSPICIOUS_FILENAME_RE.search(filename):
        return {
            "blocked": True,
            "note": f"Suspicious downloaded/forwarded filename detected: '{filename}'",
        }
    if GENUINE_SCREENSHOT_NAME_RE.search(filename):
        return {
            "blocked": False,
            "note": f"Filename matches native screenshot pattern: '{filename}'",
        }
    return {
        "blocked": False,
        "note": (
            f"Non-standard filename '{filename}' (does not look like a native "
            "Screenshot_YYYYMMDD file — inspect carefully for download/edit signs)."
        ),
    }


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
        if len(self.key) <= 10:
            return "***"
        return f"{self.key[:5]}…{self.key[-4:]}"

    def is_available(self) -> bool:
        if self.status == "INVALID":
            return False
        return time.time() >= self.cooldown_until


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

        logger.info(
            "GeminiKeyPool loaded %d key(s) | Models: %s",
            len(self.slots),
            ", ".join(GEMINI_MODELS),
        )

    def _ordered_slots(self) -> List[KeySlot]:
        if not self.slots:
            return []
        n = len(self.slots)
        start = self._rr_index % n
        self._rr_index = (self._rr_index + 1) % n
        return self.slots[start:] + self.slots[:start]

    async def generate(self, payload: Dict[str, Any], timeout: int = 30) -> str:
        if not self.slots:
            raise RuntimeError("Koi bhi GEMINI_API_KEY_1..5 set nahi hai.")

        last_err = "All Gemini keys failed or hit quota."
        async with httpx.AsyncClient(timeout=timeout) as client:
            for model in GEMINI_MODELS:
                for slot in self._ordered_slots():
                    if not slot.is_available():
                        continue

                    url = (
                        f"https://generativelanguage.googleapis.com/v1beta/models/"
                        f"{model}:generateContent?key={slot.key}"
                    )
                    t0 = time.perf_counter()
                    try:
                        r = await client.post(url, json=payload)
                        latency_ms = int((time.perf_counter() - t0) * 1000)

                        if r.status_code == 200:
                            data = r.json()
                            text = (
                                data["candidates"][0]["content"]["parts"][0]["text"]
                                .strip()
                            )
                            slot.status = "OK"
                            slot.cooldown_until = 0.0
                            slot.ok_count += 1
                            slot.last_latency_ms = latency_ms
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
                            slot.last_error = f"{r.status_code} Invalid/Disabled Key"
                            last_err = slot.last_error
                            continue

                        if r.status_code == 404:
                            last_err = f"404 Model {model} not available"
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
            return ["❌ Koi Gemini API key configured nahi hai."]

        model = GEMINI_MODELS[0]
        test_payload = {
            "contents": [{"parts": [{"text": "Reply with OK"}]}],
            "generationConfig": {"maxOutputTokens": 4, "temperature": 0},
        }
        lines = [f"⚡ <b>Live Key Probe</b> (Model: <code>{model}</code>)\n"]
        async with httpx.AsyncClient(timeout=15) as client:
            for slot in self.slots:
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{model}:generateContent?key={slot.key}"
                )
                t0 = time.perf_counter()
                try:
                    r = await client.post(url, json=test_payload)
                    ms = int((time.perf_counter() - t0) * 1000)
                    if r.status_code == 200:
                        slot.status = "OK"
                        slot.cooldown_until = 0.0
                        slot.last_latency_ms = ms
                        slot.last_model = model
                        slot.last_error = ""
                        lines.append(f"✅ <b>{slot.name}</b> (<code>{slot.masked}</code>) — Working ({ms}ms)")
                    elif r.status_code == 429:
                        slot.status = "COOLDOWN"
                        slot.cooldown_until = time.time() + 65
                        slot.last_error = "429 Quota Full"
                        lines.append(f"⏳ <b>{slot.name}</b> (<code>{slot.masked}</code>) — Quota Full (429)")
                    elif r.status_code in (401, 403):
                        slot.status = "INVALID"
                        slot.last_error = f"HTTP {r.status_code} Invalid"
                        lines.append(f"❌ <b>{slot.name}</b> (<code>{slot.masked}</code>) — Invalid Key ({r.status_code})")
                    else:
                        slot.status = "ERROR"
                        slot.last_error = f"HTTP {r.status_code}"
                        lines.append(f"⚠️ <b>{slot.name}</b> (<code>{slot.masked}</code>) — HTTP {r.status_code}")
                except Exception as exc:
                    slot.status = "ERROR"
                    slot.last_error = str(exc)[:40]
                    lines.append(f"⚠️ <b>{slot.name}</b> (<code>{slot.masked}</code>) — Timeout/Err")
        return lines

    def format_status(self) -> str:
        if not self.slots:
            return "❌ Koi bhi <code>GEMINI_API_KEY_1..5</code> set nahi hai."
        now = time.time()
        lines = [
            "◈ <b>AURA // INGTH — Gemini Key Pool</b>",
            f"• <b>Fastest Model Cascade:</b> <code>{' → '.join(GEMINI_MODELS)}</code>\n",
        ]
        for slot in self.slots:
            if slot.status == "INVALID":
                badge = "❌ INVALID"
            elif slot.cooldown_until > now:
                rem = int(slot.cooldown_until - now)
                badge = f"⏳ COOLDOWN ({rem}s)"
            elif slot.status == "OK":
                badge = f"✅ ACTIVE ({slot.last_latency_ms}ms)"
            else:
                badge = f"🟢 {slot.status}"
            err = f" | {slot.last_error}" if slot.last_error else ""
            lines.append(
                f"• <b>{slot.name}</b> (<code>{slot.masked}</code>): {badge} "
                f"[OK:{slot.ok_count} / Fail:{slot.fail_count}]{err}"
            )
        lines.append("\nTip: Live quota check ke liye bhejo <code>/aistatus check</code>")
        return "\n".join(lines)


gemini_pool = GeminiKeyPool()


# ==============================================================================
# DATABASE LAYER (Supabase REST / Local SQLite Fallback)
# ==============================================================================
class Database:
    def __init__(self) -> None:
        self.use_supabase = bool(SUPABASE_URL and SUPABASE_KEY)
        self.sqlite_path = os.getenv("SQLITE_PATH", "aura_ingth.db")
        if not self.use_supabase:
            self._init_sqlite()
            logger.info("DB Mode: Local SQLite (%s)", self.sqlite_path)
        else:
            logger.info("DB Mode: Supabase Cloud (%s)", SUPABASE_URL)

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
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    full_name TEXT,
                    niche TEXT,
                    social_handle TEXT,
                    credits INTEGER DEFAULT 0,
                    total_supports INTEGER DEFAULT 0,
                    total_drops INTEGER DEFAULT 0,
                    created_at TEXT
                );
                CREATE TABLE IF NOT EXISTS videos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    username TEXT,
                    niche TEXT NOT NULL,
                    url TEXT NOT NULL,
                    created_at TEXT
                );
                CREATE TABLE IF NOT EXISTS proofs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    image_hash TEXT UNIQUE NOT NULL,
                    verdict TEXT,
                    created_at TEXT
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
            row = conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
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
            "social_handle": (
                social_handle
                if social_handle is not None
                else (existing["social_handle"] if existing else None)
            ),
            "credits": existing["credits"] if existing else 0,
            "total_supports": existing["total_supports"] if existing else 0,
            "total_drops": existing["total_drops"] if existing else 0,
            "created_at": existing["created_at"] if existing else now,
        }

        if self.use_supabase:
            headers = self._sb_headers()
            headers["Prefer"] = "resolution=merge-duplicates,return=representation"
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.post(
                    f"{SUPABASE_URL}/rest/v1/users",
                    headers=headers,
                    json=data,
                )
                r.raise_for_status()
                return r.json()[0]

        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute(
                """
                INSERT INTO users (user_id, username, full_name, niche, social_handle,
                                   credits, total_supports, total_drops, created_at)
                VALUES (:user_id, :username, :full_name, :niche, :social_handle,
                        :credits, :total_supports, :total_drops, :created_at)
                ON CONFLICT(user_id) DO UPDATE SET
                    username=excluded.username,
                    full_name=excluded.full_name,
                    niche=excluded.niche,
                    social_handle=excluded.social_handle
                """,
                data,
            )
        return data

    async def update_credits(
        self,
        user_id: int,
        delta_credits: int = 0,
        delta_supports: int = 0,
        delta_drops: int = 0,
    ) -> int:
        user = await self.get_user(user_id)
        if not user:
            return 0
        new_credits = max(0, int(user["credits"]) + delta_credits)
        new_supports = int(user["total_supports"]) + delta_supports
        new_drops = int(user["total_drops"]) + delta_drops

        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.patch(
                    f"{SUPABASE_URL}/rest/v1/users",
                    headers=self._sb_headers(),
                    params={"user_id": f"eq.{user_id}"},
                    json={
                        "credits": new_credits,
                        "total_supports": new_supports,
                        "total_drops": new_drops,
                    },
                )
                r.raise_for_status()
            return new_credits

        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute(
                """
                UPDATE users
                SET credits = ?, total_supports = ?, total_drops = ?
                WHERE user_id = ?
                """,
                (new_credits, new_supports, new_drops, user_id),
            )
        return new_credits

    async def add_video(self, user_id: int, username: str, niche: str, url: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        payload = {
            "user_id": user_id,
            "username": username or "creator",
            "niche": niche,
            "url": url,
            "created_at": now,
        }
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.post(
                    f"{SUPABASE_URL}/rest/v1/videos",
                    headers=self._sb_headers(),
                    json=payload,
                )
                r.raise_for_status()
            return

        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute(
                """
                INSERT INTO videos (user_id, username, niche, url, created_at)
                VALUES (:user_id, :username, :niche, :url, :created_at)
                """,
                payload,
            )

    async def get_videos_to_support(
        self, user_id: int, niche: Optional[str], limit: int = 3
    ) -> List[Dict[str, Any]]:
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                params = {
                    "user_id": f"neq.{user_id}",
                    "order": "id.desc",
                    "limit": limit,
                }
                if niche:
                    params["niche"] = f"eq.{niche}"
                r = await client.get(
                    f"{SUPABASE_URL}/rest/v1/videos",
                    headers=self._sb_headers(),
                    params=params,
                )
                r.raise_for_status()
                rows = r.json()
                if len(rows) < limit and niche:
                    r2 = await client.get(
                        f"{SUPABASE_URL}/rest/v1/videos",
                        headers=self._sb_headers(),
                        params={"user_id": f"neq.{user_id}", "order": "id.desc", "limit": limit},
                    )
                    r2.raise_for_status()
                    seen = {v["id"] for v in rows}
                    for v in r2.json():
                        if v["id"] not in seen and len(rows) < limit:
                            rows.append(v)
                return rows

        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            rows: List[Dict[str, Any]] = []
            if niche:
                cur = conn.execute(
                    """
                    SELECT * FROM videos
                    WHERE user_id != ? AND niche = ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (user_id, niche, limit),
                )
                rows = [dict(r) for r in cur.fetchall()]
            if len(rows) < limit:
                cur2 = conn.execute(
                    "SELECT * FROM videos WHERE user_id != ? ORDER BY id DESC LIMIT ?",
                    (user_id, limit),
                )
                seen = {v["id"] for v in rows}
                for r in cur2.fetchall():
                    d = dict(r)
                    if d["id"] not in seen and len(rows) < limit:
                        rows.append(d)
            return rows

    async def proof_hash_exists(self, image_hash: str) -> bool:
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.get(
                    f"{SUPABASE_URL}/rest/v1/proofs",
                    headers=self._sb_headers(),
                    params={"image_hash": f"eq.{image_hash}", "limit": 1},
                )
                r.raise_for_status()
                return len(r.json()) > 0

        with sqlite3.connect(self.sqlite_path) as conn:
            row = conn.execute(
                "SELECT 1 FROM proofs WHERE image_hash = ?", (image_hash,)
            ).fetchone()
            return row is not None

    async def save_proof(self, user_id: int, image_hash: str, verdict: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        payload = {
            "user_id": user_id,
            "image_hash": image_hash,
            "verdict": verdict[:200],
            "created_at": now,
        }
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.post(
                    f"{SUPABASE_URL}/rest/v1/proofs",
                    headers=self._sb_headers(),
                    json=payload,
                )
                r.raise_for_status()
            return

        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute(
                """
                INSERT INTO proofs (user_id, image_hash, verdict, created_at)
                VALUES (:user_id, :image_hash, :verdict, :created_at)
                """,
                payload,
            )

    async def get_leaderboard(self, limit: int = 10) -> List[Dict[str, Any]]:
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.get(
                    f"{SUPABASE_URL}/rest/v1/users",
                    headers=self._sb_headers(),
                    params={"order": "total_supports.desc", "limit": limit},
                )
                r.raise_for_status()
                return r.json()

        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.execute(
                "SELECT * FROM users ORDER BY total_supports DESC LIMIT ?", (limit,)
            )
            return [dict(r) for r in cur.fetchall()]

    async def find_collab_partner(
        self, user_id: int, niche: str
    ) -> Optional[Dict[str, Any]]:
        if self.use_supabase:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.get(
                    f"{SUPABASE_URL}/rest/v1/users",
                    headers=self._sb_headers(),
                    params={
                        "user_id": f"neq.{user_id}",
                        "niche": f"eq.{niche}",
                        "order": "total_supports.desc",
                        "limit": 10,
                    },
                )
                r.raise_for_status()
                rows = r.json()
                return rows[0] if rows else None

        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                """
                SELECT * FROM users
                WHERE user_id != ? AND niche = ?
                ORDER BY RANDOM() LIMIT 1
                """,
                (user_id, niche),
            ).fetchone()
            return dict(row) if row else None


db = Database()


# ==============================================================================
# AI HELPER FUNCTIONS (Strict Anti-Cheat Vision Prompt + 5-Key Pool)
# ==============================================================================
async def gemini_text(prompt: str) -> str:
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.7, "maxOutputTokens": 600},
    }
    return await gemini_pool.generate(payload, timeout=25)


async def gemini_verify_screenshot(
    image_bytes: bytes, mime_type: str, filename_note: str
) -> Dict[str, Any]:
    now_ist = datetime.now(IST)
    time_24 = now_ist.strftime("%H:%M")
    time_12 = now_ist.strftime("%I:%M %p").lstrip("0")
    date_str = now_ist.strftime("%d %b %Y")

    b64_img = base64.b64encode(image_bytes).decode("utf-8")
    system_prompt = (
        "You are the strict anti-cheat AI verifier for the AURA // INGTH creator community.\n"
        f"CURRENT SERVER TIME (India/IST): {time_24} ({time_12}), Date: {date_str}.\n"
        f"FILE METADATA CHECK: {filename_note}\n\n"
        "Perform ALL 4 checks strictly before approving:\n"
        "1. LIVE TIME CHECK: Look at the phone's top status-bar clock in the screenshot. "
        "It MUST be a fresh screenshot taken within ±15 minutes of the current IST time "
        f"({time_24} / {time_12}). If the status bar is cropped out/missing OR the phone clock "
        "differs by more than 15 minutes (old screenshot), REJECT.\n"
        "2. AUTHENTIC SCREENSHOT CHECK: Must be a genuine full-screen phone screenshot of "
        "Instagram Reels/Post or YouTube Shorts/Video. REJECT if it looks downloaded from the web, "
        "forwarded from WhatsApp/Telegram, gallery preview screenshot, edited/photoshopped, "
        "or heavily cropped to hide the status bar or username.\n"
        "3. GENUINE ENGAGEMENT CHECK: Must clearly show a Like (red/filled heart or thumbs up) "
        "AND/OR a meaningful comment (at least 4-5 real words related to the video). "
        "REJECT spam comments like 'Nice', 'OP', 'Good', 'Sub4Sub', or emoji-only comments.\n"
        "4. DUPLICATE / REUSED SIGN CHECK: If it shows a gallery viewer UI, chat bubble border, "
        "or download overlay, REJECT.\n\n"
        'Respond strictly in JSON: {"approved": true/false, "detected_time": "HH:MM or none", '
        '"reason": "short 1-line Hinglish reason"}'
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
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    raw_text = await gemini_pool.generate(payload, timeout=30)
    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        return {
            "approved": False,
            "detected_time": "none",
            "reason": "Screenshot clear nahi tha ya time read nahi hua, fresh full screenshot bhejo.",
        }


# ==============================================================================
# COMMAND HANDLERS
# ==============================================================================
def niche_keyboard() -> InlineKeyboardMarkup:
    rows = []
    for i in range(0, len(NICHES), 2):
        row = [
            InlineKeyboardButton(text=n, callback_data=f"niche:{n}")
            for n in NICHES[i : i + 2]
        ]
        rows.append(row)
    return InlineKeyboardMarkup(rows)


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user or not update.message:
        return
    await db.upsert_user(user.id, user.username or "", user.full_name)
    text = (
        "✦ <b>Welcome to AURA // INGTH AI</b> ✦\n\n"
        "Chhote creators ka AI-powered growth circle — <b>Zero Spam, 100% Real Reach</b>.\n\n"
        "<b>3:1 System kaise kaam karta hai:</b>\n"
        "1️⃣ <code>/support</code> se apne niche ke 3 videos lo (Watch timer start hoga)\n"
        "2️⃣ Video poora dekho + meaningful comment karo, phir <b>fresh full screenshot</b> "
        "(top clock visible) yahin bhejo\n"
        "3️⃣ AI time + authenticity verify karke <b>+1 Credit</b> dega\n"
        "4️⃣ <b>3 Credits</b> hote hi <code>/drop &lt;link&gt;</code> se apna video boost karo!\n\n"
        "👇 <b>Start karne ke liye apna Niche select karo:</b>"
    )
    await update.message.reply_text(
        text, parse_mode=ParseMode.HTML, reply_markup=niche_keyboard()
    )


async def cb_niche_select(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.from_user:
        return
    await query.answer()
    niche = query.data.split("niche:", 1)[1]
    u = query.from_user
    await db.upsert_user(u.id, u.username or "", u.full_name, niche=niche)
    await query.edit_message_text(
        f"✅ Niche set: <b>{niche}</b>\n\n"
        "Ab <code>/support</code> dabao aur apne pehle 3 credits earn karna shuru karo!\n"
        "Video hook check karne ke liye try karo: <code>/coach mera reel topic...</code>",
        parse_mode=ParseMode.HTML,
    )


async def cmd_credits(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return
    u = await db.get_user(update.effective_user.id)
    if not u:
        await update.message.reply_text("Pehle /start dabakar profile setup karo.")
        return
    needed = max(0, CREDITS_PER_DROP - int(u["credits"]))
    status = (
        "🔥 Ready to <code>/drop</code> your video!"
        if needed == 0
        else f"⚡ Video drop karne ke liye <b>{needed}</b> aur credit chahiye."
    )
    await update.message.reply_text(
        f"◈ <b>AURA // INGTH — Creator Card</b>\n\n"
        f"• <b>Creator:</b> {u['full_name']}\n"
        f"• <b>Niche:</b> {u['niche'] or 'Not set (/start)'}\n"
        f"• <b>Credits:</b> <code>{u['credits']}</code>\n"
        f"• <b>Total Supports:</b> <code>{u['total_supports']}</code>\n"
        f"• <b>Videos Dropped:</b> <code>{u['total_drops']}</code>\n\n"
        f"{status}",
        parse_mode=ParseMode.HTML,
    )


async def cmd_support(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return
    u = await db.get_user(update.effective_user.id)
    if not u or not u.get("niche"):
        await update.message.reply_text("Pehle /start dabakar apna Niche select karo.")
        return

    videos = await db.get_videos_to_support(update.effective_user.id, u["niche"], limit=3)
    if not videos:
        await update.message.reply_text(
            "Abhi queue me naye videos nahi hain! Jaise hi creators drop karenge, yahan dikhenge."
        )
        return

    # Start the watch timer for this user
    USER_WATCH_TIMERS[update.effective_user.id] = time.time()

    lines = [f"⚡ <b>Support Queue ({u['niche']})</b>\n"]
    for idx, v in enumerate(videos, 1):
        handle = f"@{v['username']}" if v.get("username") else "Creator"
        lines.append(f"{idx}. {handle} ({v['niche']})\n{v['url']}\n")
    lines.append(
        f"⏱️ <b>Watch Timer Started ({MIN_WATCH_SECONDS}s min):</b>\n"
        "Video poora dekho + 5+ words ka genuine comment karo, phir <b>uncropped fresh screenshot</b> "
        "(jisme upar phone ka time dikh raha ho) yahin DM me bhejo <b>+1 Credit</b> ke liye!"
    )
    await update.message.reply_text(
        "\n".join(lines),
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def cmd_proof(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    await update.message.reply_text(
        "✧ Apna <b>Fresh Full Screenshot</b> (upar phone ka live time visible hona chahiye, "
        "cropped ya downloaded image reject hogi) seedha is chat me bhejo. "
        f"Pehle <code>/support</code> lekar kam se kam <b>{MIN_WATCH_SECONDS} sec</b> video zaroor dekho!"
    )


async def handle_proof_submission(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles both Photo and Image Document uploads in DM with timer, filename, hash & AI time check."""
    msg = update.message
    user = update.effective_user
    if not msg or not user:
        return
    if update.effective_chat and update.effective_chat.type != ChatType.PRIVATE:
        return

    # 1. Watch-Time Timer Check (prevents instant skip / fake rapid proof spam)
    now_ts = time.time()
    last_ts = USER_WATCH_TIMERS.get(user.id)
    if last_ts is not None:
        elapsed = int(now_ts - last_ts)
        if elapsed < MIN_WATCH_SECONDS:
            rem = MIN_WATCH_SECONDS - elapsed
            await msg.reply_text(
                f"⏱️ <b>Itni jaldi nahi!</b> Video poora dekho — abhi <b>{rem} seconds</b> "
                "baaki hain watch timer complete hone me. Phir fresh screenshot bhejo.",
                parse_mode=ParseMode.HTML,
            )
            return

    # 2. Extract file + inspect filename if sent as Document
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
        await msg.reply_text(
            f"🚫 <b>Fake/Downloaded File Detected!</b>\n"
            f"• Reason: {fname_check['note']}\n"
            "Downloaded ya WhatsApp forwarded photo allowed nahi hai—apne phone se seedha "
            "<b>fresh screenshot</b> lekar bhejo.",
            parse_mode=ParseMode.HTML,
        )
        return

    u = await db.get_user(user.id)
    if not u:
        await db.upsert_user(user.id, user.username or "", user.full_name)

    wait_msg = await msg.reply_text("🔍 AI live time, authenticity aur duplicate check kar raha hai...")
    try:
        tg_file = await context.bot.get_file(file_id)
        image_bytes = bytes(await tg_file.download_as_bytearray())
        img_hash = hashlib.sha256(image_bytes).hexdigest()

        # 3. Duplicate Screenshot Hash Check
        if await db.proof_hash_exists(img_hash):
            await wait_msg.edit_text(
                "❌ <b>Duplicate Screenshot!</b> Yeh screenshot pehle hi submit ho chuka hai. "
                "Nayi video support karke fresh screenshot bhejo.",
                parse_mode=ParseMode.HTML,
            )
            return

        # 4. Gemini Vision Anti-Cheat Verification (Live IST Clock + Crop + Comment Quality)
        result = await gemini_verify_screenshot(image_bytes, mime_type, fname_check["note"])
        if result.get("approved"):
            await db.save_proof(user.id, img_hash, result.get("reason", "Approved"))
            new_balance = await db.update_credits(
                user.id, delta_credits=1, delta_supports=1
            )
            # Reset timer for next video so user must watch next video >= MIN_WATCH_SECONDS too
            USER_WATCH_TIMERS[user.id] = time.time()

            detected_t = result.get("detected_time", "Verified")
            extra = (
                "\n\n🔥 <b>3 Credits pure ho gaye!</b> Ab <code>/drop &lt;video_link&gt;</code> use kar sakte ho."
                if new_balance >= CREDITS_PER_DROP
                else ""
            )
            await wait_msg.edit_text(
                f"✅ <b>Proof Verified! +1 Credit Added</b>\n"
                f"• <b>Time Match:</b> <code>{detected_t}</code>\n"
                f"• <b>Note:</b> {result.get('reason', 'Genuine support')}\n"
                f"• <b>Total Credits:</b> <b>{new_balance}</b>{extra}",
                parse_mode=ParseMode.HTML,
            )
        else:
            detected_t = result.get("detected_time", "none")
            await wait_msg.edit_text(
                f"❌ <b>Proof Rejected</b>\n"
                f"• <b>Detected Clock:</b> <code>{detected_t}</code>\n"
                f"• <b>Reason:</b> {result.get('reason', 'Fresh uncropped screenshot + genuine comment nahi mila')}\n\n"
                "Tip: Full uncropped screenshot (upar phone ka live time dikhe) + 5-word comment bhejo.",
                parse_mode=ParseMode.HTML,
            )
    except Exception as exc:
        logger.exception("Proof verification error: %s", exc)
        await wait_msg.edit_text("⚠️ Verify karte waqt temporary error aaya. Thodi der me try karo.")


async def cmd_drop(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return
    user = update.effective_user
    u = await db.get_user(user.id)
    if not u or not u.get("niche"):
        await update.message.reply_text("Pehle /start dabakar apna Niche set karo.")
        return

    if not context.args:
        await update.message.reply_text(
            "▲ Format: <code>/drop https://www.instagram.com/reel/...</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    match = VIDEO_URL_PATTERN.search(" ".join(context.args))
    if not match:
        await update.message.reply_text(
            "❌ Valid Instagram Reel/Post ya YouTube Short/Video link bhejo."
        )
        return

    if int(u["credits"]) < CREDITS_PER_DROP:
        need = CREDITS_PER_DROP - int(u["credits"])
        await update.message.reply_text(
            f"🔒 Video drop karne ke liye <b>{CREDITS_PER_DROP} Credits</b> chahiye.\n"
            f"Tumhare paas abhi <b>{u['credits']}</b> hain ({need} aur chahiye).\n"
            "<code>/support</code> dabakar pehle creators ko support karo!",
            parse_mode=ParseMode.HTML,
        )
        return

    video_url = match.group(1)
    new_credits = await db.update_credits(
        user.id, delta_credits=-CREDITS_PER_DROP, delta_drops=1
    )
    await db.add_video(user.id, user.username or user.full_name, u["niche"], video_url)

    boost_card = (
        f"▲ <b>NEW BOOST DROP — {u['niche']}</b>\n\n"
        f"• <b>Creator:</b> @{user.username if user.username else user.full_name}\n"
        f"• <b>Video:</b> {video_url}\n\n"
        "⚡ <i>Full watch + 5-word genuine comment karo aur @AuraIngthBot pe fresh screenshot bhejkar +1 Credit lo!</i>"
    )

    await update.message.reply_text(
        f"🚀 <b>Video Queue me Live ho gaya!</b>\nRemaining Credits: <b>{new_credits}</b>",
        parse_mode=ParseMode.HTML,
    )

    if GROUP_CHAT_ID:
        try:
            await context.bot.send_message(
                chat_id=int(GROUP_CHAT_ID),
                text=boost_card,
                parse_mode=ParseMode.HTML,
            )
        except Exception as exc:
            logger.warning("Could not post boost card to GROUP_CHAT_ID: %s", exc)


async def cmd_coach(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    topic = " ".join(context.args).strip()
    if not topic:
        await update.message.reply_text(
            "❖ <b>AI Hook & Retention Coach</b>\n\n"
            "Usage: <code>/coach apna reel idea ya first 3-sec hook likho</code>\n"
            "Example: <code>/coach Free Fire headshot sensitivity settings 2026</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    wait_msg = await update.message.reply_text("❖ AI Coach analyze kar raha hai...")
    prompt = (
        "You are an expert Indian short-form video growth coach for Instagram Reels & YouTube Shorts. "
        "Reply in crisp, punchy Hinglish (under 180 words) for this creator's idea/hook:\n"
        f"'{topic}'\n\n"
        "Give:\n"
        "1. Retention Verdict (1 line)\n"
        "2. 3 Scroll-Stopping First-3-Second Hooks\n"
        "3. 1 High-Engagement Caption with CTA\n"
        "4. 5 Targeted Niche Hashtags"
    )
    try:
        reply = await gemini_text(prompt)
        await wait_msg.edit_text(
            f"❖ <b>AURA // INGTH AI Coach</b>\n\n{reply}", parse_mode=ParseMode.HTML
        )
    except Exception as exc:
        logger.exception("Coach error: %s", exc)
        await wait_msg.edit_text("⚠️ AI Coach abhi busy hai, 10 second baad try karo.")


async def cmd_collab(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return
    u = await db.get_user(update.effective_user.id)
    if not u or not u.get("niche"):
        await update.message.reply_text("Pehle /start dabakar apna Niche set karo.")
        return

    partner = await db.find_collab_partner(update.effective_user.id, u["niche"])
    if not partner:
        await update.message.reply_text(
            f"⟡ <b>{u['niche']}</b> niche me abhi aur creators join ho rahe hain. "
            "Thode aur members aate hi yahan instant collab match milega!",
            parse_mode=ParseMode.HTML,
        )
        return

    partner_tag = f"@{partner['username']}" if partner.get("username") else partner["full_name"]
    idea_prompt = (
        f"Give 1 short, viral 30-second Instagram Collab Reel idea in Hinglish for two small creators "
        f"in the '{u['niche']}' niche. Include Hook + Split-Screen/Remix format in under 80 words."
    )
    try:
        idea = await gemini_text(idea_prompt)
    except Exception:
        idea = "Dono ek hi topic par 'Myth vs Reality' split-screen collab reel banao!"

    await update.message.reply_text(
        f"⟡ <b>AI Collab Match Found!</b>\n\n"
        f"• <b>Partner:</b> {partner_tag}\n"
        f"• <b>Niche:</b> {u['niche']}\n\n"
        f"<b>Collab Reel Idea:</b>\n{idea}",
        parse_mode=ParseMode.HTML,
    )


async def cmd_top(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    leaders = await db.get_leaderboard(limit=10)
    if not leaders:
        await update.message.reply_text("Abhi leaderboard empty hai — pehle supporter bano!")
        return

    medals = ["🥇", "🥈", "🥉"]
    lines = ["★ <b>AURA // INGTH — Top Supporters</b>\n"]
    for idx, row in enumerate(leaders):
        icon = medals[idx] if idx < 3 else f"{idx + 1}."
        name = f"@{row['username']}" if row.get("username") else row["full_name"]
        lines.append(f"{icon} {name} — <b>{row['total_supports']}</b> supports")
    lines.append("\n🔥 Top supporter ko milta hai <b>Creator of the Day</b> spotlight!")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def cmd_rules(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    await update.message.reply_text(
        "⌁ <b>AURA // INGTH — 3:1 Fair Growth Rules</b>\n\n"
        "1. Bina <b>3 Credits</b> ke group me direct video link daalna mana hai (auto-delete hoga).\n"
        f"2. Video kam se kam <b>{MIN_WATCH_SECONDS} sec+</b> (100% watch time) dekho aur 5+ words ka genuine comment karo.\n"
        "3. Screenshot <b>fresh & uncropped</b> hona chahiye (top phone clock live IST time se ±15 min match karega).\n"
        "4. Downloaded, WhatsApp-forwarded, ya duplicate screenshots AI turant reject karega.\n"
        "5. Daily <b>Power Hour</b> me active raho maximum organic push ke liye!",
        parse_mode=ParseMode.HTML,
    )


async def cmd_powerhour(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return
    if ADMIN_IDS and update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("🔒 Sirf admin ye command chala sakta hai.")
        return

    alert = (
        "⚡ <b>AURA // INGTH — POWER HOUR IS LIVE!</b> ⚡\n\n"
        "Agle 60 minutes sab creators ek saath online hain:\n"
        "• Jin creators ke paas <b>3 Credits</b> hain → <code>/drop</code> karo @AuraIngthBot me!\n"
        "• Baaki sab <code>/support</code> lekar full watch + genuine comment karo!\n\n"
        "🔥 Sabse zyada support dene wale ko aaj ka <b>Creator of the Day</b> spotlight milega!"
    )
    target_chat = int(GROUP_CHAT_ID) if GROUP_CHAT_ID else update.effective_chat.id
    await context.bot.send_message(chat_id=target_chat, text=alert, parse_mode=ParseMode.HTML)
    if GROUP_CHAT_ID and update.effective_chat.id != int(GROUP_CHAT_ID):
        await update.message.reply_text("✅ Power Hour alert group me bhej diya gaya!")


async def cmd_aistatus(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return
    if ADMIN_IDS and update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("🔒 Sirf admin API pool status dekh sakta hai.")
        return

    if context.args and context.args[0].lower() == "check":
        msg = await update.message.reply_text("🔍 Sabhi Gemini keys ka live quota check chal raha hai...")
        lines = await gemini_pool.probe_all_keys()
        await msg.edit_text("\n".join(lines), parse_mode=ParseMode.HTML)
    else:
        await update.message.reply_text(
            gemini_pool.format_status(), parse_mode=ParseMode.HTML
        )


# ==============================================================================
# GROUP LINK GATEKEEPER
# ==============================================================================
async def group_link_gatekeeper(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    user = update.effective_user
    if not msg or not user or not msg.text:
        return
    if user.id in ADMIN_IDS:
        return
    if not VIDEO_URL_PATTERN.search(msg.text):
        return

    try:
        await msg.delete()
        warn = await context.bot.send_message(
            chat_id=msg.chat_id,
            message_thread_id=msg.message_thread_id,
            text=(
                f"🔒 {user.mention_html()}, direct link drop allowed nahi hai!\n"
                "Pehle @AuraIngthBot me <b>3 Credits</b> earn karo (<code>/support</code> → fresh screenshot) "
                "phir <code>/drop &lt;link&gt;</code> se officially post karo."
            ),
            parse_mode=ParseMode.HTML,
        )
        await asyncio.sleep(20)
        await warn.delete()
    except Exception as exc:
        logger.warning("Gatekeeper could not delete message (make bot Admin!): %s", exc)


# ==============================================================================
# ENTRYPOINT (Webhook on Render / Polling on Termux & Local)
# ==============================================================================
def build_app() -> Application:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN missing! Set it in .env or Render Environment Variables.")

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CallbackQueryHandler(cb_niche_select, pattern=r"^niche:"))
    app.add_handler(CommandHandler("credits", cmd_credits))
    app.add_handler(CommandHandler("support", cmd_support))
    app.add_handler(CommandHandler("proof", cmd_proof))
    app.add_handler(CommandHandler("drop", cmd_drop))
    app.add_handler(CommandHandler("coach", cmd_coach))
    app.add_handler(CommandHandler("collab", cmd_collab))
    app.add_handler(CommandHandler("top", cmd_top))
    app.add_handler(CommandHandler("rules", cmd_rules))
    app.add_handler(CommandHandler("powerhour", cmd_powerhour))
    app.add_handler(CommandHandler("aistatus", cmd_aistatus))

    # Accepts both compressed Photos and uncompressed Image Documents in DM
    app.add_handler(
        MessageHandler(
            (filters.PHOTO | filters.Document.IMAGE) & filters.ChatType.PRIVATE,
            handle_proof_submission,
        )
    )
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUPS,
            group_link_gatekeeper,
        )
    )
    return app


def main() -> None:
    app = build_app()
    if WEBHOOK_URL:
        secret_path = f"webhook/{BOT_TOKEN.split(':')[0]}"
        full_webhook = f"{WEBHOOK_URL}/{secret_path}"
        logger.info("Starting WEBHOOK mode on port %s -> %s", PORT, full_webhook)
        app.run_webhook(
            listen="0.0.0.0",
            port=PORT,
            url_path=secret_path,
            webhook_url=full_webhook,
            drop_pending_updates=True,
        )
    else:
        logger.info("Starting POLLING mode (Local / Termux)...")
        app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()

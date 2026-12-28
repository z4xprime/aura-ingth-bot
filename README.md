# AURA // INGTH — `@AuraIngthBot` Deploy Guide (Render + Supabase Free 24/7)

## Step 1: Supabase Database Setup (2 Minutes — Free)
1. [supabase.com](https://supabase.com) par free account banao aur **New Project** create karo.
2. Left menu me **SQL Editor → New Query** kholo.
3. `supabase_schema.sql` ka poora code paste karke **Run** dabao.
4. **Project Settings → API** me jaakar **Project URL** (`SUPABASE_URL`) aur **service_role key** (`SUPABASE_KEY`) copy kar lo.

## Step 2: Gemini API Key (1 Minute — Free)
1. [aistudio.google.com/apikey](https://aistudio.google.com/apikey) par jaakar free **Gemini API Key** generate karo.

## Step 3: Render.com Free 24/7 Deploy (No Card)
1. Is folder ki saari files apne ek **Private GitHub Repo** me upload karo.
2. [render.com](https://render.com) par **New + → Web Service** select karo aur apna GitHub repo connect karo.
3. Settings:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `python bot.py`
   - **Instance Type:** Free
4. **Environment Variables** me add karo:
   - `BOT_TOKEN` — `@BotFather` se mila token
   - `GEMINI_API_KEY` — AI Studio key
   - `SUPABASE_URL` — Supabase Project URL
   - `SUPABASE_KEY` — Supabase key
   - `GROUP_CHAT_ID` — Apne Telegram Supergroup ka ID (optional; `@AuraIngthBot` ko group me **Admin** banana zaroori hai)
   - `ADMIN_IDS` — Apna Telegram User ID (`@userinfobot` se mil jayega)
   - `WEBHOOK_URL` — Deploy start hone ke baad Render aapko URL dega (e.g. `https://aura-ingth-bot.onrender.com`), usko yahan paste karke **Save Changes** dabao.

## Step 4: Telegram Group Setup
1. `@BotFather` → **Bot Settings → Group Privacy → Turn OFF**.
2. `@AuraIngthBot` ko apne Telegram Supergroup me add karke **Admin** banao (**Delete Messages** permission ON).
3. Test karo: DM me `/start`, `/coach`, `/credits`, aur group me `/powerhour`!

## Local / Termux Quick Test (Optional)
```bash
pip install -r requirements.txt
cp .env.example .env
# .env me sirf BOT_TOKEN aur GEMINI_API_KEY daalo (WEBHOOK_URL aur SUPABASE_URL khali chhodo)
python bot.py
```

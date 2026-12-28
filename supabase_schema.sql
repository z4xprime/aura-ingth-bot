-- Run this once in Supabase -> SQL Editor -> New Query

CREATE TABLE IF NOT EXISTS public.users (
    user_id BIGINT PRIMARY KEY,
    username TEXT DEFAULT '',
    full_name TEXT DEFAULT 'Creator',
    niche TEXT,
    social_handle TEXT,
    credits INTEGER DEFAULT 0,
    total_supports INTEGER DEFAULT 0,
    total_drops INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.videos (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    username TEXT DEFAULT 'creator',
    niche TEXT NOT NULL,
    url TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.proofs (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    image_hash TEXT UNIQUE NOT NULL,
    verdict TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_videos_niche ON public.videos (niche, id DESC);
CREATE INDEX IF NOT EXISTS idx_users_supports ON public.users (total_supports DESC);

-- ============================================================
-- Karaoke Shorts Bot — Supabase Schema
-- Supabase Dashboard > SQL Editor mein ye poora file run karo
-- ============================================================

-- Jobs table: har video ka kaam (draft -> pending -> processing -> done/error)
create table if not exists jobs (
  id bigint generated always as identity primary key,
  chat_id bigint not null,
  user_id bigint not null,
  command text not null check (command in ('karaoke', 'shorts')),
  primary_file_id text,            -- upload ke liye (file_id); NULL agar link job ho
  source_url text,                 -- link ke liye (yt-dlp download); NULL agar file job ho
  primary_name text,
  secondary_file_id text,          -- face-cam video (split/pip/side layouts ke liye)
  options jsonb not null default '{}'::jsonb,
  status text not null default 'draft'
    check (status in ('draft', 'pending', 'processing', 'done', 'error', 'cancelled')),
  error text,
  result text,
  claimed_at timestamptz,
  progress integer not null default 0,   -- live percentage 0-100 (worker update karta hai)
  progress_step text,                    -- human step, e.g. "Transcription done"
  status_message_id bigint,              -- status card ka message (worker isi ko edit karta hai)
  status_chat_id bigint,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists jobs_status_idx on jobs (status, created_at);
create index if not exists jobs_user_idx on jobs (user_id, created_at desc);

-- User state: /facecam se save kiya hua face-cam file
create table if not exists user_state (
  user_id bigint primary key,
  kind text not null default 'facecam',
  file_id text not null,
  created_at timestamptz not null default now()
);

-- RLS on: koi public access nahi — sirf service_role key (server-side) chalta hai
alter table jobs enable row level security;
alter table user_state enable row level security;

-- Atomic job claim: ek worker hi job ko "processing" mein le sake
-- (stale processing jobs 45 min baad wapas pending ho jate hain)
create or replace function claim_job() returns setof jobs
language sql as $$
  update jobs
     set status = 'processing',
         claimed_at = now(),
         updated_at = now()
   where id = (
     select id from jobs
      where status = 'pending'
         or (status = 'processing' and claimed_at < now() - interval '45 minutes')
      order by case when status = 'pending' then 0 else 1 end,
               created_at
      limit 1
   )
  returning *;
$$;

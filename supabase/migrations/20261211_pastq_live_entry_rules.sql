-- Live tests: one entry per phone and per account, and an optional "let late joiners in freely" setting.
-- Additive and safe to run while tests are running. Apply this BEFORE deploying the matching pastq-live function.
alter table public.pastq_live_sessions add column if not exists late_join_free boolean not null default false;
alter table public.pastq_live_players  add column if not exists account_id uuid;

-- Two joins at the same instant from one phone or account: the database lets only one through.
-- (checked beforehand: no session has two players with the same device_hash)
create unique index if not exists pastq_live_players_session_device_uq
  on public.pastq_live_players (session_id, device_hash) where device_hash is not null;
create unique index if not exists pastq_live_players_session_account_uq
  on public.pastq_live_players (session_id, account_id) where account_id is not null;

-- One-time password reset codes issued by the main admin. Only a hash of the code is kept.
create table if not exists public.pastq_reset_codes (
  id uuid primary key default gen_random_uuid(),
  account_id uuid not null references public.pastq_accounts(id) on delete cascade,
  code_hash text not null,
  expires_at timestamptz not null,
  attempts int not null default 0,
  created_at timestamptz not null default now()
);
create index if not exists pastq_reset_codes_account_idx on public.pastq_reset_codes(account_id);
alter table public.pastq_reset_codes enable row level security; -- no policies: only the service role (edge functions) can read it

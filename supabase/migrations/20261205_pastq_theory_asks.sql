-- Rate limiting for on-demand answer drafting (pastq-theory action "answer"): one row per request, keyed by a hash of the IP.
create table if not exists public.pastq_theory_asks (
  id bigint generated always as identity primary key,
  who text not null,
  at timestamptz not null default now()
);
create index if not exists pastq_theory_asks_who_at on public.pastq_theory_asks (who, at desc);
alter table public.pastq_theory_asks enable row level security;   -- no policies: only the service role (the function) can use it

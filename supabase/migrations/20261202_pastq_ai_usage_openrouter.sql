-- OpenRouter fallback for pastq-theory: separate daily counters so the paid fallback has its own spend cap.
alter table public.pastq_ai_usage add column if not exists or_calls integer not null default 0;
alter table public.pastq_ai_usage add column if not exists or_cost_usd numeric(10,4) not null default 0;

-- Already applied directly to the database on 2026-12-02 (migration name: pastq_ai_checks_allow_option_e).
-- Kept here so the repo matches the database. Five-option questions can have answer e; the check used to allow only a-d,
-- which made every verify-bank run fail on those questions.
alter table public.pastq_ai_checks drop constraint if exists pastq_ai_checks_ai_answer_check;
alter table public.pastq_ai_checks add constraint pastq_ai_checks_ai_answer_check check (ai_answer in ('a','b','c','d','e'));

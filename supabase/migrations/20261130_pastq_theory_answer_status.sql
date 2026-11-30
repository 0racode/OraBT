-- Where a theory model answer came from, so students can tell a checked answer from an AI draft.
--   ''          no answer yet
--   'ai_draft'  drafted by AI, not yet reviewed
--   'confirmed' reviewed and approved by the admin or a teacher (or supplied by the source)
alter table public.pastq_theory
  add column if not exists answer_status text not null default '';
do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'pastq_theory_answer_status_check') then
    alter table public.pastq_theory
      add constraint pastq_theory_answer_status_check check (answer_status in ('', 'ai_draft', 'confirmed'));
  end if;
end $$;

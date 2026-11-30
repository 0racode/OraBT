-- Theory and practical past questions: a practice-only section, separate from the objective bank and from CBT.
-- Students work the question on paper, then reveal the answer in the app. Nothing is marked or scored.
-- Same access rule as pastq_questions: public past-paper content is readable by everyone; only the service role writes.

create table if not exists public.pastq_theory (
  id text primary key,                                   -- e.g. 'myschool-biology-12345' (source + subject + source id)
  subject text not null check (char_length(subject) between 1 and 80),
  exam_type text not null default '' check (char_length(exam_type) <= 30),   -- wassce, neco, utme, post-utme, ...
  year text not null default '' check (char_length(year) <= 10),
  kind text not null default 'theory' check (kind in ('theory', 'practical')),
  number text not null default '' check (char_length(number) <= 20),         -- question number on the paper, e.g. '3'
  question text not null check (char_length(question) >= 1),                  -- main stem / shared passage
  -- Sub-questions in order: [{"label":"a","text":"...","marks":4,"answer":"..."}]. Empty when the question has no parts.
  parts jsonb not null default '[]'::jsonb check (jsonb_typeof(parts) = 'array'),
  answer text not null default '',                                            -- model answer for the whole question
  image text not null default '',                                             -- picture URL(s), newline separated
  source text not null default '',                                            -- credit, e.g. 'myschool.ng'
  source_url text not null default '',
  review_status text not null default 'unchecked',
  created_at timestamptz not null default now()
);

create index if not exists pastq_theory_browse on public.pastq_theory (subject, exam_type, year);
create index if not exists pastq_theory_kind on public.pastq_theory (kind, subject);

alter table public.pastq_theory enable row level security;

-- Read-only for phones and browsers. No insert/update/delete policy exists, so only the service role can change rows.
revoke all on table public.pastq_theory from anon, authenticated;
grant select on table public.pastq_theory to anon, authenticated;

drop policy if exists "pastq theory is readable by everyone" on public.pastq_theory;
create policy "pastq theory is readable by everyone"
  on public.pastq_theory for select
  to anon, authenticated
  using (true);

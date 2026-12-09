-- Topic-by-topic study: every objective and theory/practical question can carry a syllabus topic.
--
--  * pastq_topics        the topic list per subject, in syllabus order, plus the keyword rule that puts a question under it
--  * pastq_questions.topic / pastq_theory.topic   the topic of each question (null = the subject has no topic list yet)
--  * pastq_assign_topics fills `topic` from the rules (service role only). The first rule that matches wins, so rules
--                        are ordered from specific to general; a question that matches none gets 'Other'.
--  * pastq_set_topics    lets a person or a later AI pass correct single questions (service role only)
--
-- The rules themselves live in tools/topics.py (they are generated into 20261206_pastq_topics_rules.sql).
-- Adding a nullable column is safe for every existing client: they all ignore fields they do not know.

alter table public.pastq_questions add column if not exists topic text;
alter table public.pastq_theory    add column if not exists topic text;
create index if not exists pastq_questions_subject_topic_idx on public.pastq_questions (subject, topic);
create index if not exists pastq_theory_subject_topic_idx    on public.pastq_theory (subject, topic);

create table if not exists public.pastq_topics (
  subject text not null,
  topic   text not null,
  sort    integer not null,
  pattern text not null,           -- Postgres regular expression, matched case-insensitively against the question text
  primary key (subject, topic)
);
alter table public.pastq_topics enable row level security;
drop policy if exists pastq_topics_read on public.pastq_topics;
create policy pastq_topics_read on public.pastq_topics for select to anon, authenticated using (true);
grant select on public.pastq_topics to anon, authenticated;

-- p_all = false: only questions that have no topic yet. p_all = true: redo every question (use after the rules change).
-- p_subject: limit the run to one subject (keeps a run short).
create or replace function public.pastq_assign_topics(p_all boolean default false, p_subject text default null)
returns jsonb
language plpgsql
security definer
set search_path to 'public'
as $$
declare a int := 0; b int := 0;
begin
  with m as (
    select q.id,
           coalesce((select t.topic from public.pastq_topics t
                      where t.subject = q.subject
                        and (coalesce(q.section, '') || ' ' || coalesce(q.question, '')) ~* t.pattern
                      order by t.sort limit 1), 'Other') as topic
      from public.pastq_questions q
     where q.subject in (select subject from public.pastq_topics)
       and (p_subject is null or q.subject = p_subject)
       and (p_all or q.topic is null)
  )
  update public.pastq_questions q set topic = m.topic from m where m.id = q.id and q.topic is distinct from m.topic;
  get diagnostics a = row_count;

  with m as (
    select r.id,
           coalesce((select t.topic from public.pastq_topics t
                      where t.subject = r.subject
                        and (coalesce(r.question, '') || ' ' ||
                             coalesce(case when jsonb_typeof(r.parts::jsonb) = 'array'
                                           then (select string_agg(coalesce(x->>'text', x #>> '{}'), ' ') from jsonb_array_elements(r.parts::jsonb) x) end, '')
                            ) ~* t.pattern
                      order by t.sort limit 1), 'Other') as topic
      from public.pastq_theory r
     where r.subject in (select subject from public.pastq_topics)
       and (p_subject is null or r.subject = p_subject)
       and (p_all or r.topic is null)
  )
  update public.pastq_theory r set topic = m.topic from m where m.id = r.id and r.topic is distinct from m.topic;
  get diagnostics b = row_count;

  return jsonb_build_object('objective', a, 'theory', b);
end;
$$;
revoke all on function public.pastq_assign_topics(boolean, text) from public, anon, authenticated;
grant execute on function public.pastq_assign_topics(boolean, text) to service_role;

-- items: [{"table":"questions"|"theory","id":"...","topic":"..."}]. Only topics that exist for that subject are accepted.
create or replace function public.pastq_set_topics(items jsonb)
returns integer
language plpgsql
security definer
set search_path to 'public'
as $$
declare a int := 0; b int := 0;
begin
  with u as (
    update public.pastq_questions q set topic = r.topic
      from jsonb_to_recordset(items) as r("table" text, id text, topic text)
     where r."table" = 'questions' and q.id = r.id
       and (r.topic = 'Other' or exists (select 1 from public.pastq_topics t where t.subject = q.subject and t.topic = r.topic))
    returning 1)
  select count(*) into a from u;
  with u as (
    update public.pastq_theory q set topic = r.topic
      from jsonb_to_recordset(items) as r("table" text, id text, topic text)
     where r."table" = 'theory' and q.id = r.id
       and (r.topic = 'Other' or exists (select 1 from public.pastq_topics t where t.subject = q.subject and t.topic = r.topic))
    returning 1)
  select count(*) into b from u;
  return a + b;
end;
$$;
revoke all on function public.pastq_set_topics(jsonb) from public, anon, authenticated;
grant execute on function public.pastq_set_topics(jsonb) to service_role;

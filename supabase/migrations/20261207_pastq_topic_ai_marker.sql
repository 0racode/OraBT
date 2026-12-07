-- topic_ai marks rows whose topic was chosen by the AI pass (tools/ai_topics.py reading the question). It lets the AI pass resume
-- where it stopped, and stops the keyword rules (pastq_assign_topics) from overwriting AI results, even with p_all = true.
alter table public.pastq_questions add column if not exists topic_ai boolean not null default false;
alter table public.pastq_theory    add column if not exists topic_ai boolean not null default false;
update public.pastq_questions set topic_ai = true where subject = 'Biology' and topic is not null;
update public.pastq_theory    set topic_ai = true where subject = 'Biology' and topic is not null;

create or replace function public.pastq_set_topics(items jsonb) returns integer
language plpgsql security definer set search_path to 'public' as $$
declare a int := 0; b int := 0;
begin
  with u as (
    update public.pastq_questions q set topic = r.topic, topic_ai = true
      from jsonb_to_recordset(items) as r("table" text, id text, topic text)
     where r."table" = 'questions' and q.id = r.id
       and (r.topic = 'Other' or exists (select 1 from public.pastq_topics t where t.subject = q.subject and t.topic = r.topic))
    returning 1)
  select count(*) into a from u;
  with u as (
    update public.pastq_theory q set topic = r.topic, topic_ai = true
      from jsonb_to_recordset(items) as r("table" text, id text, topic text)
     where r."table" = 'theory' and q.id = r.id
       and (r.topic = 'Other' or exists (select 1 from public.pastq_topics t where t.subject = q.subject and t.topic = r.topic))
    returning 1)
  select count(*) into b from u;
  return a + b;
end;
$$;

create or replace function public.pastq_assign_topics(p_all boolean default false, p_subject text default null) returns jsonb
language plpgsql security definer set search_path to 'public' as $$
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
       and not q.topic_ai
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
       and not r.topic_ai
  )
  update public.pastq_theory r set topic = m.topic from m where m.id = r.id and r.topic is distinct from m.topic;
  get diagnostics b = row_count;

  return jsonb_build_object('objective', a, 'theory', b);
end;
$$;

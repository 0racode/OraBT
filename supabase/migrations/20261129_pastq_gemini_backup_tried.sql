-- Backup Gemini models (separate free quota) only CONFIRM keys; remember what they looked at so nothing is asked twice.
create table if not exists public.pastq_gemalt_tried (
  question_id text primary key,
  tried_at timestamptz not null default now()
);
alter table public.pastq_gemalt_tried enable row level security;
revoke all on table public.pastq_gemalt_tried from anon, authenticated;

create or replace function public.pastq_unchecked_gemalt(lim integer)
returns table(id text, subject text, question text, a text, b text, c text, d text, e text, section text, image text)
language sql
stable
security definer
set search_path to 'public'
as $function$
  select q.id, q.subject, q.question, q.a, q.b, q.c, q.d, q.e, q.section, q.image
  from public.pastq_questions q
  where q.review_status = 'unchecked'
    and not exists (select 1 from public.pastq_gemalt_tried t where t.question_id = q.id)
  order by q.id
  limit least(greatest(lim, 1), 50)
$function$;
revoke all on function public.pastq_unchecked_gemalt(integer) from public, anon, authenticated;
grant execute on function public.pastq_unchecked_gemalt(integer) to service_role;

-- The GitHub Models idea did not work (service retired); remove its leftovers.
drop function if exists public.pastq_unchecked_openai(integer);
drop table if exists public.pastq_openai_tried;

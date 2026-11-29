-- Third AI (GitHub Models): remembers which questions it already looked at, and picks text-only unchecked ones.
create table if not exists public.pastq_openai_tried (
  question_id text primary key,
  tried_at timestamptz not null default now()
);
alter table public.pastq_openai_tried enable row level security;
revoke all on table public.pastq_openai_tried from anon, authenticated;

create or replace function public.pastq_unchecked_openai(lim integer)
returns table(id text, subject text, question text, a text, b text, c text, d text, e text, section text, image text)
language sql
stable
security definer
set search_path to 'public'
as $function$
  select q.id, q.subject, q.question, q.a, q.b, q.c, q.d, q.e, q.section, q.image
  from public.pastq_questions q
  where q.review_status = 'unchecked'
    and coalesce(trim(q.image), '') = ''
    and not exists (select 1 from public.pastq_openai_tried t where t.question_id = q.id)
  order by q.id
  limit least(greatest(lim, 1), 50)
$function$;
revoke all on function public.pastq_unchecked_openai(integer) from public, anon, authenticated;
grant execute on function public.pastq_unchecked_openai(integer) to service_role;

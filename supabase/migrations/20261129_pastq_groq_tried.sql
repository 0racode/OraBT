-- Remember which questions the second AI (Groq) already looked at, so it never re-asks the same ones.
create table if not exists public.pastq_groq_tried (
  question_id text primary key,
  tried_at timestamptz not null default now()
);
alter table public.pastq_groq_tried enable row level security;
revoke all on table public.pastq_groq_tried from anon, authenticated;

create or replace function public.pastq_unchecked_text(lim integer)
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
    and not exists (select 1 from public.pastq_ai_checks c where c.question_id = q.id and c.model like 'groq/%')
    and not exists (select 1 from public.pastq_groq_tried t where t.question_id = q.id)
  order by q.id
  limit least(greatest(lim, 1), 50)
$function$;

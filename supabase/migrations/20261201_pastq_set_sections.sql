-- Fills in the instruction/passage (section) of questions that have none. Used by the pastq-import function (mode "sections").
-- Never overwrites a section that is already there. Callable by the service role only, like pastq_set_images.
create or replace function public.pastq_set_sections(items jsonb)
returns integer
language sql
security definer
set search_path to 'public'
as $$
  with u as (
    update public.pastq_questions q
       set section = r.section
      from jsonb_to_recordset(items) as r(id text, section text)
     where q.id = r.id and coalesce(r.section, '') <> '' and coalesce(q.section, '') = ''
    returning 1)
  select count(*)::int from u;
$$;
revoke all on function public.pastq_set_sections(jsonb) from public, anon, authenticated;
grant execute on function public.pastq_set_sections(jsonb) to service_role;

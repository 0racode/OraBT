-- Automatic drafting of theory and practical answers.
-- A pg_cron job asks the pastq-theory function for a few AI drafts every 10 minutes, so the review queue fills by itself.
-- Drafts are stored as "ai_draft" / unchecked exactly as when the admin presses the button; only the main admin can
-- confirm or discard them. The job's token can call the "draft" and "status" actions only.
insert into public.pastq_jobs (name, token, state, note)
select 'theory-draft',
       replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', ''),
       'idle',
       'Drafts AI answers for theory and practical questions'
where not exists (select 1 from public.pastq_jobs where name = 'theory-draft');

select cron.schedule(
  'pastq-theory-draft',
  '*/10 * * * *',
  $cron$
  select net.http_post(
    url := 'https://wyzswbklytklzbcmihsh.supabase.co/functions/v1/pastq-theory',
    headers := jsonb_build_object(
      'Content-Type', 'application/json',
      'x-job-token', (select token from public.pastq_jobs where name = 'theory-draft')),
    body := '{"action":"draft","limit":5}'::jsonb,
    timeout_milliseconds := 140000
  )
  where exists (select 1 from public.pastq_theory where answer = '' and image = '');
  $cron$
);

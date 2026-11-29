-- Teachers: an ordinary PastQ account can ask to become a teacher; the main admin approves or rejects.
-- A teacher runs live tests with their own account (not the shared admin password) and only ever sees their own tests.
-- Everything here is reached through the edge functions (service role). The tables have RLS on and no policies,
-- exactly like the other pastq_* tables, so phones can never read or change them directly.

-- 1. Role on the account. Only the two functions below ever change it; the app cannot.
alter table public.pastq_accounts
  add column if not exists role text not null default 'student';

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'pastq_accounts_role_check') then
    alter table public.pastq_accounts
      add constraint pastq_accounts_role_check check (role in ('student', 'teacher'));
  end if;
end $$;

-- 2. Requests.
create table if not exists public.pastq_teacher_requests (
  id uuid primary key default gen_random_uuid(),
  account_id uuid not null references public.pastq_accounts(id) on delete cascade,
  org_name text not null check (char_length(org_name) between 2 and 120),
  phone text not null default '' check (char_length(phone) <= 30),
  reason text not null default '' check (char_length(reason) <= 600),
  status text not null default 'pending' check (status in ('pending', 'approved', 'rejected', 'revoked')),
  decision_note text not null default '' check (char_length(decision_note) <= 300),
  decided_at timestamptz,
  created_at timestamptz not null default now()
);

-- One open request per account.
create unique index if not exists pastq_teacher_requests_one_pending
  on public.pastq_teacher_requests (account_id) where status = 'pending';
create index if not exists pastq_teacher_requests_account
  on public.pastq_teacher_requests (account_id, created_at desc);
create index if not exists pastq_teacher_requests_status
  on public.pastq_teacher_requests (status, created_at);

alter table public.pastq_teacher_requests enable row level security;
revoke all on table public.pastq_teacher_requests from anon, authenticated;

-- 3. Who an admin token belongs to. Null = the main admin (every token that exists today), so nothing changes for you.
alter table public.pastq_admin_tokens
  add column if not exists account_id uuid references public.pastq_accounts(id) on delete cascade;

-- 4. Who owns a live test. Null = the main admin (every test that exists today).
alter table public.pastq_live_sessions
  add column if not exists owner_id uuid references public.pastq_accounts(id) on delete cascade;
create index if not exists pastq_live_sessions_owner on public.pastq_live_sessions (owner_id, created_at desc);

-- 5. Decisions happen in one place, atomically, and only the edge function (service role) can call them.
create or replace function public.pastq_decide_teacher_request(req_id uuid, approve boolean, note text default '')
returns text
language plpgsql
security definer
set search_path = public
as $$
declare
  r public.pastq_teacher_requests;
begin
  select * into r from public.pastq_teacher_requests where id = req_id for update;
  if not found then return 'not_found'; end if;
  if r.status <> 'pending' then return 'already_decided'; end if;

  update public.pastq_teacher_requests
     set status = case when approve then 'approved' else 'rejected' end,
         decision_note = left(coalesce(note, ''), 300),
         decided_at = now()
   where id = req_id;

  if approve then
    update public.pastq_accounts set role = 'teacher' where id = r.account_id;
  end if;
  return case when approve then 'approved' else 'rejected' end;
end $$;

create or replace function public.pastq_revoke_teacher(acct uuid, note text default '')
returns text
language plpgsql
security definer
set search_path = public
as $$
begin
  update public.pastq_accounts set role = 'student' where id = acct and role = 'teacher';
  if not found then return 'not_teacher'; end if;

  update public.pastq_teacher_requests
     set status = 'revoked', decision_note = left(coalesce(note, ''), 300), decided_at = now()
   where account_id = acct and status = 'approved';

  -- Their admin sign-ins stop working straight away.
  delete from public.pastq_admin_tokens where account_id = acct;
  return 'revoked';
end $$;

revoke all on function public.pastq_decide_teacher_request(uuid, boolean, text) from public, anon, authenticated;
revoke all on function public.pastq_revoke_teacher(uuid, text) from public, anon, authenticated;
grant execute on function public.pastq_decide_teacher_request(uuid, boolean, text) to service_role;
grant execute on function public.pastq_revoke_teacher(uuid, text) to service_role;

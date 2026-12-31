-- Phase 5: Shared pitches with accepted connections and abuse reporting.
-- Additive migration. Apply once after phase3.sql, phase4.sql, and phase4_contact_binding.sql.
-- No existing data is modified or deleted.
begin;

-- 1. Pitches explicitly shared by a Founder with a specific accepted connection.
create table if not exists public.fl_shared_pitches (
 connection_id uuid primary key references public.fl_connections(id) on delete cascade,
 founder_id uuid not null references public.fl_profiles(id) on delete cascade,
 investor_id uuid not null references public.fl_profiles(id) on delete cascade,
 title text not null default 'Shared Pitch' check (length(trim(title)) between 1 and 160),
 content text not null check (length(trim(content)) between 1 and 30000),
 shared_at timestamptz not null default now(),
 check (founder_id <> investor_id)
);

create index if not exists fl_shared_pitches_investor_idx on public.fl_shared_pitches(investor_id);

alter table public.fl_shared_pitches enable row level security;
revoke all on public.fl_shared_pitches from public, anon, authenticated;
grant select, insert, update, delete on public.fl_shared_pitches to authenticated;

create policy shared_pitches_nonanonymous on public.fl_shared_pitches as restrictive for all to authenticated
 using (not coalesce((select auth.jwt()->>'is_anonymous')::boolean, false)
 and coalesce((select auth.jwt()->'app_metadata'->>'founderlink_admin'), 'false') <> 'true')
 with check (not coalesce((select auth.jwt()->>'is_anonymous')::boolean, false)
 and coalesce((select auth.jwt()->'app_metadata'->>'founderlink_admin'), 'false') <> 'true');

create policy shared_pitches_read on public.fl_shared_pitches for select to authenticated
 using (
  founder_id = (select auth.uid())
  or (
   investor_id = (select auth.uid())
   and exists (
    select 1 from public.fl_connections c
    join public.fl_profiles f on f.id = c.founder_id and f.status = 'approved'
    join public.fl_profiles i on i.id = c.investor_id and i.status = 'approved'
    where c.id = connection_id
      and c.status = 'accepted'
      and c.founder_id = founder_id
      and c.investor_id = investor_id
   )
  )
 );

create policy shared_pitches_write on public.fl_shared_pitches for insert to authenticated
 with check (
  founder_id = (select auth.uid())
  and exists (
   select 1 from public.fl_connections c
   join public.fl_profiles f on f.id = c.founder_id and f.role = 'Founder' and f.status = 'approved'
   join public.fl_profiles i on i.id = c.investor_id and i.role = 'Investor' and i.status = 'approved'
   where c.id = connection_id
     and c.status = 'accepted'
     and c.founder_id = (select auth.uid())
     and c.investor_id = investor_id
  )
 );

create policy shared_pitches_update on public.fl_shared_pitches for update to authenticated
 using (founder_id = (select auth.uid()))
 with check (founder_id = (select auth.uid()));

create policy shared_pitches_delete on public.fl_shared_pitches for delete to authenticated
 using (founder_id = (select auth.uid()));

-- 2. Abuse / content reporting for member safety and admin moderation.
create table if not exists public.fl_reports (
 id uuid primary key default gen_random_uuid(),
 reporter_id uuid not null references auth.users(id) on delete cascade,
 target_id uuid not null references public.fl_profiles(id) on delete cascade,
 reason text not null check (reason in ('spam', 'misleading_info', 'harassment', 'inappropriate_content', 'other')),
 details text not null default '' check (length(details) <= 1000),
 status text not null default 'open' check (status in ('open', 'reviewed', 'dismissed')),
 resolution_note text not null default '' check (length(resolution_note) <= 500),
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(),
 check (reporter_id <> target_id)
);

create index if not exists fl_reports_status_idx on public.fl_reports(status);
create index if not exists fl_reports_target_idx on public.fl_reports(target_id);

alter table public.fl_reports enable row level security;
revoke all on public.fl_reports from public, anon, authenticated;
grant select, insert on public.fl_reports to authenticated;
grant update(status, resolution_note, updated_at) on public.fl_reports to authenticated;

create policy reports_nonanonymous on public.fl_reports as restrictive for all to authenticated
 using (not coalesce((select auth.jwt()->>'is_anonymous')::boolean, false))
 with check (not coalesce((select auth.jwt()->>'is_anonymous')::boolean, false));

create policy reports_read on public.fl_reports for select to authenticated
 using (
  reporter_id = (select auth.uid())
  or (select auth.jwt()->'app_metadata'->>'founderlink_admin') = 'true'
 );

create policy reports_insert on public.fl_reports for insert to authenticated
 with check (
  reporter_id = (select auth.uid())
  and status = 'open'
  and coalesce((select auth.jwt()->'app_metadata'->>'founderlink_admin'), 'false') <> 'true'
 );

create policy reports_moderate on public.fl_reports for update to authenticated
 using ((select auth.jwt()->'app_metadata'->>'founderlink_admin') = 'true')
 with check ((select auth.jwt()->'app_metadata'->>'founderlink_admin') = 'true');

commit;

-- Additive pilot completion. Existing account data and policies are retained.
begin;
create table public.fl_pitch_shares (
 connection_id uuid primary key references public.fl_connections(id) on delete cascade,
 brief text not null check (length(trim(brief)) between 1 and 5000),
 created_at timestamptz not null default now()
);
create table public.fl_reports (
 id uuid primary key default gen_random_uuid(),
 reporter_id uuid not null references public.fl_profiles(id) on delete cascade,
 target_id uuid not null references public.fl_profiles(id) on delete cascade,
 reason text not null check (reason in ('Spam','Misleading profile','Harassment','Other')),
 details text not null check (length(trim(details)) between 1 and 1000),
 status text not null default 'pending' check (status in ('pending','resolved','dismissed')),
 created_at timestamptz not null default now(),
 unique(reporter_id,target_id),
 check (reporter_id <> target_id)
);
create index fl_reports_target_idx on public.fl_reports(target_id);
alter table public.fl_pitch_shares enable row level security;
alter table public.fl_reports enable row level security;
revoke all on public.fl_pitch_shares, public.fl_reports from public, anon, authenticated;
grant select, delete on public.fl_pitch_shares to authenticated;
grant insert(connection_id,brief) on public.fl_pitch_shares to authenticated;
grant select on public.fl_reports to authenticated;
grant insert(reporter_id,target_id,reason,details) on public.fl_reports to authenticated;
grant update(status) on public.fl_reports to authenticated;

create policy shares_members on public.fl_pitch_shares as restrictive for all to authenticated
using (not coalesce((select auth.jwt()->>'is_anonymous')::boolean,false)
 and coalesce((select auth.jwt()->'app_metadata'->>'founderlink_admin'),'false') <> 'true')
with check (not coalesce((select auth.jwt()->>'is_anonymous')::boolean,false)
 and coalesce((select auth.jwt()->'app_metadata'->>'founderlink_admin'),'false') <> 'true');

create policy shares_read on public.fl_pitch_shares for select to authenticated using (
 exists (select 1 from public.fl_connections c where c.id=connection_id and
 (c.founder_id=(select auth.uid()) or
 (c.investor_id=(select auth.uid()) and c.status='accepted'
 and exists (select 1 from public.fl_profiles f where f.id=c.founder_id and f.status='approved')
 and exists (select 1 from public.fl_profiles i where i.id=c.investor_id and i.status='approved'))))
);
create policy shares_create on public.fl_pitch_shares for insert to authenticated with check (
 exists (select 1 from public.fl_connections c where c.id=connection_id
 and c.founder_id=(select auth.uid()) and c.status='accepted'
 and exists (select 1 from public.fl_profiles f where f.id=c.founder_id and f.status='approved')
 and exists (select 1 from public.fl_profiles i where i.id=c.investor_id and i.status='approved'))
);
create policy shares_delete on public.fl_pitch_shares for delete to authenticated using (
 exists (select 1 from public.fl_connections c where c.id=connection_id and c.founder_id=(select auth.uid()))
);

create policy reports_nonanonymous on public.fl_reports as restrictive for all to authenticated
using (not coalesce((select auth.jwt()->>'is_anonymous')::boolean,false))
with check (not coalesce((select auth.jwt()->>'is_anonymous')::boolean,false));
create policy reports_read on public.fl_reports for select to authenticated using (
 reporter_id=(select auth.uid()) or (select auth.jwt()->'app_metadata'->>'founderlink_admin')='true'
);
create policy reports_create on public.fl_reports for insert to authenticated with check (
 reporter_id=(select auth.uid()) and status='pending'
 and coalesce((select auth.jwt()->'app_metadata'->>'founderlink_admin'),'false') <> 'true'
 and (exists (select 1 from public.fl_profiles p where p.id=target_id and p.status='approved')
 or exists (select 1 from public.fl_connections c where
 (c.founder_id=(select auth.uid()) and c.investor_id=target_id) or
 (c.investor_id=(select auth.uid()) and c.founder_id=target_id)))
);
create policy reports_resolve on public.fl_reports for update to authenticated using (
 status='pending' and (select auth.jwt()->'app_metadata'->>'founderlink_admin')='true'
) with check (
 status in ('resolved','dismissed') and (select auth.jwt()->'app_metadata'->>'founderlink_admin')='true'
);
commit;

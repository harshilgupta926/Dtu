-- Run once in a new FounderLink project. No demo records are inserted.
begin;
create table public.fl_profiles (
 id uuid primary key references auth.users(id) on delete cascade,
 role text not null check (role in ('Founder','Investor')),
 name text not null check (length(trim(name)) between 1 and 120),
 sector text not null check (length(trim(sector)) between 1 and 100),
 location text not null check (length(trim(location)) between 1 and 120),
 stage text not null check (stage in ('Seed','Early','Growth')),
 amount numeric not null check (amount > 0 and amount <= 1000000),
 description text not null check (length(trim(description)) between 1 and 2000),
 revision uuid not null default gen_random_uuid(),
 status text not null default 'pending' check (status in ('pending','approved','rejected'))
);
create table public.fl_pitches (
 user_id uuid primary key references auth.users(id) on delete cascade,
 source text not null check (length(source) <= 20000),
 draft text not null check (length(trim(draft)) between 1 and 30000),
 updated_at timestamptz not null default now()
);
create table public.fl_shortlists (
 user_id uuid references auth.users(id) on delete cascade,
 target_id uuid references public.fl_profiles(id) on delete cascade,
 primary key(user_id,target_id), check(user_id <> target_id)
);
alter table public.fl_profiles enable row level security;
alter table public.fl_pitches enable row level security;
alter table public.fl_shortlists enable row level security;
revoke all on public.fl_profiles, public.fl_pitches, public.fl_shortlists from anon, authenticated;
grant select, insert, update on public.fl_profiles to authenticated;
grant select, insert, update, delete on public.fl_pitches, public.fl_shortlists to authenticated;
create index fl_shortlists_target on public.fl_shortlists(target_id);
create policy profiles_nonanonymous on public.fl_profiles as restrictive for all to authenticated
 using (not coalesce((select auth.jwt()->>'is_anonymous')::boolean, false))
 with check (not coalesce((select auth.jwt()->>'is_anonymous')::boolean, false));
create policy pitches_nonanonymous on public.fl_pitches as restrictive for all to authenticated
 using (not coalesce((select auth.jwt()->>'is_anonymous')::boolean, false))
 with check (not coalesce((select auth.jwt()->>'is_anonymous')::boolean, false));
create policy shortlists_nonanonymous on public.fl_shortlists as restrictive for all to authenticated
 using (not coalesce((select auth.jwt()->>'is_anonymous')::boolean, false))
 with check (not coalesce((select auth.jwt()->>'is_anonymous')::boolean, false));
create policy profiles_read on public.fl_profiles for select to authenticated using (
  status = 'approved' or id = (select auth.uid()) or
  (select auth.jwt()->'app_metadata'->>'founderlink_admin') = 'true'
);
create policy profiles_insert on public.fl_profiles for insert to authenticated with check (
 id = (select auth.uid()) and status = 'pending'
);
create policy profiles_edit on public.fl_profiles for update to authenticated
using (id = (select auth.uid()) or (select auth.jwt()->'app_metadata'->>'founderlink_admin') = 'true')
with check (id = (select auth.uid()) or (select auth.jwt()->'app_metadata'->>'founderlink_admin') = 'true');
-- Invoker trigger: members cannot approve themselves or change roles/IDs.
create function public.fl_profile_guard() returns trigger language plpgsql security invoker set search_path = '' as $$
begin
 if new.id <> old.id or new.role <> old.role then
   raise exception 'Profile identity and role are immutable';
 end if;
 if new.revision <> old.revision then raise exception 'Revision is managed by database'; end if;
 if (select auth.jwt()->'app_metadata'->>'founderlink_admin') = 'true' then
   if (new.name,new.sector,new.location,new.stage,new.amount,new.description) is distinct from
      (old.name,old.sector,old.location,old.stage,old.amount,old.description) then
     raise exception 'Administrators can review status only';
   end if;
 else
   if new.status <> old.status then raise exception 'Status is managed by reviewers'; end if;
   new.status := 'pending';
   new.revision := gen_random_uuid();
 end if;
 return new;
end $$;
revoke execute on function public.fl_profile_guard() from public, anon, authenticated;
create trigger fl_guard before update on public.fl_profiles for each row execute function public.fl_profile_guard();
create policy pitches_owner on public.fl_pitches for all to authenticated
 using (user_id = (select auth.uid()))
 with check (user_id = (select auth.uid()) AND exists (
  select 1 from public.fl_profiles p where p.id = (select auth.uid()) and p.role = 'Founder'));
create policy shortlist_read on public.fl_shortlists for select to authenticated using (user_id = (select auth.uid()));
create policy shortlist_insert on public.fl_shortlists for insert to authenticated with check (
 user_id = (select auth.uid()) and exists (
 select 1 from public.fl_profiles p cross join public.fl_profiles me
 where me.id = (select auth.uid()) and p.id = target_id and p.status = 'approved' and p.role <> me.role
 ));
create policy shortlist_delete on public.fl_shortlists for delete to authenticated using (user_id = (select auth.uid()));
commit;

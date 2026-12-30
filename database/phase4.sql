-- Apply once after phase3.sql. Existing account/profile data is retained.
begin;
alter table public.fl_profiles add column minimum_amount numeric not null default 0
 check (minimum_amount >= 0 and minimum_amount <= amount and (role = 'Investor' or minimum_amount = 0));

create or replace function public.fl_profile_guard() returns trigger language plpgsql security invoker set search_path = '' as $$
begin
 if new.id <> old.id or new.role <> old.role then raise exception 'Profile identity and role are immutable'; end if;
 if new.revision <> old.revision then raise exception 'Revision is managed by database'; end if;
 if (select auth.jwt()->'app_metadata'->>'founderlink_admin') = 'true' then
   if (new.name,new.sector,new.location,new.stage,new.amount,new.minimum_amount,new.description) is distinct from
      (old.name,old.sector,old.location,old.stage,old.amount,old.minimum_amount,old.description) then
     raise exception 'Administrators can review status only';
   end if;
 else
   if new.status <> old.status then raise exception 'Status is managed by reviewers'; end if;
   new.status := 'pending';
   new.revision := gen_random_uuid();
 end if;
 return new;
end $$;

create table public.fl_contacts (
 user_id uuid primary key references public.fl_profiles(id) on delete cascade,
 email text not null check (length(email) between 3 and 254 and email ~ '^[^[:space:]@]+@[^[:space:]@]+$')
);
create table public.fl_connections (
 id uuid primary key default gen_random_uuid(),
 founder_id uuid not null references public.fl_profiles(id) on delete cascade,
 investor_id uuid not null references public.fl_profiles(id) on delete cascade,
 requester_id uuid not null,
 status text not null default 'pending' check (status in ('pending','accepted','declined','withdrawn','revoked')),
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(),
 unique(founder_id, investor_id),
 check (founder_id <> investor_id and requester_id in (founder_id, investor_id))
);
create index fl_connections_investor_idx on public.fl_connections(investor_id);
alter table public.fl_connections enable row level security;
alter table public.fl_contacts enable row level security;
revoke all on public.fl_connections, public.fl_contacts from public, anon, authenticated;
grant select, insert on public.fl_connections to authenticated;
grant update(status) on public.fl_connections to authenticated;
grant select, insert, delete on public.fl_contacts to authenticated;
grant update(email) on public.fl_contacts to authenticated;

create policy connections_members on public.fl_connections as restrictive for all to authenticated
 using (not coalesce((select auth.jwt()->>'is_anonymous')::boolean,false)
 and coalesce((select auth.jwt()->'app_metadata'->>'founderlink_admin'),'false') <> 'true')
 with check (not coalesce((select auth.jwt()->>'is_anonymous')::boolean,false)
 and coalesce((select auth.jwt()->'app_metadata'->>'founderlink_admin'),'false') <> 'true');
create policy contacts_members on public.fl_contacts as restrictive for all to authenticated
 using (not coalesce((select auth.jwt()->>'is_anonymous')::boolean,false)
 and coalesce((select auth.jwt()->'app_metadata'->>'founderlink_admin'),'false') <> 'true')
 with check (not coalesce((select auth.jwt()->>'is_anonymous')::boolean,false)
 and coalesce((select auth.jwt()->'app_metadata'->>'founderlink_admin'),'false') <> 'true');
create policy connections_read on public.fl_connections for select to authenticated
 using ((select auth.uid()) in (founder_id, investor_id));
create policy connections_create on public.fl_connections for insert to authenticated
 with check ((select auth.uid()) = requester_id and status = 'pending');
create policy connections_change on public.fl_connections for update to authenticated
 using ((select auth.uid()) in (founder_id, investor_id))
 with check ((select auth.uid()) in (founder_id, investor_id));
create policy contacts_read on public.fl_contacts for select to authenticated
 using (user_id = (select auth.uid()) or exists (
 select 1 from public.fl_connections c
 join public.fl_profiles f on f.id = c.founder_id and f.status = 'approved'
 join public.fl_profiles i on i.id = c.investor_id and i.status = 'approved'
 where c.status = 'accepted' and
 ((c.founder_id = (select auth.uid()) and c.investor_id = user_id)
 or (c.investor_id = (select auth.uid()) and c.founder_id = user_id))
 ));
create policy contacts_create on public.fl_contacts for insert to authenticated with check (user_id = (select auth.uid()));
create policy contacts_change on public.fl_contacts for update to authenticated
 using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
create policy contacts_delete on public.fl_contacts for delete to authenticated using (user_id = (select auth.uid()));

-- The invoker guard applies even to direct REST writes. No privileged RPC.
create function public.fl_connection_guard() returns trigger language plpgsql security invoker set search_path = '' as $$
declare actor uuid := (select auth.uid());
begin
 if actor is null or actor not in (new.founder_id,new.investor_id) then raise exception 'Participants only'; end if;
 if tg_op = 'INSERT' then
   if new.requester_id <> actor or new.status <> 'pending' then raise exception 'Start with a pending request'; end if;
   new.created_at := now();
 else
   if (new.id,new.founder_id,new.investor_id,new.requester_id,new.created_at) is distinct from
      (old.id,old.founder_id,old.investor_id,old.requester_id,old.created_at) then raise exception 'Connection identity is immutable'; end if;
   if not ((old.status = 'pending' and
       ((actor <> old.requester_id and new.status in ('accepted','declined'))
        or (actor = old.requester_id and new.status = 'withdrawn')))
       or (old.status = 'accepted' and new.status = 'revoked')) then
     raise exception 'Invalid connection transition';
   end if;
 end if;
 if new.status in ('pending','accepted') then
   if not exists (select 1 from public.fl_profiles where id = new.founder_id and role = 'Founder' and status = 'approved')
     or not exists (select 1 from public.fl_profiles where id = new.investor_id and role = 'Investor' and status = 'approved')
     then raise exception 'Both profiles must be approved'; end if;
   if not exists (select 1 from public.fl_contacts where user_id = actor)
     then raise exception 'Enable contact sharing first'; end if;
 end if;
 new.updated_at := now();
 return new;
end $$;
revoke execute on function public.fl_connection_guard() from public, anon, authenticated;
create trigger fl_connection_guard before insert or update on public.fl_connections
 for each row execute function public.fl_connection_guard();
commit;

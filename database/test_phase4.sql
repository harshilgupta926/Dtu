-- Rollback-only integration checks. No persistent fake accounts or data.
begin;
insert into auth.users(id,email,email_confirmed_at,aud,role) values
 ('f4000000-0000-4000-8000-000000000001','phase4-founder@example.invalid',now(),'authenticated','authenticated'),
 ('f4000000-0000-4000-8000-000000000002','phase4-investor@example.invalid',now(),'authenticated','authenticated'),
 ('f4000000-0000-4000-8000-000000000003','phase4-outsider@example.invalid',now(),'authenticated','authenticated');
insert into public.fl_profiles(id,role,name,sector,location,stage,amount,description,status) values
 ('f4000000-0000-4000-8000-000000000001','Founder','Test founder','Agriculture','Jaipur','Seed',25,'Test','approved'),
 ('f4000000-0000-4000-8000-000000000002','Investor','Test investor','Agriculture','Remote','Seed',50,'Test','approved'),
 ('f4000000-0000-4000-8000-000000000003','Founder','Test outsider','Retail','Delhi','Early',15,'Test','approved');

do $$ begin
 if has_table_privilege('anon','public.fl_contacts','SELECT') or
    has_table_privilege('anon','public.fl_connections','SELECT') then raise exception 'Anonymous access granted'; end if;
end $$;

set local role authenticated;
select set_config('request.jwt.claims','{"sub":"f4000000-0000-4000-8000-000000000001","email":"phase4-founder@example.invalid","role":"authenticated","is_anonymous":false}',true);
do $$ begin
 begin
   insert into public.fl_contacts(user_id,email) values ('f4000000-0000-4000-8000-000000000001','spoof@example.invalid');
   raise exception 'Contact spoofing allowed';
 exception when insufficient_privilege then null;
 end;
end $$;
insert into public.fl_contacts(user_id,email) values ('f4000000-0000-4000-8000-000000000001','phase4-founder@example.invalid');
insert into public.fl_connections(id,founder_id,investor_id,requester_id)
 values ('f4000000-0000-4000-8000-000000000010','f4000000-0000-4000-8000-000000000001','f4000000-0000-4000-8000-000000000002','f4000000-0000-4000-8000-000000000001');
do $$ begin
 begin
   update public.fl_connections set status='accepted' where id='f4000000-0000-4000-8000-000000000010';
   raise exception 'Sender accepted their request';
 exception when raise_exception then
   if sqlerrm <> 'Invalid connection transition' then raise; end if;
 end;
end $$;

select set_config('request.jwt.claims','{"sub":"f4000000-0000-4000-8000-000000000002","email":"phase4-investor@example.invalid","role":"authenticated","is_anonymous":false}',true);
do $$ begin
 if exists (select 1 from public.fl_contacts where user_id='f4000000-0000-4000-8000-000000000001') then raise exception 'Pending contact exposed'; end if;
 begin
   update public.fl_connections set status='accepted' where id='f4000000-0000-4000-8000-000000000010';
   raise exception 'Accepted without contact consent';
 exception when raise_exception then
   if sqlerrm <> 'Enable contact sharing first' then raise; end if;
 end;
end $$;
insert into public.fl_contacts(user_id,email) values ('f4000000-0000-4000-8000-000000000002','phase4-investor@example.invalid');
update public.fl_connections set status='accepted' where id='f4000000-0000-4000-8000-000000000010';
do $$ begin
 if not exists (select 1 from public.fl_contacts where user_id='f4000000-0000-4000-8000-000000000001') then raise exception 'Mutual contact not unlocked'; end if;
end $$;

select set_config('request.jwt.claims','{"sub":"f4000000-0000-4000-8000-000000000003","email":"phase4-outsider@example.invalid","role":"authenticated","is_anonymous":false}',true);
do $$ begin
 if exists (select 1 from public.fl_connections where id='f4000000-0000-4000-8000-000000000010') or
 exists (select 1 from public.fl_contacts where user_id in ('f4000000-0000-4000-8000-000000000001','f4000000-0000-4000-8000-000000000002')) then raise exception 'Outsider sees private data'; end if;
 update public.fl_connections set status='revoked' where id='f4000000-0000-4000-8000-000000000010';
 if found then raise exception 'Outsider modified connection'; end if;
end $$;

select set_config('request.jwt.claims','{"sub":"f4000000-0000-4000-8000-000000000001","email":"phase4-founder@example.invalid","role":"authenticated","is_anonymous":false}',true);
do $$ begin
 if not exists (select 1 from public.fl_contacts where user_id='f4000000-0000-4000-8000-000000000002') then raise exception 'Investor contact not unlocked'; end if;
end $$;
-- Re-review hides both contact addresses even for an accepted connection.
update public.fl_profiles set description='Edited' where id='f4000000-0000-4000-8000-000000000001';
do $$ begin
 if exists (select 1 from public.fl_contacts where user_id='f4000000-0000-4000-8000-000000000002') then raise exception 'Pending profile can read contact'; end if;
end $$;
update public.fl_connections set status='revoked' where id='f4000000-0000-4000-8000-000000000010';
select set_config('request.jwt.claims','{"sub":"f4000000-0000-4000-8000-000000000002","email":"phase4-investor@example.invalid","role":"authenticated","is_anonymous":false}',true);
do $$ begin
 if exists (select 1 from public.fl_contacts where user_id='f4000000-0000-4000-8000-000000000001') then raise exception 'Revoked contact exposed'; end if;
 if not exists (select 1 from public.fl_connections where id='f4000000-0000-4000-8000-000000000010' and status='revoked') then raise exception 'Revocation failed'; end if;
end $$;
reset role;
select 'Phase 4 RLS checks passed' as result;
rollback;

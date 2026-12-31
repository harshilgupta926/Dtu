-- Rollback-only RLS regression checks. Run after phase5.sql.
begin;
insert into auth.users(id,email,email_confirmed_at,aud,role) values
 ('f5000000-0000-4000-8000-000000000001','phase5-founder@example.invalid',now(),'authenticated','authenticated'),
 ('f5000000-0000-4000-8000-000000000002','phase5-investor@example.invalid',now(),'authenticated','authenticated'),
 ('f5000000-0000-4000-8000-000000000003','phase5-outsider@example.invalid',now(),'authenticated','authenticated'),
 ('f5000000-0000-4000-8000-000000000004','phase5-admin@example.invalid',now(),'authenticated','authenticated');
insert into public.fl_profiles(id,role,name,sector,location,stage,amount,description,status) values
 ('f5000000-0000-4000-8000-000000000001','Founder','Test founder','Agriculture','Jaipur','Seed',25,'Test','approved'),
 ('f5000000-0000-4000-8000-000000000002','Investor','Test investor','Agriculture','Remote','Seed',50,'Test','approved'),
 ('f5000000-0000-4000-8000-000000000003','Founder','Test outsider','Retail','Delhi','Early',15,'Test','approved');

do $$ begin
 if has_table_privilege('anon','public.fl_pitch_shares','SELECT') or
    has_table_privilege('anon','public.fl_reports','SELECT') then raise exception 'Anonymous access granted'; end if;
end $$;

set local role authenticated;
select set_config('request.jwt.claims','{"sub":"f5000000-0000-4000-8000-000000000001","role":"authenticated","email":"phase5-founder@example.invalid","is_anonymous":false}',true);
insert into public.fl_contacts(user_id,email) values ('f5000000-0000-4000-8000-000000000001','phase5-founder@example.invalid');
insert into public.fl_connections(id,founder_id,investor_id,requester_id)
 values ('f5000000-0000-4000-8000-000000000010','f5000000-0000-4000-8000-000000000001','f5000000-0000-4000-8000-000000000002','f5000000-0000-4000-8000-000000000001');
do $$ begin
 begin
  insert into public.fl_pitch_shares(connection_id,brief) values ('f5000000-0000-4000-8000-000000000010','Private pitch');
  raise exception 'Pending share allowed';
 exception when insufficient_privilege then null;
 end;
end $$;
insert into public.fl_reports(reporter_id,target_id,reason,details)
 values ('f5000000-0000-4000-8000-000000000001','f5000000-0000-4000-8000-000000000002','Spam','Test details');
do $$ begin
 update public.fl_reports set status='resolved' where reporter_id='f5000000-0000-4000-8000-000000000001';
 if found then raise exception 'Reporter resolved own report'; end if;
end $$;

select set_config('request.jwt.claims','{"sub":"f5000000-0000-4000-8000-000000000002","role":"authenticated","email":"phase5-investor@example.invalid","is_anonymous":false}',true);
insert into public.fl_contacts(user_id,email) values ('f5000000-0000-4000-8000-000000000002','phase5-investor@example.invalid');
update public.fl_connections set status='accepted' where id='f5000000-0000-4000-8000-000000000010';
do $$ begin
 if exists(select 1 from public.fl_reports where target_id='f5000000-0000-4000-8000-000000000002') then raise exception 'Target sees report'; end if;
 begin
  insert into public.fl_pitch_shares(connection_id,brief) values ('f5000000-0000-4000-8000-000000000010','Spoof');
  raise exception 'Investor can share as founder';
 exception when insufficient_privilege then null;
 end;
end $$;

select set_config('request.jwt.claims','{"sub":"f5000000-0000-4000-8000-000000000001","role":"authenticated","email":"phase5-founder@example.invalid","is_anonymous":false}',true);
insert into public.fl_pitch_shares(connection_id,brief) values ('f5000000-0000-4000-8000-000000000010','Private pitch');
select set_config('request.jwt.claims','{"sub":"f5000000-0000-4000-8000-000000000002","role":"authenticated","email":"phase5-investor@example.invalid","is_anonymous":false}',true);
do $$ begin
 if not exists(select 1 from public.fl_pitch_shares where connection_id='f5000000-0000-4000-8000-000000000010' and brief='Private pitch') then raise exception 'Investor cannot read accepted pitch'; end if;
 delete from public.fl_pitch_shares where connection_id='f5000000-0000-4000-8000-000000000010';
 if found then raise exception 'Investor can delete founder pitch'; end if;
end $$;
select set_config('request.jwt.claims','{"sub":"f5000000-0000-4000-8000-000000000003","role":"authenticated","email":"phase5-outsider@example.invalid","is_anonymous":false}',true);
do $$ begin
 if exists(select 1 from public.fl_pitch_shares where connection_id='f5000000-0000-4000-8000-000000000010') then raise exception 'Outsider sees pitch'; end if;
 if exists(select 1 from public.fl_reports where reporter_id='f5000000-0000-4000-8000-000000000001') then raise exception 'Outsider sees report'; end if;
end $$;
select set_config('request.jwt.claims','{"sub":"f5000000-0000-4000-8000-000000000004","role":"authenticated","is_anonymous":false,"app_metadata":{"founderlink_admin":true}}',true);
do $$ begin
 if not exists(select 1 from public.fl_reports where reporter_id='f5000000-0000-4000-8000-000000000001') then raise exception 'Reviewer cannot see report'; end if;
 if exists(select 1 from public.fl_pitch_shares where connection_id='f5000000-0000-4000-8000-000000000010') then raise exception 'Reviewer sees private pitch'; end if;
end $$;
update public.fl_reports set status='resolved' where reporter_id='f5000000-0000-4000-8000-000000000001';
update public.fl_profiles set status='rejected' where id='f5000000-0000-4000-8000-000000000002';

select set_config('request.jwt.claims','{"sub":"f5000000-0000-4000-8000-000000000002","role":"authenticated","email":"phase5-investor@example.invalid","is_anonymous":false}',true);
do $$ begin
 if exists(select 1 from public.fl_pitch_shares where connection_id='f5000000-0000-4000-8000-000000000010') then raise exception 'Unapproved member sees pitch'; end if;
end $$;
select set_config('request.jwt.claims','{"sub":"f5000000-0000-4000-8000-000000000001","role":"authenticated","email":"phase5-founder@example.invalid","is_anonymous":false}',true);
update public.fl_connections set status='revoked' where id='f5000000-0000-4000-8000-000000000010';
delete from public.fl_pitch_shares where connection_id='f5000000-0000-4000-8000-000000000010';
do $$ begin
 if exists(select 1 from public.fl_pitch_shares where connection_id='f5000000-0000-4000-8000-000000000010') then raise exception 'Pitch withdrawal failed'; end if;
 if not exists(select 1 from public.fl_reports where reporter_id='f5000000-0000-4000-8000-000000000001' and status='resolved') then raise exception 'Resolution failed'; end if;
end $$;
reset role;
select 'Phase 5 RLS checks passed' as result;
rollback;

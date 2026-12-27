-- Apply after phase4.sql; contact consent is bound to the signed-in email claim.
begin;
alter policy contacts_create on public.fl_contacts
 with check (user_id = (select auth.uid()) and email = (select auth.jwt()->>'email'));
alter policy contacts_change on public.fl_contacts
 with check (user_id = (select auth.uid()) and email = (select auth.jwt()->>'email'));
commit;

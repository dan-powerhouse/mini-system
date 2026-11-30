\set ON_ERROR_STOP on
-- Platform procedures (registry/process-kinds) installed through the real Registry RPCs, with the
-- exact payloads ops/deploy/platform_procedures.py sends. Acceptance 121-123. Rolled back.
\set payload `python3 ops/deploy/platform_procedures.py payloads`
begin;
create temp table platform_payload as select :'payload'::jsonb as j;
grant select on platform_payload to authenticated;
insert into auth.users(id) values ('00000000-0000-0000-0000-000000000a01'),('00000000-0000-0000-0000-000000000a02'),('00000000-0000-0000-0000-000000000a03');
set local role authenticated;
set local request.jwt.claim.sub='00000000-0000-0000-0000-000000000a01';
select (public.workspace_create('Procedures','platform-procedures')).id as w \gset
reset role;
insert into public.workspace_member(workspace_id,user_id,role) values (:'w','00000000-0000-0000-0000-000000000a02','editor'),(:'w','00000000-0000-0000-0000-000000000a03','viewer');

-- Editor and viewer cannot install: template changes need owner/admin, entity writes need write access.
set local role authenticated;
set local request.jwt.claim.sub='00000000-0000-0000-0000-000000000a02';
do $$ declare w uuid:=(select id from public.workspace where slug='platform-procedures'); t record; begin
 for t in select key,value from jsonb_each((select j->'templates' from platform_payload)) loop
  begin perform public.template_upsert(w,'process_kind',t.key,t.value); raise exception 'editor installed a template';
  exception when insufficient_privilege then null; end;
 end loop;
 raise notice 'PASS: an editor cannot install the Process Kind templates';
end $$;

-- Owner installs the templates and the four procedures with the installer's payloads.
set local request.jwt.claim.sub='00000000-0000-0000-0000-000000000a01';
do $$ declare w uuid:=(select id from public.workspace where slug='platform-procedures'); t record; e jsonb; r public.entity; n int:=0; begin
 for t in select key,value from jsonb_each((select j->'templates' from platform_payload)) loop
  perform public.template_upsert(w,'process_kind',t.key,t.value);
 end loop;
 for e in select value from jsonb_array_elements((select j->'entities' from platform_payload)) loop
  r:=public.entity_create(w,e); n:=n+1;
  if r.kind<>'process_kind' or r.type<>'procedure' or r.tags<>array['system'] or r.attributes->>'maintainer'<>'platform'
     or r.attributes->>'key'<>e#>>'{attributes,key}' or r.notes is distinct from e->>'notes' or r.status<>'active' then
   raise exception 'procedure % installed wrongly', e#>>'{attributes,key}';
  end if;
 end loop;
 if n<>4 or (select count(*) from public.entity where workspace_id=w and kind='process_kind' and 'system'=any(tags))<>4 then raise exception 'expected four procedures'; end if;
 raise notice 'PASS: owner installs both templates and the four platform procedures';
 if (select count(*) from public.audit_log where workspace_id=w and action='entity.create' and outcome='success')<>4 then raise exception 'procedure installs not audited'; end if;
 raise notice 'PASS: each installed procedure is audited';
end $$;

-- The company's own Process Kinds of the same types stay simple: every field is optional.
set local request.jwt.claim.sub='00000000-0000-0000-0000-000000000a02';
do $$ declare w uuid:=(select id from public.workspace where slug='platform-procedures'); r public.entity; begin
 r:=public.entity_create(w,'{"kind":"process_kind","type":"capability","title":"Code review"}');
 if r.attributes<>'{"maintainer":"workspace"}'::jsonb then raise exception 'company capability got %', r.attributes; end if;
 r:=public.entity_create(w,'{"kind":"process_kind","type":"procedure","title":"Monthly close"}');
 if r.attributes->>'maintainer'<>'workspace' then raise exception 'company procedure not workspace-maintained'; end if;
 raise notice 'PASS: an editor creates company capabilities and procedures, maintained by the workspace';
 begin perform public.entity_create(w,'{"kind":"process_kind","type":"procedure","title":"Bad","attributes":{"maintainer":"vendor"}}'); raise exception 'unknown maintainer accepted';
 exception when raise_exception then if sqlerrm not like 'VALIDATION_ERROR:%' then raise; end if; end;
 raise notice 'PASS: maintainer accepts only platform or workspace';
end $$;

-- Takeover: the company sets maintainer=workspace; an update by package version keeps company fields.
set local request.jwt.claim.sub='00000000-0000-0000-0000-000000000a01';
do $$ declare w uuid:=(select id from public.workspace where slug='platform-procedures'); r public.entity; t public.type_templates; f jsonb; begin
 select * into r from public.entity where workspace_id=w and attributes->>'key'='person-onboarding';
 r:=public.entity_update(w,r.id,r.version,jsonb_build_object('attributes',r.attributes||'{"maintainer":"workspace"}'));
 if r.attributes->>'maintainer'<>'workspace' then raise exception 'takeover failed'; end if;
 raise notice 'PASS: the company can take a platform procedure over';
 select * into r from public.entity where workspace_id=w and attributes->>'key'='workspace-setup';
 r:=public.entity_update(w,r.id,r.version,jsonb_build_object('attributes',r.attributes||'{"package_version":"1.0.1"}','tags',to_jsonb(r.tags||'ops'::text)));
 if r.attributes->>'package_version'<>'1.0.1' or not ('system'=any(r.tags)) then raise exception 'platform update failed'; end if;
 raise notice 'PASS: a platform update changes the version and keeps the system tag';
 -- Merging a missing field into an existing template keeps every installed procedure valid.
 select * into t from public.type_templates where workspace_id=w and kind='process_kind' and type='procedure';
 f:=t.fields||'[{"name":"owner_team","dataType":"text"}]'::jsonb;
 t:=public.template_upsert(w,'process_kind','procedure',f,t.version);
 if t.version<>2 then raise exception 'template merge did not bump the version'; end if;
 raise notice 'PASS: adding an optional field to the procedure template keeps existing procedures valid';
end $$;

-- Members read them through RLS, by the same key filter the installer uses.
set local request.jwt.claim.sub='00000000-0000-0000-0000-000000000a03';
do $$ begin
 if (select count(*) from public.entity where kind='process_kind' and attributes->>'key' in ('workspace-setup','person-onboarding','agent-onboarding','app-onboarding'))<>4 then raise exception 'viewer cannot list procedures'; end if;
 raise notice 'PASS: a viewer lists the platform procedures by key';
end $$;
rollback;

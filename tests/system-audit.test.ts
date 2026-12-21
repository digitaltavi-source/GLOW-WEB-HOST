import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {closeSync,existsSync,mkdtempSync,openSync,readFileSync,rmSync,unlinkSync,writeFileSync} from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
 SystemAuditSchema,
 SystemAuditToolInputSchema,
 GetSystemAuditSchema,
 computeSystemAuditSnapshotHash,
 createSystemAuditExecutor,
 issueSystemAuditApproval,
 SYSTEM_AUDIT_OPERATION
} from '../src/system-audit.js';
import {phaseAcceptanceActor} from '../src/phase-acceptance.js';
import type {WebResponseType} from '../src/contracts.js';

const TRUSTED_ISSUER='https://approval-authority.glow.test';
const TRUSTED_SECRET='test-only-hmac-secret-not-for-prod-0001';
const TRUSTED_ISSUERS={[TRUSTED_ISSUER]:TRUSTED_SECRET};

const auth={
 scopes:['web.run','web.evidence.admit'],
 expiresAt:Math.floor(Date.now()/1000)+600,
 extra:{
  authentication:'JWT_VERIFIED',
  sub:'owner',
  iss:'https://issuer/',
  operator_evidence_admission_granted:true
 }
};
const ACTOR_ID='https://issuer/#owner';

const baseReport={
 submission_id:'c63b0e38-8e9e-4bde-aa2e-8ca39eb432a2',
 scope:'FACTORY' as const,
 target:{component:'Factory',source_commit:'a'.repeat(40),runtime_version:'test'},
 method:'Inspection',
 coverage:['OAuth'],
 limitations:['Fixtures only'],
 findings:[]
};

const makeBackendResponse=(auditId='SA-'+'a'.repeat(32)):WebResponseType=>({
 request_id:'backend-req',
 status:'accepted',
 exposure:'MODEL_SESSION_PRIVATE',
 result:{payload:{audit_id:auditId}},
 public_evidence:[],
 errors:[]
});

function withTempStore(fn:(dir:string)=>Promise<void>|void){
 return async()=>{
  const dir=mkdtempSync(path.join(os.tmpdir(),'glow-sa-s13-'));
  try{await fn(dir);}finally{rmSync(dir,{recursive:true,force:true});}
 };
}

function makeApproval(overrides:Partial<Parameters<typeof issueSystemAuditApproval>[0]>={}){
 return issueSystemAuditApproval({
  issuer:TRUSTED_ISSUER,
  secret:TRUSTED_SECRET,
  actor_id:ACTOR_ID,
  operation:SYSTEM_AUDIT_OPERATION,
  snapshot_hash:computeSystemAuditSnapshotHash(baseReport),
  budget_cap:0,
  ttl_seconds:300,
  ...overrides
 });
}

test('P1-01/02 valid approval executes once, binds identity, and returns honest durable receipt',withTempStore(async dir=>{
 let calls=0;
 const run=createSystemAuditExecutor(async(subject,request,actor)=>{
  calls++;
  assert.equal(subject,'owner');
  assert.equal(actor.actor_id,ACTOR_ID);
  assert.deepEqual(actor.authority_scopes,['ADMIT_SYSTEM_AUDIT']);
  assert.equal(request.input.action,'register_system_audit');
  return makeBackendResponse();
 },{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS});

 const token=makeApproval();
 const out=await run(auth,{...baseReport,idempotency_key:'idem-001',approval_token:token,connector_options:{budget_cap:0}});
 assert.equal(calls,1);
 assert.equal(out.replayed,false);
 assert.equal(out.schema13_receipt.cost,0);
 assert.equal(out.schema13_receipt.charges,0);
 assert.equal(out.schema13_receipt.credits_used,0);
 assert.equal(out.schema13_receipt.receipt_ref,out.schema13_receipt.receipt_hash);
 assert.deepEqual(out.schema13_receipt.network_isolation,{status:'unmeasured',verified:false,measured_in_this_run:false});
 assert.deepEqual(run.diskCounts(),{jobs_count:1,idem_keys_count:1,business_keys_count:1,receipts_count:1,audits_count:1});
 assert.throws(()=>phaseAcceptanceActor(auth),/ACCEPTANCE_SCOPE_REQUIRED/);
}));

test('P1-01 replay same idempotency_key returns same job_id/request_id/receipt_ref with 1 write',withTempStore(async dir=>{
 let calls=0;
 const run=createSystemAuditExecutor(async()=>({...(makeBackendResponse()),request_id:`call-${++calls}`}),{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS});
 const token=makeApproval();
 const first=await run(auth,{...baseReport,idempotency_key:'idem-replay',approval_token:token,connector_options:{budget_cap:0,metadata:{trace_id:'t1'}}});
 const second=await run(auth,{...baseReport,idempotency_key:'idem-replay',approval_token:token,connector_options:{budget_cap:0,metadata:{trace_id:'t2',client_note:'harmless retry'}}});
 assert.equal(calls,1);
 assert.equal(first.replayed,false);
 assert.equal(second.replayed,true);
 assert.equal(second.schema13_receipt.job_id,first.schema13_receipt.job_id);
 assert.equal(second.schema13_receipt.request_id,first.schema13_receipt.request_id);
 assert.equal(second.schema13_receipt.receipt_ref,first.schema13_receipt.receipt_ref);
 assert.deepEqual(run.diskCounts(),{jobs_count:1,idem_keys_count:1,business_keys_count:1,receipts_count:1,audits_count:1});
}));

test('P1-01 same idempotency_key with different payload or effectful option throws IDEMPOTENCY_CONFLICT',withTempStore(async dir=>{
 let calls=0;
 const run=createSystemAuditExecutor(async()=>{calls++;return makeBackendResponse();},{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS});
 const token=makeApproval();
 await run(auth,{...baseReport,idempotency_key:'idem-conflict',approval_token:token,connector_options:{budget_cap:0,custody:'LOCAL_ISOLATED_SANDBOX'}});

 await assert.rejects(
  run(auth,{...baseReport,method:'Changed method',idempotency_key:'idem-conflict',approval_token:token,connector_options:{budget_cap:0,custody:'LOCAL_ISOLATED_SANDBOX'}}),
  /IDEMPOTENCY_CONFLICT/
 );
 await assert.rejects(
  run(auth,{...baseReport,idempotency_key:'idem-conflict',approval_token:token,connector_options:{budget_cap:0,custody:'DIFFERENT_CUSTODY'}}),
  /IDEMPOTENCY_CONFLICT/
 );
 assert.equal(calls,1);
 assert.equal(run.diskCounts().receipts_count,1);
}));

test('P1-01 different idempotency_key with same business identity throws BUSINESS_KEY_CONFLICT',withTempStore(async dir=>{
 let calls=0;
 const run=createSystemAuditExecutor(async()=>{calls++;return makeBackendResponse();},{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS});
 const token=makeApproval();
 await run(auth,{...baseReport,idempotency_key:'idem-a',approval_token:token,connector_options:{budget_cap:0}});
 await assert.rejects(
  run(auth,{...baseReport,idempotency_key:'idem-b',approval_token:token,connector_options:{budget_cap:0}}),
  /BUSINESS_KEY_CONFLICT/
 );
 assert.equal(calls,1);
 assert.deepEqual(run.diskCounts(),{jobs_count:1,idem_keys_count:1,business_keys_count:1,receipts_count:1,audits_count:1});
}));

test('P1-02 expired, missing, untrusted issuer, wrong sig, wrong op, wrong actor, wrong snapshot_hash, non-zero budget_cap reject with 0 writes',withTempStore(async dir=>{
 let calls=0;
 const nowSec=Math.floor(Date.now()/1000);
 const run=createSystemAuditExecutor(async()=>{calls++;return makeBackendResponse();},{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS,now:()=>nowSec});

 const cases:[string,unknown,Record<string,unknown>|undefined,RegExp][]=[
  ['missing',undefined,undefined,/APPROVAL_MISSING/],
  ['expired',makeApproval({now:nowSec-600,ttl_seconds:10}),undefined,/APPROVAL_EXPIRED/],
  ['untrusted issuer',makeApproval({issuer:'https://evil.example',secret:'other'}),undefined,/APPROVAL_ISSUER_UNTRUSTED/],
  ['invalid signature',makeApproval({secret:'wrong-secret'}),undefined,/APPROVAL_SIGNATURE_INVALID/],
  ['wrong operation',makeApproval({operation:'glow_next_factory_accept_phase'}),undefined,/APPROVAL_OPERATION_MISMATCH/],
  ['wrong actor',makeApproval({actor_id:'https://issuer/#other'}),undefined,/APPROVAL_ACTOR_MISMATCH/],
  ['wrong snapshot_hash',makeApproval({snapshot_hash:'0'.repeat(64)}),undefined,/APPROVAL_SNAPSHOT_MISMATCH/],
  ['token budget_cap=1',makeApproval({budget_cap:1}),undefined,/INVALID_BUDGET_CAP/],
  ['token budget_cap=0.5',makeApproval({budget_cap:0.5}),undefined,/INVALID_BUDGET_CAP/],
  ['option budget_cap=1',makeApproval(),{budget_cap:1},/INVALID_BUDGET_CAP/],
  ['option budget_cap="0"',makeApproval(),{budget_cap:'0'},/INVALID_BUDGET_CAP/],
  ['option budget_cap=false',makeApproval(),{budget_cap:false},/INVALID_BUDGET_CAP/],
 ];

 for(const [label,tok,connOpts,expectedErr] of cases){
  await assert.rejects(
   run(auth,{...baseReport,idempotency_key:`idem-bad-${label}`,approval_token:tok,connector_options:connOpts}),
   expectedErr,
   `expected ${expectedErr} for ${label}`
  );
 }
 assert.equal(calls,0);
 assert.deepEqual(run.diskCounts(),{jobs_count:0,idem_keys_count:0,business_keys_count:0,receipts_count:0,audits_count:0});
}));

test('P1-01/02 lookup and replay old durable receipt succeed AFTER approval expires with 0 extra writes',withTempStore(async dir=>{
 let clock=Math.floor(Date.now()/1000);
 let calls=0;
 const run=createSystemAuditExecutor(async()=>{calls++;return makeBackendResponse();},{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS,now:()=>clock});

 const token=makeApproval({now:clock,ttl_seconds:30});
 const committed=await run(auth,{...baseReport,idempotency_key:'idem-expire-after',approval_token:token,connector_options:{budget_cap:0}});
 assert.equal(calls,1);

 // Advance clock well past approval expiration (still inside auth token window).
 clock+=120;
 const replayed=await run(auth,{...baseReport,idempotency_key:'idem-expire-after',approval_token:token,connector_options:{budget_cap:0}});
 assert.equal(replayed.replayed,true);
 assert.equal(replayed.schema13_receipt.receipt_ref,committed.schema13_receipt.receipt_ref);

 const byRef=run.lookupReceipt(auth,{receipt_ref:committed.schema13_receipt.receipt_ref});
 const byIdem=run.lookupReceipt(auth,{idempotency_key:'idem-expire-after'});
 const byJob=run.lookupReceipt(auth,{job_id:committed.schema13_receipt.job_id});
 const byAudit=run.lookupReceipt(auth,{audit_id:'SA-'+'a'.repeat(32)});
 for(const r of [byRef,byIdem,byJob,byAudit]){
  assert.equal(r.receipt_ref,committed.schema13_receipt.receipt_ref);
 }
 assert.equal(calls,1);
 assert.deepEqual(run.diskCounts(),{jobs_count:1,idem_keys_count:1,business_keys_count:1,receipts_count:1,audits_count:1});
}));

test('missing scope, RBAC and expired OAuth auth never reach backend',withTempStore(async dir=>{
 let calls=0;
 const run=createSystemAuditExecutor(async()=>{calls++;return makeBackendResponse();},{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS});
 const token=makeApproval();
 for(const a of [
  {...auth,scopes:['web.run']},
  {...auth,extra:{...auth.extra,operator_evidence_admission_granted:false}},
  {...auth,expiresAt:1}
 ]){
  await assert.rejects(run(a,{...baseReport,idempotency_key:'idem-auth',approval_token:token}));
 }
 assert.equal(calls,0);
 assert.equal(run.diskCounts().receipts_count,0);
}));

test('schemas validate core report, tool input, and lookup keys',()=>{
 assert.ok(SystemAuditSchema.safeParse(baseReport).success);
 assert.ok(SystemAuditSchema.safeParse({...baseReport,scope:'MISSION',mission_binding:{mission_id:'NM-c4ca97029aa2',expected_state_version:2}}).success);
 assert.equal(SystemAuditSchema.safeParse({...baseReport,scope:'MISSION'}).success,false);
 assert.equal(SystemAuditSchema.safeParse({...baseReport,actor_id:'HUMAN'}).success,false);
 assert.ok(SystemAuditToolInputSchema.safeParse({...baseReport,idempotency_key:'idem-x',approval_token:'a.b'}).success);
 assert.ok(GetSystemAuditSchema.safeParse({receipt_ref:'a'.repeat(64)}).success);
 assert.equal(GetSystemAuditSchema.safeParse({}).success,false);
});

test('Invariant #1 post-writer lost-response/error persists pending_reconcile and restart never re-invokes writer',withTempStore(async dir=>{
 let writerCalls=0;
 const token=makeApproval();

 // Instance 1: writer executes (side effect occurs), then response is lost before receipt commit.
 const run1=createSystemAuditExecutor(async()=>{
  writerCalls++;
  // Simulate that intent record is ALREADY durably written on disk before writer runs.
  const preState=JSON.parse(readFileSync(path.join(dir,'store.json'),'utf8')) as {jobs:Record<string,{state:string}>};
  const preJobs=Object.values(preState.jobs);
  assert.equal(preJobs.length,1);
  assert.equal(preJobs[0]!.state,'in_flight');
  throw Error('SIMULATED_LOST_RESPONSE_AFTER_WRITE');
 },{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS});

 await assert.rejects(
  run1(auth,{...baseReport,idempotency_key:'idem-crash-1',approval_token:token,connector_options:{budget_cap:0}}),
  /RECONCILIATION_REQUIRED/
 );
 assert.equal(writerCalls,1);

 const afterFail=JSON.parse(readFileSync(path.join(dir,'store.json'),'utf8')) as {jobs:Record<string,{state:string}>};
 const jobsAfterFail=Object.values(afterFail.jobs);
 assert.equal(jobsAfterFail.length,1);
 assert.equal(jobsAfterFail[0]!.state,'pending_reconcile');
 assert.deepEqual(run1.diskCounts(),{jobs_count:1,idem_keys_count:1,business_keys_count:1,receipts_count:0,audits_count:0});

 // Instance 2 (simulated process restart): resend with same idempotency_key AND different key.
 const run2=createSystemAuditExecutor(async()=>{
  writerCalls++;
  return makeBackendResponse();
 },{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS});

 await assert.rejects(
  run2(auth,{...baseReport,idempotency_key:'idem-crash-1',approval_token:token,connector_options:{budget_cap:0}}),
  /RECONCILIATION_REQUIRED/
 );
 await assert.rejects(
  run2(auth,{...baseReport,idempotency_key:'idem-crash-2',approval_token:token,connector_options:{budget_cap:0}}),
  /RECONCILIATION_REQUIRED/
 );
 assert.equal(writerCalls,1);
 assert.deepEqual(run2.diskCounts(),{jobs_count:1,idem_keys_count:1,business_keys_count:1,receipts_count:0,audits_count:0});
}));

test('Invariant #1 hard crash leaving in_flight intent on disk holds on restart with 0 duplicate writes',withTempStore(async dir=>{
 let writerCalls=0;
 const token=makeApproval();

 const run1=createSystemAuditExecutor(async()=>{
  writerCalls++;
  const preState=JSON.parse(readFileSync(path.join(dir,'store.json'),'utf8')) as {jobs:Record<string,{state:string}>};
  const preJobs=Object.values(preState.jobs);
  assert.equal(preJobs.length,1);
  assert.equal(preJobs[0]!.state,'in_flight');
  throw Error('SIMULATED_CRASH_BEFORE_RECEIPT');
 },{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS});

 await assert.rejects(
  run1(auth,{...baseReport,idempotency_key:'idem-hard-crash',approval_token:token,connector_options:{budget_cap:0}}),
  /RECONCILIATION_REQUIRED/
 );
 // Rewrite job state directly to in_flight to simulate SIGKILL before pending_reconcile catch handler ran.
 const storePath=path.join(dir,'store.json');
 const disk=JSON.parse(readFileSync(storePath,'utf8')) as {jobs:Record<string,{state:string}>};
 for(const job of Object.values(disk.jobs))job.state='in_flight';
 writeFileSync(storePath,JSON.stringify(disk,null,2)+'\n','utf8');

 const run2=createSystemAuditExecutor(async()=>{
  writerCalls++;
  return makeBackendResponse();
 },{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS});

 await assert.rejects(
  run2(auth,{...baseReport,idempotency_key:'idem-hard-crash',approval_token:token,connector_options:{budget_cap:0}}),
  /RECONCILIATION_REQUIRED/
 );
 assert.equal(writerCalls,1);
 assert.deepEqual(run2.diskCounts(),{jobs_count:1,idem_keys_count:1,business_keys_count:1,receipts_count:0,audits_count:0});
}));

test('Invariant #2 approval valid before lock wait but expired at write point inside lock rejects with 0 writes',withTempStore(async dir=>{
 let clock=Math.floor(Date.now()/1000);
 let writerCalls=0;
 const token=makeApproval({now:clock,ttl_seconds:30});
 const run=createSystemAuditExecutor(async()=>{
  writerCalls++;
  return makeBackendResponse();
 },{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS,now:()=>clock});

 // Hold lock to force execute() to wait across approval expiration.
 const lockPath=path.join(dir,'store.json.lock');
 const fd=openSync(lockPath,'wx',0o600);
 const pending=run(auth,{...baseReport,idempotency_key:'idem-lock-expire',approval_token:token,connector_options:{budget_cap:0}});

 await new Promise(r=>setTimeout(r,30));
 // Advance clock past approval TTL while waiting on lock (auth token remains valid).
 clock+=60;
 closeSync(fd);
 unlinkSync(lockPath);

 await assert.rejects(pending,/APPROVAL_EXPIRED/);
 assert.equal(writerCalls,0);
 assert.deepEqual(run.diskCounts(),{jobs_count:0,idem_keys_count:0,business_keys_count:0,receipts_count:0,audits_count:0});
}));

test('Invariant #2 approval valid before AND at write point writes exactly once',withTempStore(async dir=>{
 let clock=Math.floor(Date.now()/1000);
 let writerCalls=0;
 const token=makeApproval({now:clock,ttl_seconds:30});
 const run=createSystemAuditExecutor(async()=>{
  writerCalls++;
  return makeBackendResponse();
 },{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS,now:()=>clock});

 const lockPath=path.join(dir,'store.json.lock');
 const fd=openSync(lockPath,'wx',0o600);
 const pending=run(auth,{...baseReport,idempotency_key:'idem-lock-valid',approval_token:token,connector_options:{budget_cap:0}});

 await new Promise(r=>setTimeout(r,30));
 // Advance clock, but still strictly within approval TTL (10 < 30).
 clock+=10;
 closeSync(fd);
 unlinkSync(lockPath);

 const out=await pending;
 assert.equal(out.replayed,false);
 assert.equal(writerCalls,1);
 assert.deepEqual(run.diskCounts(),{jobs_count:1,idem_keys_count:1,business_keys_count:1,receipts_count:1,audits_count:1});
}));

test('Gap #1 kaizen: real OS SIGKILL right after 1 writer effect and before receipt commit recovers stale lock and never re-invokes writer',withTempStore(async dir=>{
 const effectFile=path.join(dir,'effect.count');
 const childScript=path.join(dir,'sigkill-child.mjs');
 const token=makeApproval();
 const moduleUrl=new URL('../src/system-audit.js',import.meta.url).href;

 const script=`
import {readFileSync,writeFileSync} from 'node:fs';
import {createSystemAuditExecutor} from ${JSON.stringify(moduleUrl)};

const dir=${JSON.stringify(dir)};
const effectFile=${JSON.stringify(effectFile)};
const auth=${JSON.stringify(auth)};
const report=${JSON.stringify(baseReport)};
const token=${JSON.stringify(token)};
const trustedIssuers=${JSON.stringify(TRUSTED_ISSUERS)};

const run=createSystemAuditExecutor(async()=>{
 // Simulate durable side effect occurring on disk (counter 0 -> 1).
 const prev=0;
 writeFileSync(effectFile,String(prev+1),'utf8');
 // Verify in_flight intent is already durable on disk before SIGKILL.
 const disk=JSON.parse(readFileSync(dir+'/store.json','utf8'));
 const jobs=Object.values(disk.jobs);
 if(jobs.length!==1||jobs[0].state!=='in_flight')process.exit(99);
 // Kill THIS real OS process right after writer effect and BEFORE receipt commit!
 process.kill(process.pid,'SIGKILL');
 return {request_id:'never',status:'accepted',exposure:'MODEL_SESSION_PRIVATE',result:{payload:{audit_id:'SA-'+'b'.repeat(32)}},public_evidence:[],errors:[]};
},{storeDir:dir,trustedIssuers});

await run(auth,{...report,idempotency_key:'idem-real-sigkill',approval_token:token,connector_options:{budget_cap:0}});
`;
 writeFileSync(childScript,script,'utf8');

 const exit=await new Promise<{code:number|null;signal:NodeJS.Signals|null}>((resolve,reject)=>{
  const child=spawn(process.execPath,[childScript],{stdio:['ignore','pipe','pipe']});
  child.on('error',reject);
  child.on('exit',(code,signal)=>resolve({code,signal}));
 });

 assert.equal(exit.signal,'SIGKILL',`expected real OS SIGKILL, got code=${exit.code} signal=${exit.signal}`);
 assert.equal(readFileSync(effectFile,'utf8'),'1');
 const diskAfterKill=JSON.parse(readFileSync(path.join(dir,'store.json'),'utf8')) as {jobs:Record<string,{state:string}>};
 const jobsAfterKill=Object.values(diskAfterKill.jobs);
 assert.equal(jobsAfterKill.length,1);
 assert.equal(jobsAfterKill[0]!.state,'in_flight');
 // Stale lock file from SIGKILL'd child is still present on disk before restart.
 assert.equal(existsSync(path.join(dir,'store.json.lock')),true);

 // True restart: fresh executor instance recovers stale lock and holds for reconciliation.
 let restartCalls=0;
 const restarted=createSystemAuditExecutor(async()=>{
  restartCalls++;
  const cur=Number(readFileSync(effectFile,'utf8'));
  writeFileSync(effectFile,String(cur+1),'utf8');
  return makeBackendResponse('SA-'+'b'.repeat(32));
 },{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS});

 await assert.rejects(
  restarted(auth,{...baseReport,idempotency_key:'idem-real-sigkill',approval_token:token,connector_options:{budget_cap:0}}),
  /RECONCILIATION_REQUIRED/
 );
 await assert.rejects(
  restarted(auth,{...baseReport,idempotency_key:'idem-real-sigkill-alt-key',approval_token:token,connector_options:{budget_cap:0}}),
  /RECONCILIATION_REQUIRED/
 );
 assert.equal(restartCalls,0);
 assert.equal(readFileSync(effectFile,'utf8'),'1');
 assert.deepEqual(restarted.diskCounts(),{jobs_count:1,idem_keys_count:1,business_keys_count:1,receipts_count:0,audits_count:0});
}));

test('Gap #2 kaizen: approval valid before in_flight fsync but expired immediately before writer effect rolls back cleanly to 0/0/0/0/0',withTempStore(async dir=>{
 const baseNow=Math.floor(Date.now()/1000);
 const storePath=path.join(dir,'store.json');
 const token=makeApproval({now:baseNow,ttl_seconds:30});
 let writerCalls=0;

 const run=createSystemAuditExecutor(async()=>{
  writerCalls++;
  return makeBackendResponse();
 },{
  storeDir:dir,
  trustedIssuers:TRUSTED_ISSUERS,
  now:()=>{
   // Valid before lock and before in_flight intent fsync.
   // As soon as store.json exists (in_flight fsync'd to disk!), advance clock past expiry.
   if(existsSync(storePath))return baseNow+60;
   return baseNow;
  }
 });

 await assert.rejects(
  run(auth,{...baseReport,idempotency_key:'idem-post-inflight-expire',approval_token:token,connector_options:{budget_cap:0}}),
  /APPROVAL_EXPIRED/
 );
 assert.equal(writerCalls,0);
 assert.deepEqual(run.diskCounts(),{jobs_count:0,idem_keys_count:0,business_keys_count:0,receipts_count:0,audits_count:0});
}));

test('Gap #2 kaizen: approval valid through immediate pre-effect guard executes exactly 1 effect and 1 receipt',withTempStore(async dir=>{
 const baseNow=Math.floor(Date.now()/1000);
 const storePath=path.join(dir,'store.json');
 const token=makeApproval({now:baseNow,ttl_seconds:30});
 let writerCalls=0;
 let guardChecked=false;

 const run=createSystemAuditExecutor(async(_subject,_request,_actor,beforeEffectGuard)=>{
  if(beforeEffectGuard){beforeEffectGuard();guardChecked=true;}
  writerCalls++;
  return makeBackendResponse();
 },{
  storeDir:dir,
  trustedIssuers:TRUSTED_ISSUERS,
  now:()=>existsSync(storePath)?baseNow+20:baseNow
 });

 const out=await run(auth,{...baseReport,idempotency_key:'idem-post-inflight-valid',approval_token:token,connector_options:{budget_cap:0}});
 assert.equal(guardChecked,true);
 assert.equal(out.replayed,false);
 assert.equal(writerCalls,1);
 assert.deepEqual(run.diskCounts(),{jobs_count:1,idem_keys_count:1,business_keys_count:1,receipts_count:1,audits_count:1});
}));

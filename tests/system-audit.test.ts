import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {existsSync,mkdtempSync,rmSync,writeFileSync} from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {DatabaseSync} from 'node:sqlite';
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
const otherAuth={
 scopes:['web.run','web.evidence.admit'],
 expiresAt:Math.floor(Date.now()/1000)+600,
 extra:{
  authentication:'JWT_VERIFIED',
  sub:'other-owner',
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

const unusedExternalWriter=async():Promise<WebResponseType>=>{
 throw Error('EXTERNAL_WRITER_MUST_NOT_BE_CALLED');
};

function withTempStore(fn:(dir:string)=>Promise<void>|void){
 return async()=>{
  const dir=mkdtempSync(path.join(os.tmpdir(),'glow-sa-k02-'));
  try{await fn(dir);}finally{rmSync(dir,{recursive:true,force:true});}
 };
}

function makeApproval(overrides:Partial<Parameters<typeof issueSystemAuditApproval>[0]>={}){
 return issueSystemAuditApproval({
  issuer:TRUSTED_ISSUER,
  secret:TRUSTED_SECRET,
  actor_id:ACTOR_ID,
  operation:SYSTEM_AUDIT_OPERATION,
  scope:'FACTORY',
  snapshot_hash:computeSystemAuditSnapshotHash(baseReport),
  budget_cap:0,
  ttl_seconds:300,
  ...overrides
 });
}

function readRawSqliteCounts(dbPath:string):{audit_rows:number;receipt_rows:number}{
 if(!existsSync(dbPath))return {audit_rows:0,receipt_rows:0};
 const db=new DatabaseSync(dbPath);
 try{
  const a=db.prepare('SELECT COUNT(*) AS c FROM audit_records').get() as {c:number};
  const r=db.prepare('SELECT COUNT(*) AS c FROM audit_receipts').get() as {c:number};
  return {audit_rows:Number(a.c),receipt_rows:Number(r.c)};
 }catch(e){
  if(String(e).includes('no such table'))return {audit_rows:0,receipt_rows:0};
  throw e;
 }finally{
  try{db.close();}catch{/* ignore */}
 }
}

function spawnExecutorChild(params:{
 dir:string;
 idempotencyKey:string;
 token:string;
 hookCode?:string;
 busyTimeoutMs?:number;
}){
 const moduleUrl=new URL('../src/system-audit.js',import.meta.url).href;
 const scriptPath=path.join(params.dir,`child-${process.hrtime.bigint()}.mjs`);
 const script=`
import {createSystemAuditExecutor} from ${JSON.stringify(moduleUrl)};
const run=createSystemAuditExecutor(async()=>{throw Error('EXTERNAL_WRITER_MUST_NOT_BE_CALLED');},{
 storeDir:${JSON.stringify(params.dir)},
 trustedIssuers:${JSON.stringify(TRUSTED_ISSUERS)},
 busyTimeoutMs:${JSON.stringify(params.busyTimeoutMs??2000)},
 hooks:{${params.hookCode??''}}
});
try{
 const out=await run(${JSON.stringify(auth)},{...${JSON.stringify(baseReport)},idempotency_key:${JSON.stringify(params.idempotencyKey)},approval_token:${JSON.stringify(params.token)},connector_options:{budget_cap:0}});
 console.log(JSON.stringify({ok:true,replayed:out.replayed,job_id:out.schema13_receipt.job_id,receipt_ref:out.schema13_receipt.receipt_ref,audit_id:out.schema13_receipt.audit_id}));
}catch(err){
 console.log(JSON.stringify({ok:false,error:err instanceof Error?err.message:String(err)}));
 process.exit(2);
}
`;
 writeFileSync(scriptPath,script,'utf8');
 return new Promise<{code:number|null;signal:NodeJS.Signals|null;stdout:string;stderr:string}>((resolve,reject)=>{
  const child=spawn(process.execPath,[scriptPath],{stdio:['ignore','pipe','pipe']});
  let stdout='';
  let stderr='';
  child.stdout.on('data',d=>{stdout+=d.toString('utf8');});
  child.stderr.on('data',d=>{stderr+=d.toString('utf8');});
  child.on('error',reject);
  child.on('exit',(code,signal)=>resolve({code,signal,stdout,stderr}));
 });
}

test('K02-01 single SQLite transaction writes 1 audit + 1 receipt with 0 external writer calls and honest receipt',withTempStore(async dir=>{
 const run=createSystemAuditExecutor(unusedExternalWriter,{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS});
 const before=readRawSqliteCounts(run.dbPath);
 assert.deepEqual(before,{audit_rows:0,receipt_rows:0});

 const out=await run(auth,{...baseReport,idempotency_key:'k02-001',approval_token:makeApproval(),connector_options:{budget_cap:0}});
 const after=readRawSqliteCounts(run.dbPath);
 console.log(`[K02-01] before=${before.audit_rows}/${before.receipt_rows} after=${after.audit_rows}/${after.receipt_rows}`);

 assert.deepEqual(after,{audit_rows:1,receipt_rows:1});
 assert.equal(out.replayed,false);
 assert.equal(out.schema13_receipt.storage_engine,'sqlite');
 assert.equal(out.schema13_receipt.transaction_mode,'BEGIN_IMMEDIATE');
 assert.equal(out.schema13_receipt.cost,0);
 assert.equal(out.schema13_receipt.charges,0);
 assert.equal(out.schema13_receipt.credits_used,0);
 assert.equal(out.schema13_receipt.receipt_ref,out.schema13_receipt.receipt_hash);
 assert.deepEqual(out.schema13_receipt.network_isolation,{status:'unmeasured',verified:false,measured_in_this_run:false});
 assert.throws(()=>phaseAcceptanceActor(auth),/ACCEPTANCE_SCOPE_REQUIRED/);
}));

test('K02-02 idempotency replay (harmless metadata) returns same receipt; payload/option/business conflicts reject with 0 extra writes',withTempStore(async dir=>{
 const run=createSystemAuditExecutor(unusedExternalWriter,{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS});
 const token=makeApproval();
 const before=readRawSqliteCounts(run.dbPath);

 const first=await run(auth,{...baseReport,idempotency_key:'k02-idem',approval_token:token,connector_options:{budget_cap:0,metadata:{trace_id:'t1'}}});
 const second=await run(auth,{...baseReport,idempotency_key:'k02-idem',approval_token:token,connector_options:{budget_cap:0,metadata:{trace_id:'t2',client_note:'harmless'}}});
 assert.equal(first.replayed,false);
 assert.equal(second.replayed,true);
 assert.equal(second.schema13_receipt.receipt_ref,first.schema13_receipt.receipt_ref);

 await assert.rejects(
  run(auth,{...baseReport,method:'Changed method',idempotency_key:'k02-idem',approval_token:token,connector_options:{budget_cap:0}}),
  /IDEMPOTENCY_CONFLICT/
 );
 await assert.rejects(
  run(auth,{...baseReport,idempotency_key:'k02-idem',approval_token:token,connector_options:{budget_cap:0,custody:'OTHER_CUSTODY'}}),
  /IDEMPOTENCY_CONFLICT/
 );
 await assert.rejects(
  run(auth,{...baseReport,idempotency_key:'k02-idem-other-key',approval_token:token,connector_options:{budget_cap:0}}),
  /BUSINESS_KEY_CONFLICT/
 );

 const after=readRawSqliteCounts(run.dbPath);
 console.log(`[K02-02] before=${before.audit_rows}/${before.receipt_rows} after=${after.audit_rows}/${after.receipt_rows}`);
 assert.deepEqual(after,{audit_rows:1,receipt_rows:1});
}));

test('K02-03 real 2 OS processes racing concurrently produce exactly 1/1 and identical receipt',withTempStore(async dir=>{
 const dbPath=path.join(dir,'system-audit.sqlite');
 const before=readRawSqliteCounts(dbPath);
 const token=makeApproval();

 const [p1,p2]=await Promise.all([
  spawnExecutorChild({dir,idempotencyKey:'k02-race',token}),
  spawnExecutorChild({dir,idempotencyKey:'k02-race',token})
 ]);
 assert.equal(p1.code,0,`p1 failed: ${p1.stdout} ${p1.stderr}`);
 assert.equal(p2.code,0,`p2 failed: ${p2.stdout} ${p2.stderr}`);
 const j1=JSON.parse(p1.stdout.trim()) as {ok:boolean;replayed:boolean;receipt_ref:string};
 const j2=JSON.parse(p2.stdout.trim()) as {ok:boolean;replayed:boolean;receipt_ref:string};
 assert.equal(j1.receipt_ref,j2.receipt_ref);
 assert.equal([j1.replayed,j2.replayed].filter(v=>v===false).length,1);
 assert.equal([j1.replayed,j2.replayed].filter(v=>v===true).length,1);

 const after=readRawSqliteCounts(dbPath);
 console.log(`[K02-03] 2-proc race before=${before.audit_rows}/${before.receipt_rows} after=${after.audit_rows}/${after.receipt_rows}`);
 assert.deepEqual(after,{audit_rows:1,receipt_rows:1});
}));

test('K02-04 real OS SIGKILL BEFORE COMMIT leaves 0/0; then 2 concurrent recovery processes produce exactly 1/1',withTempStore(async dir=>{
 const dbPath=path.join(dir,'system-audit.sqlite');
 const token=makeApproval();
 const before=readRawSqliteCounts(dbPath);

 const killed=await spawnExecutorChild({
  dir,
  idempotencyKey:'k02-kill-before-commit',
  token,
  hookCode:"beforeCommit:()=>{process.kill(process.pid,'SIGKILL');}"
 });
 assert.equal(killed.signal,'SIGKILL',`expected SIGKILL, got code=${killed.code} signal=${killed.signal}`);
 const afterKill=readRawSqliteCounts(dbPath);
 console.log(`[K02-04] before=${before.audit_rows}/${before.receipt_rows} afterKill=${afterKill.audit_rows}/${afterKill.receipt_rows}`);
 assert.deepEqual(afterKill,{audit_rows:0,receipt_rows:0});

 // 2 OS processes recovering concurrently after SIGKILL crash — neither hangs, exactly 1 write commits.
 const [r1,r2]=await Promise.all([
  spawnExecutorChild({dir,idempotencyKey:'k02-kill-before-commit',token}),
  spawnExecutorChild({dir,idempotencyKey:'k02-kill-before-commit',token})
 ]);
 assert.equal(r1.code,0,`r1 failed: ${r1.stdout} ${r1.stderr}`);
 assert.equal(r2.code,0,`r2 failed: ${r2.stdout} ${r2.stderr}`);
 const j1=JSON.parse(r1.stdout.trim()) as {receipt_ref:string;replayed:boolean};
 const j2=JSON.parse(r2.stdout.trim()) as {receipt_ref:string;replayed:boolean};
 assert.equal(j1.receipt_ref,j2.receipt_ref);
 assert.equal([j1.replayed,j2.replayed].filter(v=>v===false).length,1);

 const afterRecover=readRawSqliteCounts(dbPath);
 console.log(`[K02-04] afterRecover=${afterRecover.audit_rows}/${afterRecover.receipt_rows}`);
 assert.deepEqual(afterRecover,{audit_rows:1,receipt_rows:1});
}));

test('K02-05 real OS SIGKILL AFTER COMMIT BEFORE RESPONSE leaves 1/1; resend returns exact committed receipt with 0 extra writes',withTempStore(async dir=>{
 const dbPath=path.join(dir,'system-audit.sqlite');
 const token=makeApproval();
 const before=readRawSqliteCounts(dbPath);

 const killed=await spawnExecutorChild({
  dir,
  idempotencyKey:'k02-kill-after-commit',
  token,
  hookCode:"afterCommitBeforeResponse:()=>{process.kill(process.pid,'SIGKILL');}"
 });
 assert.equal(killed.signal,'SIGKILL');
 const afterKill=readRawSqliteCounts(dbPath);
 assert.deepEqual(afterKill,{audit_rows:1,receipt_rows:1});

 const resend=await spawnExecutorChild({dir,idempotencyKey:'k02-kill-after-commit',token});
 assert.equal(resend.code,0,`${resend.stdout} ${resend.stderr}`);
 const jr=JSON.parse(resend.stdout.trim()) as {replayed:boolean;receipt_ref:string};
 assert.equal(jr.replayed,true);

 const afterResend=readRawSqliteCounts(dbPath);
 console.log(`[K02-05] before=${before.audit_rows}/${before.receipt_rows} afterKill=${afterKill.audit_rows}/${afterKill.receipt_rows} afterResend=${afterResend.audit_rows}/${afterResend.receipt_rows}`);
 assert.deepEqual(afterResend,{audit_rows:1,receipt_rows:1});
}));

test('K02-06 lock wait timeout (>2s) returns BUSY with 0/0',withTempStore(async dir=>{
 const dbPath=path.join(dir,'system-audit.sqlite');
 const token=makeApproval();
 const initRun=createSystemAuditExecutor(unusedExternalWriter,{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS});
 assert.deepEqual(readRawSqliteCounts(initRun.dbPath),{audit_rows:0,receipt_rows:0});

 const holder=new DatabaseSync(dbPath);
 holder.exec('PRAGMA journal_mode = WAL;');
 holder.exec('BEGIN IMMEDIATE;');
 // Touch table schema via holder to force real write lock ownership.
 holder.exec('CREATE TABLE IF NOT EXISTS _lock_holder (x INTEGER); INSERT INTO _lock_holder VALUES (1);');
 const startMs=Date.now();
 try{
  const child=await spawnExecutorChild({dir,idempotencyKey:'k02-busy',token,busyTimeoutMs:2000});
  const elapsed=Date.now()-startMs;
  const parsed=JSON.parse(child.stdout.trim()) as {ok:boolean;error:string};
  assert.equal(parsed.ok,false);
  assert.equal(parsed.error,'BUSY');
  assert.ok(elapsed>=1800,`expected ~2s busy wait, got ${elapsed}ms`);
  console.log(`[K02-06] busy elapsed=${elapsed}ms error=${parsed.error} counts=0/0`);
 }finally{
  try{holder.exec('ROLLBACK;');}catch{/* ignore */}
  holder.close();
 }
 assert.deepEqual(readRawSqliteCounts(dbPath),{audit_rows:0,receipt_rows:0});
}));

test('K02-07 corrupt/unreadable SQLite DB returns RECONCILIATION_REQUIRED with no lock deletion, no legacy JSON import, no external writer call',withTempStore(async dir=>{
 const dbPath=path.join(dir,'system-audit.sqlite');
 const legacyJson=path.join(dir,'store.json');
 const sentinelLock=path.join(dir,'store.json.lock');
 writeFileSync(dbPath,'NOT_A_VALID_SQLITE_DATABASE_CORRUPT_BYTES','utf8');
 writeFileSync(legacyJson,JSON.stringify({jobs:{legacy:{state:'delivered'}}}),'utf8');
 writeFileSync(sentinelLock,'sentinel-do-not-delete','utf8');

 let externalCalls=0;
 const run=createSystemAuditExecutor(async()=>{externalCalls++;throw Error('NO');},{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS});
 await assert.rejects(
  run(auth,{...baseReport,idempotency_key:'k02-corrupt',approval_token:makeApproval(),connector_options:{budget_cap:0}}),
  /RECONCILIATION_REQUIRED/
 );
 assert.equal(externalCalls,0);
 assert.equal(existsSync(sentinelLock),true);
 assert.equal(existsSync(legacyJson),true);
 console.log('[K02-07] corrupt DB -> RECONCILIATION_REQUIRED, externalCalls=0, legacy/lock untouched');
}));

test('K02-08 approval clock checks: wait-expired, SQL write-statement expired, exact now==expires_at EXPIRED (0/0), valid now<expires_at (1/1)',withTempStore(async dir=>{
 const baseNow=Math.floor(Date.now()/1000);
 const tokValid=makeApproval({now:baseNow,ttl_seconds:30}); // expires_at = baseNow + 30

 // (a) Expired while waiting for lock / before BEGIN IMMEDIATE
 let clkA=baseNow;
 const runA=createSystemAuditExecutor(unusedExternalWriter,{
  storeDir:dir,
  trustedIssuers:TRUSTED_ISSUERS,
  testNowSeconds:()=>clkA,
  hooks:{beforeBeginImmediate:()=>{clkA=baseNow+31;}}
 });
 await assert.rejects(runA(auth,{...baseReport,idempotency_key:'k02-exp-wait',approval_token:tokValid,connector_options:{budget_cap:0}}),/APPROVAL_EXPIRED/);
 assert.deepEqual(readRawSqliteCounts(runA.dbPath),{audit_rows:0,receipt_rows:0});

 // (b) Expired right AT SQL INSERT write statement layer (after verifySystemAuditApproval passed)
 let clkB=baseNow;
 const runB=createSystemAuditExecutor(unusedExternalWriter,{
  storeDir:dir,
  trustedIssuers:TRUSTED_ISSUERS,
  testNowSeconds:()=>clkB,
  hooks:{beforeWriteStatement:()=>{clkB=baseNow+31;}}
 });
 await assert.rejects(runB(auth,{...baseReport,idempotency_key:'k02-exp-sql',approval_token:tokValid,connector_options:{budget_cap:0}}),/APPROVAL_EXPIRED/);
 assert.deepEqual(readRawSqliteCounts(runB.dbPath),{audit_rows:0,receipt_rows:0});

 // (c) Exact boundary now == expires_at AT SQL INSERT write statement layer -> EXPIRED (0/0)
 let clkC=baseNow;
 const runC=createSystemAuditExecutor(unusedExternalWriter,{
  storeDir:dir,
  trustedIssuers:TRUSTED_ISSUERS,
  testNowSeconds:()=>clkC,
  hooks:{beforeWriteStatement:()=>{clkC=baseNow+30;}}
 });
 await assert.rejects(runC(auth,{...baseReport,idempotency_key:'k02-exp-eq',approval_token:tokValid,connector_options:{budget_cap:0}}),/APPROVAL_EXPIRED/);
 assert.deepEqual(readRawSqliteCounts(runC.dbPath),{audit_rows:0,receipt_rows:0});

 // (d) Strictly valid now < expires_at (baseNow + 29 < baseNow + 30) -> 1/1
 let clkD=baseNow;
 const runD=createSystemAuditExecutor(unusedExternalWriter,{
  storeDir:dir,
  trustedIssuers:TRUSTED_ISSUERS,
  testNowSeconds:()=>clkD,
  hooks:{beforeWriteStatement:()=>{clkD=baseNow+29;}}
 });
 await runD(auth,{...baseReport,idempotency_key:'k02-exp-ok',approval_token:tokValid,connector_options:{budget_cap:0}});
 const counts=readRawSqliteCounts(runD.dbPath);
 console.log(`[K02-08] boundary checks final counts=${counts.audit_rows}/${counts.receipt_rows}`);
 assert.deepEqual(counts,{audit_rows:1,receipt_rows:1});
}));

test('K02-09 wrong scope, operation, actor, issuer, signature, snapshot_hash, and budget_cap!=0 reject with 0/0',withTempStore(async dir=>{
 const nowSec=Math.floor(Date.now()/1000);
 const run=createSystemAuditExecutor(unusedExternalWriter,{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS,testNowSeconds:()=>nowSec});

 const cases:[string,unknown,Record<string,unknown>|undefined,RegExp][]=[
  ['missing',undefined,undefined,/APPROVAL_MISSING/],
  ['expired',makeApproval({now:nowSec-600,ttl_seconds:10}),undefined,/APPROVAL_EXPIRED/],
  ['exact eq pre-check',makeApproval({now:nowSec-10,ttl_seconds:10}),undefined,/APPROVAL_EXPIRED/],
  ['untrusted issuer',makeApproval({issuer:'https://evil.example',secret:'other'}),undefined,/APPROVAL_ISSUER_UNTRUSTED/],
  ['invalid signature',makeApproval({secret:'wrong-secret'}),undefined,/APPROVAL_SIGNATURE_INVALID/],
  ['wrong scope',makeApproval({scope:'MISSION'}),undefined,/APPROVAL_SCOPE_MISMATCH/],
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
   run(auth,{...baseReport,idempotency_key:`k02-bad-${label}`,approval_token:tok,connector_options:connOpts}),
   expectedErr,
   `expected ${expectedErr} for ${label}`
  );
 }
 const after=readRawSqliteCounts(run.dbPath);
 console.log(`[K02-09] 14 reject cases after=${after.audit_rows}/${after.receipt_rows}`);
 assert.deepEqual(after,{audit_rows:0,receipt_rows:0});
}));

test('K02-10 post-expiry receipt lookup succeeds for matching owner (0 writes) and denies wrong actor (0 writes)',withTempStore(async dir=>{
 let clk=Math.floor(Date.now()/1000);
 const run=createSystemAuditExecutor(unusedExternalWriter,{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS,testNowSeconds:()=>clk});
 const token=makeApproval({now:clk,ttl_seconds:30});

 const committed=await run(auth,{...baseReport,idempotency_key:'k02-lookup',approval_token:token,connector_options:{budget_cap:0}});
 assert.deepEqual(readRawSqliteCounts(run.dbPath),{audit_rows:1,receipt_rows:1});

 clk+=120; // well past approval expiry
 const replayed=await run(auth,{...baseReport,idempotency_key:'k02-lookup',approval_token:token,connector_options:{budget_cap:0}});
 assert.equal(replayed.replayed,true);
 assert.equal(replayed.schema13_receipt.receipt_ref,committed.schema13_receipt.receipt_ref);

 for(const q of [
  {receipt_ref:committed.schema13_receipt.receipt_ref},
  {idempotency_key:'k02-lookup'},
  {job_id:committed.schema13_receipt.job_id},
  {audit_id:committed.schema13_receipt.audit_id}
 ]){
  assert.equal(run.lookupReceipt(auth,q).receipt_ref,committed.schema13_receipt.receipt_ref);
  assert.throws(()=>run.lookupReceipt(otherAuth,q),/RECEIPT_FORBIDDEN/);
 }
 const after=readRawSqliteCounts(run.dbPath);
 console.log(`[K02-10] post-expiry lookup owner=OK wrongOwner=FORBIDDEN after=${after.audit_rows}/${after.receipt_rows}`);
 assert.deepEqual(after,{audit_rows:1,receipt_rows:1});
}));

test('K02-11 missing scope, RBAC, and expired OAuth auth never touch SQLite',withTempStore(async dir=>{
 const run=createSystemAuditExecutor(unusedExternalWriter,{storeDir:dir,trustedIssuers:TRUSTED_ISSUERS});
 const token=makeApproval();
 for(const a of [
  {...auth,scopes:['web.run']},
  {...auth,extra:{...auth.extra,operator_evidence_admission_granted:false}},
  {...auth,expiresAt:1}
 ]){
  await assert.rejects(run(a,{...baseReport,idempotency_key:'k02-auth',approval_token:token}));
 }
 assert.deepEqual(readRawSqliteCounts(run.dbPath),{audit_rows:0,receipt_rows:0});
}));

test('K02-12 schemas validate core report, tool input, and lookup keys',()=>{
 assert.ok(SystemAuditSchema.safeParse(baseReport).success);
 assert.ok(SystemAuditSchema.safeParse({...baseReport,scope:'MISSION',mission_binding:{mission_id:'NM-c4ca97029aa2',expected_state_version:2}}).success);
 assert.equal(SystemAuditSchema.safeParse({...baseReport,scope:'MISSION'}).success,false);
 assert.equal(SystemAuditSchema.safeParse({...baseReport,actor_id:'HUMAN'}).success,false);
 assert.ok(SystemAuditToolInputSchema.safeParse({...baseReport,idempotency_key:'idem-x',approval_token:'a.b'}).success);
 assert.ok(GetSystemAuditSchema.safeParse({receipt_ref:'a'.repeat(64)}).success);
 assert.equal(GetSystemAuditSchema.safeParse({}).success,false);
});

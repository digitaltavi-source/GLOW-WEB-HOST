import {createHash,createHmac,randomBytes,timingSafeEqual} from 'node:crypto';
import {mkdirSync,statSync} from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import * as z from 'zod/v4';
import {evidenceAdmissionActor} from './evidence-admission.js';
import type {AcceptanceAuth} from './phase-acceptance.js';
import type {WebRequestType,WebResponseType} from './contracts.js';

export const SYSTEM_AUDIT_SCHEMA_VERSION='1.3' as const;
export const SYSTEM_AUDIT_OPERATION='glow_report_system_audit' as const;
export const SYSTEM_AUDIT_FINDING_VERIFICATION='REPORTER_SUPPLIED' as const;
export const SYSTEM_AUDIT_BUSY_TIMEOUT_MS=2000 as const;

const Text=(max:number)=>z.string().trim().min(1).max(max);
const Finding=z.object({
 finding_id:Text(80),title:Text(300),
 area:z.enum(['AUTH_OAUTH','PROCESS','CAPABILITY','EVIDENCE','QUALITY','BUILD_DEPLOY','PERSISTENCE','OBSERVABILITY','UX_PRODUCT','SECURITY','GOVERNANCE']),
 severity:z.enum(['LOW','MEDIUM','HIGH','CRITICAL']),
 confidence:z.enum(['OBSERVED','HYPOTHESIS']),
 expected_behavior:Text(4000),observed_behavior:Text(4000),
 reproduction_steps:z.array(Text(2000)).min(1).max(20),
 evidence:z.array(z.object({kind:z.enum(['LOG','SOURCE','TEST','OBSERVATION']),location:Text(2000),observed:Text(4000)}).strict()).min(1).max(20),
 root_cause_hypothesis:Text(4000).optional(),
 recommended_repairs:z.array(Text(2000)).min(1).max(20),
 retest_criteria:z.array(Text(2000)).min(1).max(20)
}).strict();
const Binding=z.object({mission_id:z.string().regex(/^NM-[a-f0-9]{12}$/),expected_state_version:z.number().int().min(1)}).strict();
export const SystemAuditSchema=z.object({
 submission_id:z.string().uuid(),
 scope:z.enum(['FACTORY','MISSION']),
 mission_binding:Binding.optional(),
 target:z.object({component:Text(300),source_commit:z.string().regex(/^[0-9a-f]{40}$/),runtime_version:Text(128)}).strict(),
 method:Text(2000),coverage:z.array(Text(300)).min(1).max(50),
 limitations:z.array(Text(2000)).min(1).max(50),
 findings:z.array(Finding).max(100)
}).strict().superRefine((v,ctx)=>{
 if((v.scope==='MISSION')!==!!v.mission_binding)ctx.addIssue({code:'custom',message:'AUDIT_SCOPE_BINDING_MISMATCH'});
 if(new Set(v.findings.map(f=>f.finding_id)).size!==v.findings.length)ctx.addIssue({code:'custom',message:'AUDIT_DUPLICATE_FINDING_ID'});
 if(Buffer.byteLength(JSON.stringify(v),'utf8')>1024*1024)ctx.addIssue({code:'custom',message:'AUDIT_REPORT_SIZE_LIMIT'});
});

export const ConnectorEffectfulSchema=z.object({
 budget_cap:z.unknown().refine(v=>typeof v==='number'&&Number.isInteger(v)&&v===0,{message:'INVALID_BUDGET_CAP'}),
 budget_cap_reason:Text(200).default('zero-credit-pilot'),
 custody:Text(100).default('LOCAL_ISOLATED_SANDBOX')
}).strict();

export const ConnectorMetadataSchema=z.object({
 client_note:z.string().max(500).optional(),
 trace_id:z.string().max(200).optional(),
 label:z.string().max(200).optional(),
 debug_tag:z.string().max(200).optional()
}).strict();

export const SystemAuditConnectorOptionsSchema=z.object({
 idempotency_key:Text(200),
 approval_token:Text(4096),
 budget_cap:z.unknown().optional(),
 budget_cap_reason:Text(200).optional(),
 custody:Text(100).optional(),
 metadata:ConnectorMetadataSchema.optional()
}).strict();

export const SystemAuditToolInputSchema=SystemAuditSchema.safeExtend({
 idempotency_key:Text(200),
 approval_token:Text(4096),
 connector_options:z.object({
  budget_cap:z.unknown().optional(),
  budget_cap_reason:Text(200).optional(),
  custody:Text(100).optional(),
  metadata:ConnectorMetadataSchema.optional()
 }).strict().optional()
}).strict();

export const GetSystemAuditSchema=z.object({
 audit_id:z.string().regex(/^SA-[0-9a-f]{32}$/).optional(),
 receipt_ref:z.string().regex(/^[0-9a-f]{64}$/).optional(),
 idempotency_key:Text(200).optional(),
 job_id:Text(128).optional()
}).strict().superRefine((v,ctx)=>{
 if(!v.audit_id&&!v.receipt_ref&&!v.idempotency_key&&!v.job_id){
  ctx.addIssue({code:'custom',message:'AUDIT_LOOKUP_KEY_REQUIRED'});
 }
});

export interface SystemAuditApprovalPayload{
 version:'1.3';
 issuer:string;
 actor_id:string;
 operation:string;
 scope?:string;
 snapshot_hash:string;
 budget_cap:number;
 issued_at:number;
 expires_at:number;
 nonce:string;
}

export interface SystemAuditReceipt{
 schema_version:'1.3';
 tool:'glow_report_system_audit';
 job_id:string;
 request_id:string;
 audit_id:string;
 idempotency_key:string;
 business_key:string;
 snapshot_hash:string;
 payload_hash:string;
 receipt_ref:string;
 receipt_hash:string;
 actor_id:string;
 approval_issuer:string;
 approval_nonce:string;
 approval_expires_at:number;
 connector_effectful:{budget_cap:0;budget_cap_reason:string;custody:string};
 cost:0;
 charges:0;
 credits_used:0;
 finding_verification:'REPORTER_SUPPLIED';
 storage_engine:'sqlite';
 transaction_mode:'BEGIN_IMMEDIATE';
 network_isolation:{status:'unmeasured';verified:false;measured_in_this_run:false};
 backend_response:WebResponseType;
 committed_at:number;
}

export interface SystemAuditExecutorHooks{
 beforeBeginImmediate?:()=>void;
 beforeWriteStatement?:()=>void;
 beforeCommit?:()=>void;
 afterCommitBeforeResponse?:()=>void;
}

export interface SystemAuditExecutorOptions{
 storeDir?:string;
 dbPath?:string;
 trustedIssuers?:Record<string,string>;
 busyTimeoutMs?:number;
 /** Production/default always uses SQLite native unixepoch('now'). Test-only override for deterministic boundary checks. */
 testNowSeconds?:()=>number;
 /** Test-only lifecycle hooks for crash/expiry/concurrency verification on real OS processes. */
 hooks?:SystemAuditExecutorHooks;
}

export interface SystemAuditEnvelope{
 report:unknown;
 idempotency_key?:unknown;
 approval_token?:unknown;
 connector_options?:{
  budget_cap?:unknown;
  budget_cap_reason?:string;
  custody?:string;
  metadata?:Record<string,string|undefined>;
 };
}

function canonicalize(value:unknown):string{
 if(value===null||typeof value!=='object')return JSON.stringify(value);
 if(Array.isArray(value))return '['+value.map(canonicalize).join(',')+']';
 const rec=value as Record<string,unknown>;
 const keys=Object.keys(rec).filter(k=>rec[k]!==undefined).sort();
 return '{'+keys.map(k=>JSON.stringify(k)+':'+canonicalize(rec[k])).join(',')+'}';
}

function sha256Hex(input:string):string{
 return createHash('sha256').update(input,'utf8').digest('hex');
}

export function computeSystemAuditSnapshotHash(report:z.infer<typeof SystemAuditSchema>):string{
 return sha256Hex(canonicalize({
  tool:SYSTEM_AUDIT_OPERATION,
  scope:report.scope,
  mission_binding:report.mission_binding??null,
  target:report.target,
  method:report.method,
  coverage:report.coverage,
  limitations:report.limitations,
  findings:report.findings
 }));
}

function computeBusinessKey(actorId:string,report:z.infer<typeof SystemAuditSchema>):string{
 return sha256Hex(canonicalize({
  tool:SYSTEM_AUDIT_OPERATION,
  actor_id:actorId,
  submission_id:report.submission_id,
  scope:report.scope,
  mission_binding:report.mission_binding??null,
  component:report.target.component,
  source_commit:report.target.source_commit
 }));
}

function computePayloadHash(
 actorId:string,
 report:z.infer<typeof SystemAuditSchema>,
 effectful:{budget_cap:0;budget_cap_reason:string;custody:string}
):string{
 return sha256Hex(canonicalize({
  schema_version:SYSTEM_AUDIT_SCHEMA_VERSION,
  tool:SYSTEM_AUDIT_OPERATION,
  actor_id:actorId,
  report,
  connector_effectful:effectful
 }));
}

function deterministicUuid(seed:string):string{
 const h=sha256Hex('req:'+seed).slice(0,32);
 return `${h.slice(0,8)}-${h.slice(8,12)}-4${h.slice(13,16)}-a${h.slice(17,20)}-${h.slice(20,32)}`;
}

function deterministicAuditId(jobId:string):string{
 return `SA-${sha256Hex('audit:'+jobId).slice(0,32)}`;
}

function validateBudgetCapStrict(raw:unknown):0{
 if(typeof raw!=='number'||!Number.isInteger(raw)||raw!==0){
  throw Error('INVALID_BUDGET_CAP');
 }
 return 0;
}

function networkIsolationClaim():{status:'unmeasured';verified:false;measured_in_this_run:false}{
 return {status:'unmeasured',verified:false,measured_in_this_run:false};
}

export function issueSystemAuditApproval(params:{
 issuer:string;
 secret:string;
 actor_id:string;
 operation?:string;
 scope?:string;
 snapshot_hash:string;
 budget_cap?:unknown;
 ttl_seconds?:number;
 now?:number;
 nonce?:string;
}):string{
 const nowSec=params.now??Math.floor(Date.now()/1000);
 const ttl=params.ttl_seconds??300;
 const payload:SystemAuditApprovalPayload={
  version:SYSTEM_AUDIT_SCHEMA_VERSION,
  issuer:params.issuer,
  actor_id:params.actor_id,
  operation:params.operation??SYSTEM_AUDIT_OPERATION,
  ...(params.scope!==undefined?{scope:params.scope}:{}),
  snapshot_hash:params.snapshot_hash,
  budget_cap:(params.budget_cap===undefined?0:params.budget_cap) as number,
  issued_at:nowSec,
  expires_at:nowSec+ttl,
  nonce:params.nonce??randomBytes(12).toString('hex')
 };
 const body=Buffer.from(canonicalize(payload),'utf8').toString('base64url');
 const sig=createHmac('sha256',params.secret).update(body,'utf8').digest('base64url');
 return `${body}.${sig}`;
}

export function verifySystemAuditApproval(params:{
 token:unknown;
 trustedIssuers:Record<string,string>;
 expectedActorId:string;
 expectedOperation:string;
 expectedScope?:string;
 expectedSnapshotHash:string;
 nowSec:number;
}):SystemAuditApprovalPayload{
 if(typeof params.token!=='string'||!params.token.trim())throw Error('APPROVAL_MISSING');
 const parts=params.token.split('.');
 if(parts.length!==2||!parts[0]||!parts[1])throw Error('APPROVAL_MALFORMED');
 const [body,sig]=parts;
 let parsed:unknown;
 try{
  parsed=JSON.parse(Buffer.from(body,'base64url').toString('utf8'));
 }catch{
  throw Error('APPROVAL_MALFORMED');
 }
 if(!parsed||typeof parsed!=='object'||Array.isArray(parsed))throw Error('APPROVAL_MALFORMED');
 const p=parsed as Record<string,unknown>;
 if(typeof p.issuer!=='string'||!p.issuer)throw Error('APPROVAL_ISSUER_UNTRUSTED');
 const secret=Object.prototype.hasOwnProperty.call(params.trustedIssuers,p.issuer)?params.trustedIssuers[p.issuer]:undefined;
 if(typeof secret!=='string'||!secret)throw Error('APPROVAL_ISSUER_UNTRUSTED');

 const expectedSig=createHmac('sha256',secret).update(body,'utf8').digest();
 const actualSig=Buffer.from(sig,'base64url');
 if(expectedSig.length!==actualSig.length||!timingSafeEqual(expectedSig,actualSig)){
  throw Error('APPROVAL_SIGNATURE_INVALID');
 }

 if(p.version!==SYSTEM_AUDIT_SCHEMA_VERSION)throw Error('APPROVAL_VERSION_MISMATCH');
 if(p.operation!==params.expectedOperation)throw Error('APPROVAL_OPERATION_MISMATCH');
 if(p.scope!==undefined&&params.expectedScope!==undefined&&p.scope!==params.expectedScope){
  throw Error('APPROVAL_SCOPE_MISMATCH');
 }
 if(p.actor_id!==params.expectedActorId)throw Error('APPROVAL_ACTOR_MISMATCH');
 if(p.snapshot_hash!==params.expectedSnapshotHash)throw Error('APPROVAL_SNAPSHOT_MISMATCH');
 validateBudgetCapStrict(p.budget_cap);
 // Strict inequality: store_now >= expires_at (including exact equality ==) is EXPIRED.
 if(typeof p.expires_at!=='number'||!Number.isInteger(p.expires_at)||params.nowSec>=p.expires_at){
  throw Error('APPROVAL_EXPIRED');
 }
 if(typeof p.nonce!=='string'||!p.nonce)throw Error('APPROVAL_MALFORMED');

 return p as unknown as SystemAuditApprovalPayload;
}

function defaultStoreDir():string{
 if(process.env.GLOW_SYSTEM_AUDIT_STORE_DIR?.trim())return process.env.GLOW_SYSTEM_AUDIT_STORE_DIR.trim();
 if(process.env.GLOW_STATE_DIR?.trim())return path.join(process.env.GLOW_STATE_DIR.trim(),'system-audit-schema13');
 return path.join(os.tmpdir(),'glow-system-audit-schema13');
}

function defaultTrustedIssuers():Record<string,string>{
 const raw=process.env.GLOW_SYSTEM_AUDIT_TRUSTED_ISSUERS_JSON?.trim();
 if(!raw)return {};
 try{
  const parsed=JSON.parse(raw);
  if(parsed&&typeof parsed==='object'&&!Array.isArray(parsed)){
   const out:Record<string,string>={};
   for(const [k,v] of Object.entries(parsed)){
    if(typeof v==='string'&&v.length>0)out[k]=v;
   }
   return out;
  }
 }catch{
  return {};
 }
 return {};
}

function isBusyError(err:unknown):boolean{
 const msg=(err instanceof Error?err.message:String(err)).toLowerCase();
 return msg.includes('database is locked')||msg.includes('sqlite_busy')||msg.includes('busy')||msg.includes('database table is locked');
}

function isCorruptOrUnreadableError(err:unknown):boolean{
 const msg=(err instanceof Error?err.message:String(err)).toLowerCase();
 return (
  msg.includes('file is not a database')||
  msg.includes('database disk image is malformed')||
  msg.includes('sqlite_corrupt')||
  msg.includes('sqlite_notadb')||
  msg.includes('unable to open database')||
  msg.includes('eacces')||
  msg.includes('eperm')||
  msg.includes('malformed')||
  msg.includes('corrupt')
 );
}

function mapSqliteError(err:unknown):Error{
 if(err instanceof Error){
  if(
   err.message==='BUSY'||
   err.message==='RECONCILIATION_REQUIRED'||
   err.message==='IDEMPOTENCY_CONFLICT'||
   err.message==='BUSINESS_KEY_CONFLICT'||
   err.message==='INVALID_BUDGET_CAP'||
   err.message==='RECEIPT_NOT_FOUND'||
   err.message==='RECEIPT_FORBIDDEN'||
   err.message.startsWith('APPROVAL_')
  )return err;
 }
 if(isBusyError(err))return Error('BUSY');
 if(isCorruptOrUnreadableError(err))return Error('RECONCILIATION_REQUIRED');
 const msg=err instanceof Error?err.message:String(err);
 if(msg.includes('UNIQUE constraint failed')){
  if(msg.includes('idempotency_key'))return Error('IDEMPOTENCY_CONFLICT');
  if(msg.includes('business_key'))return Error('BUSINESS_KEY_CONFLICT');
  return Error('RECONCILIATION_REQUIRED');
 }
 return Error('RECONCILIATION_REQUIRED');
}

function splitToolInput(raw:unknown):SystemAuditEnvelope{
 if(!raw||typeof raw!=='object'||Array.isArray(raw))return {report:raw};
 const rec=raw as Record<string,unknown>;
 if('idempotency_key' in rec||'approval_token' in rec||'connector_options' in rec){
  const {idempotency_key,approval_token,connector_options,...report}=rec;
  return {
   report,
   idempotency_key,
   approval_token,
   connector_options:connector_options as SystemAuditEnvelope['connector_options']
  };
 }
 return {report:raw};
}

const SCHEMA_SQL=`
CREATE TABLE IF NOT EXISTS audit_records (
 job_id TEXT PRIMARY KEY,
 request_id TEXT NOT NULL UNIQUE,
 audit_id TEXT NOT NULL UNIQUE,
 actor_id TEXT NOT NULL,
 operation TEXT NOT NULL,
 idempotency_key TEXT NOT NULL,
 business_key TEXT NOT NULL,
 snapshot_hash TEXT NOT NULL,
 payload_hash TEXT NOT NULL,
 report_json TEXT NOT NULL,
 state TEXT NOT NULL CHECK (state = 'delivered'),
 created_at INTEGER NOT NULL,
 UNIQUE (actor_id, operation, idempotency_key),
 UNIQUE (actor_id, operation, business_key)
);
CREATE TABLE IF NOT EXISTS audit_receipts (
 receipt_ref TEXT PRIMARY KEY,
 job_id TEXT NOT NULL UNIQUE,
 audit_id TEXT NOT NULL UNIQUE,
 actor_id TEXT NOT NULL,
 operation TEXT NOT NULL,
 idempotency_key TEXT NOT NULL,
 business_key TEXT NOT NULL,
 snapshot_hash TEXT NOT NULL,
 payload_hash TEXT NOT NULL,
 receipt_json TEXT NOT NULL,
 committed_at INTEGER NOT NULL,
 FOREIGN KEY (job_id) REFERENCES audit_records(job_id) ON DELETE RESTRICT,
 UNIQUE (actor_id, operation, idempotency_key),
 UNIQUE (actor_id, operation, business_key)
);
`;

class SystemAuditSqliteStore{
 readonly dir:string;
 readonly dbPath:string;
 readonly busyTimeoutMs:number;
 readonly testNowSeconds?:()=>number;

 constructor(params:{dir:string;dbPath:string;busyTimeoutMs:number;testNowSeconds?:()=>number}){
  this.dir=params.dir;
  this.dbPath=params.dbPath;
  this.busyTimeoutMs=params.busyTimeoutMs;
  this.testNowSeconds=params.testNowSeconds;
 }

 private clockExpr():string{
  return this.testNowSeconds?'store_clock_now()':"unixepoch('now')";
 }

 open(initSchema:boolean):DatabaseSync{
  try{
   mkdirSync(this.dir,{recursive:true});
   try{
    const st=statSync(this.dbPath);
    if(!st.isFile())throw Error('RECONCILIATION_REQUIRED');
   }catch(e){
    const code=(e as NodeJS.ErrnoException)?.code;
    if(code!=='ENOENT')throw e;
   }
   const db=new DatabaseSync(this.dbPath);
   try{
    db.exec(`PRAGMA busy_timeout = ${Math.max(0,Math.floor(this.busyTimeoutMs))};`);
    if(this.testNowSeconds){
     const fn=this.testNowSeconds;
     db.function('store_clock_now',{deterministic:false},()=>Math.floor(fn()));
    }
    if(initSchema){
     db.exec('PRAGMA journal_mode = WAL;');
     db.exec('PRAGMA synchronous = FULL;');
     db.exec('PRAGMA foreign_keys = ON;');
     db.exec(SCHEMA_SQL);
    }else{
     db.exec('PRAGMA foreign_keys = ON;');
    }
    return db;
   }catch(inner){
    try{db.close();}catch{/* ignore */}
    throw inner;
   }
  }catch(err){
   throw mapSqliteError(err);
  }
 }

 storeNow(db:DatabaseSync):number{
  const row=db.prepare(`SELECT ${this.clockExpr()} AS now_sec`).get() as {now_sec?:unknown}|undefined;
  const v=row?.now_sec;
  if(typeof v!=='number'||!Number.isInteger(v))throw Error('RECONCILIATION_REQUIRED');
  return v;
 }

 assertConsistentCounts(db:DatabaseSync):{audit_rows:number;receipt_rows:number}{
  const a=db.prepare('SELECT COUNT(*) AS c FROM audit_records').get() as {c:number};
  const r=db.prepare('SELECT COUNT(*) AS c FROM audit_receipts').get() as {c:number};
  if(a.c!==r.c)throw Error('RECONCILIATION_REQUIRED');
  return {audit_rows:a.c,receipt_rows:r.c};
 }

 rowCounts():{audit_rows:number;receipt_rows:number}{
  const db=this.open(false);
  try{
   const a=db.prepare('SELECT COUNT(*) AS c FROM audit_records').get() as {c:number};
   const r=db.prepare('SELECT COUNT(*) AS c FROM audit_receipts').get() as {c:number};
   return {audit_rows:Number(a.c),receipt_rows:Number(r.c)};
  }catch(err){
   if(String(err).includes('no such table'))return {audit_rows:0,receipt_rows:0};
   throw mapSqliteError(err);
  }finally{
   try{db.close();}catch{/* ignore */}
  }
 }

 diskCounts(){
  const {audit_rows,receipt_rows}=this.rowCounts();
  return {
   jobs_count:audit_rows,
   idem_keys_count:audit_rows,
   business_keys_count:audit_rows,
   receipts_count:receipt_rows,
   audits_count:audit_rows
  };
 }

 getClockExpr():string{
  return this.clockExpr();
 }
}

type Write=(subject:string,request:WebRequestType,actor:ReturnType<typeof evidenceAdmissionActor>)=>Promise<WebResponseType>;

export function createSystemAuditExecutor(_write:Write,options:SystemAuditExecutorOptions={}){
 const dir=options.storeDir??defaultStoreDir();
 const dbPath=options.dbPath??path.join(dir,'system-audit.sqlite');
 const store=new SystemAuditSqliteStore({
  dir,
  dbPath,
  busyTimeoutMs:options.busyTimeoutMs??SYSTEM_AUDIT_BUSY_TIMEOUT_MS,
  testNowSeconds:options.testNowSeconds
 });
 const getIssuers=()=>options.trustedIssuers??defaultTrustedIssuers();
 const hooks=options.hooks;

 const execute=async(auth:AcceptanceAuth|undefined,raw:unknown):Promise<WebResponseType&{schema13_receipt:SystemAuditReceipt;replayed:boolean}>=>{
  const env=splitToolInput(raw);
  const report=SystemAuditSchema.parse(env.report);

  const rawIdem=env.idempotency_key;
  if(typeof rawIdem!=='string'||!rawIdem.trim()||rawIdem.trim().length>200){
   throw Error('IDEMPOTENCY_KEY_REQUIRED');
  }
  const idempotencyKey=rawIdem.trim();

  const rawOpts=env.connector_options??{};
  if(typeof rawOpts!=='object'||rawOpts===null||Array.isArray(rawOpts)){
   throw Error('INVALID_CONNECTOR_OPTIONS');
  }
  const allowedOptKeys=new Set(['budget_cap','budget_cap_reason','custody','metadata']);
  for(const k of Object.keys(rawOpts)){
   if(!allowedOptKeys.has(k))throw Error('UNKNOWN_CONNECTOR_OPTION');
  }
  // Strict budget_cap === int(0) check BEFORE touching SQLite.
  const budgetCap=validateBudgetCapStrict(rawOpts.budget_cap===undefined?0:rawOpts.budget_cap);
  const effectful={
   budget_cap:budgetCap,
   budget_cap_reason:(rawOpts.budget_cap_reason??'zero-credit-pilot').trim()||'zero-credit-pilot',
   custody:(rawOpts.custody??'LOCAL_ISOLATED_SANDBOX').trim()||'LOCAL_ISOLATED_SANDBOX'
  };
  if(rawOpts.metadata!==undefined)ConnectorMetadataSchema.parse(rawOpts.metadata);

  // Preliminary auth check (never trusts stale clock for commit; re-checked inside BEGIN IMMEDIATE against SQLite clock).
  const initialNow=options.testNowSeconds?Math.floor(options.testNowSeconds()):Math.floor(Date.now()/1000);
  const initialIdentity=evidenceAdmissionActor(auth,initialNow);
  const snapshotHash=computeSystemAuditSnapshotHash(report);
  const businessKey=computeBusinessKey(initialIdentity.actor_id,report);
  const payloadHash=computePayloadHash(initialIdentity.actor_id,report,effectful);

  let db:DatabaseSync|null=null;
  let inTx=false;
  try{
   db=store.open(true);
   hooks?.beforeBeginImmediate?.();
   db.exec('BEGIN IMMEDIATE;');
   inTx=true;

   // Verify DB consistency inside write lock before any decision.
   store.assertConsistentCounts(db);

   // Step 1: Check existing durable records FIRST so replay/reconciliation works even after approval expiry.
   const existingByIdem=db.prepare(`
    SELECT a.job_id,a.payload_hash,a.actor_id,r.receipt_ref,r.receipt_json
    FROM audit_records a
    LEFT JOIN audit_receipts r ON r.job_id = a.job_id
    WHERE a.actor_id = ? AND a.operation = ? AND a.idempotency_key = ?
   `).get(initialIdentity.actor_id,SYSTEM_AUDIT_OPERATION,idempotencyKey) as {
    job_id:string;payload_hash:string;actor_id:string;receipt_ref:string|null;receipt_json:string|null;
   }|undefined;

   if(existingByIdem){
    if(existingByIdem.payload_hash!==payloadHash||existingByIdem.actor_id!==initialIdentity.actor_id){
     throw Error('IDEMPOTENCY_CONFLICT');
    }
    if(!existingByIdem.receipt_ref||!existingByIdem.receipt_json){
     throw Error('RECONCILIATION_REQUIRED');
    }
    const receipt=JSON.parse(existingByIdem.receipt_json) as SystemAuditReceipt;
    if(receipt.receipt_hash!==existingByIdem.receipt_ref){
     throw Error('RECONCILIATION_REQUIRED');
    }
    db.exec('COMMIT;');
    inTx=false;
    return {...receipt.backend_response,schema13_receipt:receipt,replayed:true};
   }

   const existingByBiz=db.prepare(`
    SELECT job_id FROM audit_records
    WHERE actor_id = ? AND operation = ? AND business_key = ?
   `).get(initialIdentity.actor_id,SYSTEM_AUDIT_OPERATION,businessKey) as {job_id:string}|undefined;
   if(existingByBiz){
    throw Error('BUSINESS_KEY_CONFLICT');
   }

   // Step 2: Re-verify actor & approval against the SQLite store clock INSIDE BEGIN IMMEDIATE.
   const storeNow=store.storeNow(db);
   const actorNow=evidenceAdmissionActor(auth,storeNow);
   const approval=verifySystemAuditApproval({
    token:env.approval_token,
    trustedIssuers:getIssuers(),
    expectedActorId:actorNow.actor_id,
    expectedOperation:SYSTEM_AUDIT_OPERATION,
    expectedScope:report.scope,
    expectedSnapshotHash:snapshotHash,
    nowSec:storeNow
   });

   hooks?.beforeWriteStatement?.();

   const jobId=`job-${sha256Hex(idempotencyKey+':'+payloadHash).slice(0,12)}`;
   const requestId=deterministicUuid(jobId);
   const auditId=deterministicAuditId(jobId);
   const backendResponse:WebResponseType={
    request_id:requestId,
    status:'accepted',
    exposure:'MODEL_SESSION_PRIVATE',
    result:{payload:{audit_id:auditId}},
    public_evidence:[],
    errors:[]
   };

   const clockExpr=store.getClockExpr();

   // Step 3: SQL INSERT statement ITSELF enforces expiration against the store clock:
   // store_now < approval.expires_at (exact equality == is EXPIRED and inserts 0 rows!).
   const insertAudit=db.prepare(`
    INSERT INTO audit_records (
     job_id,request_id,audit_id,actor_id,operation,
     idempotency_key,business_key,snapshot_hash,payload_hash,
     report_json,state,created_at
    )
    SELECT ?,?,?,?,?,?,?,?,?,?,'delivered',${clockExpr}
    WHERE ${clockExpr} < ?
   `).run(
    jobId,
    requestId,
    auditId,
    actorNow.actor_id,
    SYSTEM_AUDIT_OPERATION,
    idempotencyKey,
    businessKey,
    snapshotHash,
    payloadHash,
    canonicalize(report),
    approval.expires_at
   );

   if(Number(insertAudit.changes)!==1){
    throw Error('APPROVAL_EXPIRED');
   }

   const committedRow=db.prepare('SELECT created_at FROM audit_records WHERE job_id = ?').get(jobId) as {created_at:number};
   const receiptBody={
    schema_version:SYSTEM_AUDIT_SCHEMA_VERSION,
    tool:SYSTEM_AUDIT_OPERATION,
    job_id:jobId,
    request_id:requestId,
    audit_id:auditId,
    idempotency_key:idempotencyKey,
    business_key:businessKey,
    snapshot_hash:snapshotHash,
    payload_hash:payloadHash,
    actor_id:actorNow.actor_id,
    approval_issuer:approval.issuer,
    approval_nonce:approval.nonce,
    approval_expires_at:approval.expires_at,
    connector_effectful:effectful,
    cost:0 as const,
    charges:0 as const,
    credits_used:0 as const,
    finding_verification:SYSTEM_AUDIT_FINDING_VERIFICATION,
    storage_engine:'sqlite' as const,
    transaction_mode:'BEGIN_IMMEDIATE' as const,
    network_isolation:networkIsolationClaim(),
    backend_response:backendResponse
   };
   const receiptHash=sha256Hex(canonicalize(receiptBody));
   const receipt:SystemAuditReceipt={
    ...receiptBody,
    receipt_ref:receiptHash,
    receipt_hash:receiptHash,
    committed_at:committedRow.created_at
   };

   // Insert durable receipt in the EXACT SAME transaction as the audit record.
   const insertReceipt=db.prepare(`
    INSERT INTO audit_receipts (
     receipt_ref,job_id,audit_id,actor_id,operation,
     idempotency_key,business_key,snapshot_hash,payload_hash,
     receipt_json,committed_at
    ) VALUES (?,?,?,?,?,?,?,?,?,?,?)
   `).run(
    receiptHash,
    jobId,
    auditId,
    actorNow.actor_id,
    SYSTEM_AUDIT_OPERATION,
    idempotencyKey,
    businessKey,
    snapshotHash,
    payloadHash,
    JSON.stringify(receipt),
    committedRow.created_at
   );
   if(Number(insertReceipt.changes)!==1){
    throw Error('RECONCILIATION_REQUIRED');
   }

   hooks?.beforeCommit?.();
   db.exec('COMMIT;');
   inTx=false;

   hooks?.afterCommitBeforeResponse?.();
   return {...backendResponse,schema13_receipt:receipt,replayed:false};
  }catch(err){
   if(db&&inTx){
    try{db.exec('ROLLBACK;');}catch{/* ignore */}
    inTx=false;
   }
   throw mapSqliteError(err);
  }finally{
   if(db){
    try{db.close();}catch{/* ignore */}
   }
  }
 };

 const lookupReceipt=(auth:AcceptanceAuth|undefined,query:z.infer<typeof GetSystemAuditSchema>):SystemAuditReceipt=>{
  const nowSec=options.testNowSeconds?Math.floor(options.testNowSeconds()):Math.floor(Date.now()/1000);
  const identity=evidenceAdmissionActor(auth,nowSec);
  const parsed=GetSystemAuditSchema.parse(query);
  const db=store.open(false);
  try{
   let row:{receipt_json:string;actor_id:string}|undefined;
   if(parsed.receipt_ref){
    row=db.prepare('SELECT receipt_json,actor_id FROM audit_receipts WHERE receipt_ref = ?').get(parsed.receipt_ref) as {receipt_json:string;actor_id:string}|undefined;
   }else if(parsed.audit_id){
    row=db.prepare('SELECT receipt_json,actor_id FROM audit_receipts WHERE audit_id = ?').get(parsed.audit_id) as {receipt_json:string;actor_id:string}|undefined;
   }else if(parsed.idempotency_key){
    row=db.prepare('SELECT receipt_json,actor_id FROM audit_receipts WHERE operation = ? AND idempotency_key = ?').get(SYSTEM_AUDIT_OPERATION,parsed.idempotency_key) as {receipt_json:string;actor_id:string}|undefined;
   }else if(parsed.job_id){
    row=db.prepare('SELECT receipt_json,actor_id FROM audit_receipts WHERE job_id = ?').get(parsed.job_id) as {receipt_json:string;actor_id:string}|undefined;
   }
   if(!row)throw Error('RECEIPT_NOT_FOUND');
   if(row.actor_id!==identity.actor_id)throw Error('RECEIPT_FORBIDDEN');
   return JSON.parse(row.receipt_json) as SystemAuditReceipt;
  }catch(err){
   if(String(err).includes('no such table'))throw Error('RECEIPT_NOT_FOUND');
   throw mapSqliteError(err);
  }finally{
   try{db.close();}catch{/* ignore */}
  }
 };

 return Object.assign(execute,{
  lookupReceipt,
  rowCounts:()=>store.rowCounts(),
  diskCounts:()=>store.diskCounts(),
  storeDir:store.dir,
  dbPath:store.dbPath
 });
}

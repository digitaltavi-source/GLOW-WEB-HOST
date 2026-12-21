import {createHash,createHmac,randomBytes,timingSafeEqual} from 'node:crypto';
import {closeSync,existsSync,fsyncSync,mkdirSync,openSync,readFileSync,renameSync,unlinkSync,writeFileSync} from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import * as z from 'zod/v4';
import {evidenceAdmissionActor} from './evidence-admission.js';
import type {AcceptanceAuth} from './phase-acceptance.js';
import type {WebRequestType,WebResponseType} from './contracts.js';

export const SYSTEM_AUDIT_SCHEMA_VERSION='1.3' as const;
export const SYSTEM_AUDIT_OPERATION='glow_report_system_audit' as const;
export const SYSTEM_AUDIT_FINDING_VERIFICATION='REPORTER_SUPPLIED' as const;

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
 audit_id:string|null;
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
 network_isolation:{status:'unmeasured';verified:false;measured_in_this_run:false};
 backend_response:WebResponseType;
 committed_at:number;
}

interface StoredJob{
 schema_version:'1.3';
 tool:'glow_report_system_audit';
 job_id:string;
 request_id:string;
 actor_id:string;
 idempotency_key:string;
 business_key:string;
 snapshot_hash:string;
 payload_hash:string;
 state:'in_flight'|'pending_reconcile'|'delivered'|'reconciliation_required';
 receipt_ref:string|null;
 audit_id:string|null;
 pending_reason?:string|null;
 created_at:number;
 updated_at?:number;
}

interface StoreState{
 schema_version:'1.3';
 jobs:Record<string,StoredJob>;
 idem_keys:Record<string,string>;
 business_keys:Record<string,string>;
 receipts:Record<string,SystemAuditReceipt>;
 audit_to_receipt:Record<string,string>;
}

export interface SystemAuditExecutorOptions{
 storeDir?:string;
 trustedIssuers?:Record<string,string>;
 now?:()=>number;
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
 if(p.actor_id!==params.expectedActorId)throw Error('APPROVAL_ACTOR_MISMATCH');
 if(p.snapshot_hash!==params.expectedSnapshotHash)throw Error('APPROVAL_SNAPSHOT_MISMATCH');
 validateBudgetCapStrict(p.budget_cap);
 if(typeof p.expires_at!=='number'||!Number.isInteger(p.expires_at)||p.expires_at<=params.nowSec){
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

function fsyncDir(dir:string):void{
 try{
  const fd=openSync(dir,'r');
  try{fsyncSync(fd);}finally{closeSync(fd);}
 }catch{
  // ignore if platform disallows directory fsync
 }
}

function atomicWriteJson(filePath:string,value:unknown):void{
 const dir=path.dirname(filePath);
 mkdirSync(dir,{recursive:true});
 const tmp=path.join(dir,`.${path.basename(filePath)}.${process.pid}.${randomBytes(6).toString('hex')}.partial`);
 const bytes=Buffer.from(JSON.stringify(value,null,2)+'\n','utf8');
 const fd=openSync(tmp,'wx',0o600);
 try{
  writeFileSync(fd,bytes);
  fsyncSync(fd);
 }finally{
  closeSync(fd);
 }
 renameSync(tmp,filePath);
 fsyncDir(dir);
}

function emptyStore():StoreState{
 return {
  schema_version:SYSTEM_AUDIT_SCHEMA_VERSION,
  jobs:{},
  idem_keys:{},
  business_keys:{},
  receipts:{},
  audit_to_receipt:{}
 };
}

class SystemAuditReceiptStore{
 readonly dir:string;
 readonly storePath:string;
 readonly lockPath:string;

 constructor(dir:string){
  this.dir=dir;
  this.storePath=path.join(dir,'store.json');
  this.lockPath=path.join(dir,'store.json.lock');
 }

 read():StoreState{
  if(!existsSync(this.storePath))return emptyStore();
  return JSON.parse(readFileSync(this.storePath,'utf8')) as StoreState;
 }

 diskCounts(){
  const d=this.read();
  return {
   jobs_count:Object.keys(d.jobs).length,
   idem_keys_count:Object.keys(d.idem_keys).length,
   business_keys_count:Object.keys(d.business_keys).length,
   receipts_count:Object.keys(d.receipts).length,
   audits_count:Object.keys(d.audit_to_receipt).length
  };
 }

 async withLock<T>(fn:(state:StoreState,commit:(next:StoreState)=>void)=>Promise<T>):Promise<T>{
  mkdirSync(this.dir,{recursive:true});
  const deadline=Date.now()+5000;
  let fd:number|null=null;
  const tryReclaimStaleLock=():boolean=>{
   try{
    const raw=readFileSync(this.lockPath,'utf8').trim();
    if(!raw)return false;
    const parsed=JSON.parse(raw) as {pid?:unknown};
    const pid=typeof parsed?.pid==='number'&&Number.isInteger(parsed.pid)&&parsed.pid>0?parsed.pid:null;
    if(pid===null||pid===process.pid)return false;
    try{
     process.kill(pid,0);
     return false; // Owner PID is alive (or exists with EPERM).
    }catch(sigErr){
     if((sigErr as NodeJS.ErrnoException)?.code!=='ESRCH')return false;
    }
    unlinkSync(this.lockPath);
    return true;
   }catch{
    return false;
   }
  };
  while(fd===null){
   try{
    fd=openSync(this.lockPath,'wx',0o600);
    writeFileSync(fd,JSON.stringify({pid:process.pid,created_at:Date.now()})+'\n','utf8');
    fsyncSync(fd);
   }catch(err){
    if(fd!==null){
     try{closeSync(fd);}catch{/* ignore */}
     try{unlinkSync(this.lockPath);}catch{/* ignore */}
     fd=null;
    }
    const code=(err as NodeJS.ErrnoException)?.code;
    if(code!=='EEXIST')throw err;
    if(tryReclaimStaleLock())continue;
    if(Date.now()>=deadline)throw Error('SYSTEM_AUDIT_LOCK_TIMEOUT');
    await new Promise(r=>setTimeout(r,10));
   }
  }
  try{
   let current=this.read();
   const commit=(next:StoreState)=>{
    atomicWriteJson(this.storePath,next);
    current=next;
   };
   return await fn(current,commit);
  }finally{
   try{closeSync(fd);}catch{/* ignore */}
   try{unlinkSync(this.lockPath);}catch{/* ignore */}
  }
 }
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

type Write=(subject:string,request:WebRequestType,actor:ReturnType<typeof evidenceAdmissionActor>,beforeEffectGuard?:()=>void)=>Promise<WebResponseType>;

export function createSystemAuditExecutor(write:Write,options:SystemAuditExecutorOptions={}){
 const store=new SystemAuditReceiptStore(options.storeDir??defaultStoreDir());
 const getIssuers=()=>options.trustedIssuers??defaultTrustedIssuers();
 const nowFn=options.now??(()=>Math.floor(Date.now()/1000));
 let inFlight=0;

 const execute=async(auth:AcceptanceAuth|undefined,raw:unknown):Promise<WebResponseType&{schema13_receipt:SystemAuditReceipt;replayed:boolean}>=>{
  const nowSec=nowFn();
  const identity=evidenceAdmissionActor(auth,nowSec);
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
  // Strict budget_cap === int(0) check BEFORE touching locks or disk.
  const budgetCap=validateBudgetCapStrict(rawOpts.budget_cap===undefined?0:rawOpts.budget_cap);
  const effectful={
   budget_cap:budgetCap,
   budget_cap_reason:(rawOpts.budget_cap_reason??'zero-credit-pilot').trim()||'zero-credit-pilot',
   custody:(rawOpts.custody??'LOCAL_ISOLATED_SANDBOX').trim()||'LOCAL_ISOLATED_SANDBOX'
  };
  if(rawOpts.metadata!==undefined)ConnectorMetadataSchema.parse(rawOpts.metadata);

  const snapshotHash=computeSystemAuditSnapshotHash(report);
  const businessKey=computeBusinessKey(identity.actor_id,report);
  const payloadHash=computePayloadHash(identity.actor_id,report,effectful);

  if(inFlight>=4)throw Error('SYSTEM_AUDIT_BACKPRESSURE');
  inFlight++;
  try{
   return await store.withLock(async(state,commit)=>{
    // P1-01: Check existing durable records FIRST so replay/reconciliation works even after approval expiry.
    const existingJobId=state.idem_keys[idempotencyKey];
    if(existingJobId){
     const existingJob=state.jobs[existingJobId];
     if(!existingJob)throw Error('RECONCILIATION_REQUIRED');
     if(existingJob.payload_hash!==payloadHash||existingJob.actor_id!==identity.actor_id){
      throw Error('IDEMPOTENCY_CONFLICT');
     }
     if(existingJob.state==='delivered'&&existingJob.receipt_ref){
      const receipt=state.receipts[existingJob.receipt_ref];
      if(!receipt||receipt.receipt_hash!==existingJob.receipt_ref)throw Error('RECONCILIATION_REQUIRED');
      return {...receipt.backend_response,schema13_receipt:receipt,replayed:true};
     }
     throw Error('RECONCILIATION_REQUIRED');
    }

    const existingBizJobId=state.business_keys[businessKey];
    if(existingBizJobId){
     const bizJob=state.jobs[existingBizJobId];
     if(!bizJob||bizJob.state!=='delivered'){
      throw Error('RECONCILIATION_REQUIRED');
     }
     throw Error('BUSINESS_KEY_CONFLICT');
    }

    // Canonical authorization guard (Gap #2 kaizen): evaluates fresh clock, OAuth actor,
    // and scoped HMAC approval (operation, actor, snapshot_hash, strict budget_cap===0, expires_at).
    const assertAuthorizedAt=()=>{
     const ts=nowFn();
     const verifiedActor=evidenceAdmissionActor(auth,ts);
     const verifiedApproval=verifySystemAuditApproval({
      token:env.approval_token,
      trustedIssuers:getIssuers(),
      expectedActorId:verifiedActor.actor_id,
      expectedOperation:SYSTEM_AUDIT_OPERATION,
      expectedSnapshotHash:snapshotHash,
      nowSec:ts
     });
     return {ts,verifiedActor,verifiedApproval};
    };

    // Check #1: Before persisting in_flight intent (failure leaves 0 disk changes).
    const preIntent=assertAuthorizedAt();

    const jobId=`job-${sha256Hex(idempotencyKey+':'+payloadHash).slice(0,12)}`;
    const requestId=deterministicUuid(jobId);

    // Invariant #1: Persist atomic durable in_flight intent on disk BEFORE invoking writer.
    // If the process stops (incl. SIGKILL) or response is lost after writer executes and before
    // receipt commit, any resend/restart sees this record and holds for reconciliation.
    const inFlightJob:StoredJob={
     schema_version:SYSTEM_AUDIT_SCHEMA_VERSION,
     tool:SYSTEM_AUDIT_OPERATION,
     job_id:jobId,
     request_id:requestId,
     actor_id:preIntent.verifiedActor.actor_id,
     idempotency_key:idempotencyKey,
     business_key:businessKey,
     snapshot_hash:snapshotHash,
     payload_hash:payloadHash,
     state:'in_flight',
     receipt_ref:null,
     audit_id:null,
     pending_reason:'writer_dispatch_in_flight',
     created_at:preIntent.ts,
     updated_at:preIntent.ts
    };
    const inFlightState:StoreState={
     schema_version:SYSTEM_AUDIT_SCHEMA_VERSION,
     jobs:{...state.jobs,[jobId]:inFlightJob},
     idem_keys:{...state.idem_keys,[idempotencyKey]:jobId},
     business_keys:{...state.business_keys,[businessKey]:jobId},
     receipts:state.receipts,
     audit_to_receipt:state.audit_to_receipt
    };
    commit(inFlightState);

    // Check #2 (Gap #2 kaizen): Re-verify IMMEDIATELY AFTER in_flight fsync completes and
    // BEFORE entering/invoking the writer. Guaranteed 0 writer effect has occurred if this fails,
    // so atomically roll back the un-dispatched in_flight intent and leave 0/0/0/0/0 on disk.
    let preEffect:{ts:number;verifiedActor:ReturnType<typeof evidenceAdmissionActor>;verifiedApproval:SystemAuditApprovalPayload};
    try{
     preEffect=assertAuthorizedAt();
    }catch(preEffectErr){
     commit(state);
     throw preEffectErr;
    }

    const nowAtWritePoint=preEffect.ts;
    const actorAtWritePoint=preEffect.verifiedActor;
    const approval=preEffect.verifiedApproval;
    const actor={...actorAtWritePoint,authority_scopes:['ADMIT_SYSTEM_AUDIT']};
    const request:WebRequestType={
     request_id:requestId,
     operation:'next_factory_control',
     role:'unspecified',
     locale:'vi-VN',
     input:{action:'register_system_audit',args:report}
    };

    const beforeEffectGuard=()=>{assertAuthorizedAt();};
    let backendResponse:WebResponseType;
    try{
     // Once write(...) is entered, NEVER roll back on error/timeout/crash: always preserve
     // in_flight / pending_reconcile for reconciliation with 0 duplicate writes.
     backendResponse=await write(String(auth!.extra!.sub),request,actor,beforeEffectGuard);
    }catch(writeErr){
     // Post-intent writer error/timeout/lost-response: NEVER roll back to missing.
     // Persist pending_reconcile so subsequent calls hold for reconciliation with 0 duplicate effects.
     const reason=writeErr instanceof Error?writeErr.message:String(writeErr);
     commit({
      ...inFlightState,
      jobs:{
       ...inFlightState.jobs,
       [jobId]:{
        ...inFlightJob,
        state:'pending_reconcile',
        pending_reason:`writer_error_or_lost_response:${reason.slice(0,200)}`,
        updated_at:nowFn()
       }
      }
     });
     throw Error('RECONCILIATION_REQUIRED');
    }

    const payloadObj=(backendResponse.result?.payload??null) as Record<string,unknown>|null;
    const auditId=typeof payloadObj?.audit_id==='string'?payloadObj.audit_id:null;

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
     actor_id:actorAtWritePoint.actor_id,
     approval_issuer:approval.issuer,
     approval_nonce:approval.nonce,
     approval_expires_at:approval.expires_at,
     connector_effectful:effectful,
     cost:0 as const,
     charges:0 as const,
     credits_used:0 as const,
     finding_verification:SYSTEM_AUDIT_FINDING_VERIFICATION,
     network_isolation:networkIsolationClaim(),
     backend_response:backendResponse
    };
    const receiptHash=sha256Hex(canonicalize(receiptBody));
    const receipt:SystemAuditReceipt={
     ...receiptBody,
     receipt_ref:receiptHash,
     receipt_hash:receiptHash,
     committed_at:nowAtWritePoint
    };

    const next:StoreState={
     schema_version:SYSTEM_AUDIT_SCHEMA_VERSION,
     jobs:{
      ...inFlightState.jobs,
      [jobId]:{
       ...inFlightJob,
       state:'delivered',
       receipt_ref:receiptHash,
       audit_id:auditId,
       pending_reason:null,
       updated_at:nowAtWritePoint
      }
     },
     idem_keys:inFlightState.idem_keys,
     business_keys:inFlightState.business_keys,
     receipts:{...inFlightState.receipts,[receiptHash]:receipt},
     audit_to_receipt:auditId?{...inFlightState.audit_to_receipt,[auditId]:receiptHash}:inFlightState.audit_to_receipt
    };
    try{
     commit(next);
    }catch(commitErr){
     const reason=commitErr instanceof Error?commitErr.message:String(commitErr);
     try{
      commit({
       ...inFlightState,
       jobs:{
        ...inFlightState.jobs,
        [jobId]:{
         ...inFlightJob,
         state:'pending_reconcile',
         pending_reason:`receipt_commit_failed:${reason.slice(0,200)}`,
         updated_at:nowFn()
        }
       }
      });
     }catch{
      // Durable in_flight record is already persisted on disk; caller must reconcile.
     }
     throw Error('RECONCILIATION_REQUIRED');
    }
    return {...backendResponse,schema13_receipt:receipt,replayed:false};
   });
  }finally{
   inFlight--;
  }
 };

 const lookupReceipt=(auth:AcceptanceAuth|undefined,query:z.infer<typeof GetSystemAuditSchema>):SystemAuditReceipt=>{
  const identity=evidenceAdmissionActor(auth,nowFn());
  const parsed=GetSystemAuditSchema.parse(query);
  const state=store.read();
  let ref:string|undefined;
  if(parsed.receipt_ref)ref=parsed.receipt_ref;
  else if(parsed.audit_id)ref=state.audit_to_receipt[parsed.audit_id];
  else if(parsed.idempotency_key){
   const jid=state.idem_keys[parsed.idempotency_key];
   ref=jid?state.jobs[jid]?.receipt_ref??undefined:undefined;
  }else if(parsed.job_id){
   ref=state.jobs[parsed.job_id]?.receipt_ref??undefined;
  }
  if(!ref)throw Error('RECEIPT_NOT_FOUND');
  const receipt=state.receipts[ref];
  if(!receipt)throw Error('RECEIPT_NOT_FOUND');
  if(receipt.actor_id!==identity.actor_id)throw Error('RECEIPT_FORBIDDEN');
  return receipt;
 };

 return Object.assign(execute,{
  lookupReceipt,
  diskCounts:()=>store.diskCounts(),
  storeDir:store.dir
 });
}

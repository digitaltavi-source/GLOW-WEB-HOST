<?php
// GLOW Hau Ky 4-Lock Isolated Candidate Gateway v2.1 —
// Server-Side 3-Principal Separation, Strict Approval Binding, Sender-Bound /status & Replay Isolation.
// Sandbox isolated route ONLY (/glow-gateway-4locks/). Never overwrites /glow-gateway/.
// Zero tokens, signatures, cookies, secrets, or token hashes persisted in state/audit_log/responses.
declare(strict_types=1);
header('Content-Type: application/json; charset=utf-8');
header('X-Content-Type-Options: nosniff');
header('Cache-Control: no-store');

$CONTRACT = 'glow-staging-1.0.0';
$FACTORIES = ['hau-ky'];
$STEPS_BY_FACTORY = [
    'hau-ky' => ['HAU_KY_PROPOSE', 'HAU_KY_GET_PROJECT', 'HAU_KY_FACTORY_SUBMIT', 'HAU_KY_FACTORY_RENDER'],
];
$ALLOWLIST = ['proj-d8701b44ad06'];
$HOME = dirname(__DIR__, 4); // public_html/glow-gateway-4locks -> account home
$SECRET_FILE = getenv('GLOW_GATEWAY_SECRET_FILE') ?: ($HOME . '/.glow-gateway-secret');
$STATE_DIR = getenv('GLOW_GATEWAY_4LOCKS_STATE_DIR') ?: ($HOME . '/.glow-gateway-4locks-state');
$STATE_FILE = $STATE_DIR . '/state.json';
$PRINCIPALS_FILE = getenv('GLOW_GATEWAY_4LOCKS_PRINCIPALS_FILE') ?: ($HOME . '/.glow-gateway-4locks-principals.json');
$RENDER_DISABLED = (getenv('GLOW_GATEWAY_4LOCKS_RENDER_DISABLED') === '1');

function out(int $code, array $body): void { http_response_code($code); echo json_encode($body); exit; }
function secret(string $f): string {
    if (!is_readable($f)) out(503, ['ok'=>false,'error'=>'SECRET_NOT_CONFIGURED']);
    $s = trim((string)file_get_contents($f));
    if (strlen($s) < 32) out(503, ['ok'=>false,'error'=>'SECRET_NOT_CONFIGURED']);
    return $s;
}
function load_state(string $dir, string $file): array {
    if (!is_dir($dir)) mkdir($dir, 0700, true);
    if (!file_exists($file)) return ['jobs'=>[], 'approvals'=>[], 'audit_log'=>[], 'seq'=>0, 'last_hash'=>'GENESIS', 'pollers'=>[]];
    $d = json_decode((string)file_get_contents($file), true);
    if (!is_array($d) || !isset($d['jobs']) || !is_array($d['jobs'])) out(503, ['ok'=>false,'error'=>'STATE_CORRUPT_FAIL_CLOSED']);
    if (!isset($d['approvals']) || !is_array($d['approvals'])) $d['approvals'] = [];
    if (!isset($d['audit_log']) || !is_array($d['audit_log'])) $d['audit_log'] = [];
    if (!isset($d['pollers']) || !is_array($d['pollers'])) $d['pollers'] = [];
    return $d;
}
function save_state(string $file, array $st): void {
    $tmp = $file . '.tmp.' . getmypid();
    if (file_put_contents($tmp, json_encode($st), LOCK_EX) === false) out(503, ['ok'=>false,'error'=>'STATE_WRITE_FAILED']);
    chmod($tmp, 0600);
    if (!rename($tmp, $file)) out(503, ['ok'=>false,'error'=>'STATE_WRITE_FAILED']);
}
function with_lock(string $dir, callable $fn) {
    if (!is_dir($dir)) mkdir($dir, 0700, true);
    $h = fopen($dir . '/lock', 'c'); flock($h, LOCK_EX);
    try { return $fn(); } finally { flock($h, LOCK_UN); fclose($h); }
}
function audit_event(array &$st, string $event, array $meta): void {
    $st['audit_log'][] = array_merge(['at'=>gmdate('c'),'event'=>$event], $meta);
}
function audit_reject_standalone(string $dir, string $file, string $event, array $meta): void {
    with_lock($dir, function() use ($dir,$file,$event,$meta) {
        $st = load_state($dir, $file);
        audit_event($st, $event, $meta);
        save_state($file, $st);
    });
}
function load_principals(string $f): array {
    if (!is_readable($f)) out(503, ['ok'=>false,'error'=>'PRINCIPALS_NOT_CONFIGURED']);
    $d = json_decode((string)file_get_contents($f), true);
    if (!is_array($d) || !isset($d['principals']) || !is_array($d['principals'])) out(503, ['ok'=>false,'error'=>'PRINCIPALS_CORRUPT']);
    return $d['principals'];
}
function auth_principal(string $principalsFile, string $requiredScope, ?string $claimedId = null, ?string $stateDir = null, ?string $stateFile = null, ?string $route = null): array {
    $tok = $_SERVER['HTTP_X_GLOW_PRINCIPAL_TOKEN'] ?? '';
    if (!is_string($tok) || $tok === '') {
        if ($stateDir && $stateFile) audit_reject_standalone($stateDir, $stateFile, 'AUTH_REJECTED', ['route'=>$route,'error'=>'PRINCIPAL_AUTH_REQUIRED']);
        out(401, ['ok'=>false,'error'=>'PRINCIPAL_AUTH_REQUIRED']);
    }
    $tokHash = hash('sha256', $tok);
    $matched = null;
    foreach (load_principals($principalsFile) as $p) {
        if (!is_array($p) || !is_string($p['token_sha256'] ?? null) || !is_string($p['id'] ?? null)) continue;
        if (hash_equals($p['token_sha256'], $tokHash)) { $matched = $p; break; }
    }
    if ($matched === null) {
        if ($stateDir && $stateFile) audit_reject_standalone($stateDir, $stateFile, 'AUTH_REJECTED', ['route'=>$route,'error'=>'PRINCIPAL_AUTH_INVALID']);
        out(401, ['ok'=>false,'error'=>'PRINCIPAL_AUTH_INVALID']);
    }
    $scopes = is_array($matched['scopes'] ?? null) ? $matched['scopes'] : [];
    if ($claimedId !== null && $claimedId !== $matched['id']) {
        if ($stateDir && $stateFile) audit_reject_standalone($stateDir, $stateFile, 'AUTH_REJECTED', ['route'=>$route,'actor_id'=>$matched['id'],'error'=>'PRINCIPAL_ID_MISMATCH']);
        out(403, ['ok'=>false,'error'=>'PRINCIPAL_ID_MISMATCH']);
    }
    if (!in_array($requiredScope, $scopes, true)) {
        if ($stateDir && $stateFile) audit_reject_standalone($stateDir, $stateFile, 'AUTH_REJECTED', ['route'=>$route,'actor_id'=>$matched['id'],'error'=>'PRINCIPAL_SCOPE_DENIED','required_scope'=>$requiredScope]);
        out(403, ['ok'=>false,'error'=>'PRINCIPAL_SCOPE_DENIED','required_scope'=>$requiredScope]);
    }
    return [
        'id' => (string)$matched['id'],
        'role' => (string)($matched['role'] ?? 'unknown'),
        'scopes' => array_values($scopes),
        'auth_at' => gmdate('c'),
    ];
}
function check_fields(array $body, array $allowed): void {
    foreach (array_keys($body) as $k) if (!in_array($k, $allowed, true)) out(400, ['ok'=>false,'error'=>'EXTRA_FIELD','field'=>$k]);
    foreach ($allowed as $k) if (!array_key_exists($k, $body)) out(400, ['ok'=>false,'error'=>'MISSING_FIELD','field'=>$k]);
}
function check_factory($f, array $FACTORIES): void {
    if (!is_string($f) || !in_array($f, $FACTORIES, true)) out(400, ['ok'=>false,'error'=>'BAD_FACTORY']);
}

$path = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH) ?? '/';
$prefix = '/glow-gateway-4locks';
$pos = strpos($path, $prefix);
$route = $pos === false ? $path : substr($path, $pos + strlen($prefix));
if ($route === '') $route = '/';
$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';

if ($method === 'GET' && ($route === '/health' || $route === '/')) {
    $deep = is_readable($SECRET_FILE) && (is_dir($STATE_DIR) ? is_writable($STATE_DIR) : is_writable($HOME));
    out($deep ? 200 : 503, [
        'ok' => $deep,
        'route' => $prefix,
        'contract_version' => $CONTRACT,
        'factories' => $FACTORIES,
        'mode' => 'HOSTINGER_4LOCKS_PRINCIPAL_SEP_V2_1',
        'credit' => 0,
        'allowlist' => $ALLOWLIST,
        'render_disabled' => $RENDER_DISABLED,
        'locks' => [
            'allowlist'=>true,'zero_credit'=>true,'qc_gate'=>true,
            'separate_approve'=>true,'server_principal_separation'=>true,
            'strict_approval_binding'=>true,'sender_bound_status'=>true,'replay_owner_isolation'=>true,
        ],
        'secret_configured' => is_readable($SECRET_FILE),
        'principals_configured' => is_readable($PRINCIPALS_FILE),
        'state_writable' => $deep,
    ]);
}
if ($method !== 'POST') out(405, ['ok'=>false,'error'=>'METHOD_NOT_ALLOWED']);
$raw = file_get_contents('php://input');
if ($raw === false || strlen($raw) > 65536) out(413, ['ok'=>false,'error'=>'BODY_TOO_LARGE']);
$sig = $_SERVER['HTTP_X_GLOW_SIGNATURE'] ?? '';
$expected = hash_hmac('sha256', $raw, secret($SECRET_FILE));
if (!is_string($sig) || !hash_equals($expected, $sig)) out(401, ['ok'=>false,'error'=>'BAD_SIGNATURE']);
$body = json_decode($raw, true);
if (!is_array($body)) out(400, ['ok'=>false,'error'=>'BAD_JSON']);

// POST /approve — issues a server-bound, single-use, TTL-limited approval record (approve scope ONLY).
if ($route === '/approve') {
    $claimedApprover = isset($body['approver_id']) && is_string($body['approver_id']) ? $body['approver_id'] : null;
    $approver = auth_principal($PRINCIPALS_FILE, 'approve', $claimedApprover, $STATE_DIR, $STATE_FILE, '/approve');
    $pid = $body['project_id'] ?? null;
    $planHash = $body['plan_hash'] ?? null;
    $idemKey = $body['idempotency_key'] ?? null;
    $credit = $body['credit_ceiling'] ?? null;
    $ttl = isset($body['ttl_sec']) && is_int($body['ttl_sec']) ? max(1, min(3600, $body['ttl_sec'])) : 300;
    $boundJobId = isset($body['job_id']) && is_string($body['job_id']) ? $body['job_id'] : null;
    if (!is_string($pid) || !in_array($pid, $ALLOWLIST, true)) out(403, ['ok'=>false,'error'=>'PROJECT_NOT_ALLOWLISTED']);
    if ($credit !== 0) out(403, ['ok'=>false,'error'=>'CREDIT_NOT_ALLOWED']);
    if (!is_string($planHash) || !preg_match('/^[a-f0-9]{64}$/', $planHash)) out(400, ['ok'=>false,'error'=>'BAD_PLAN_HASH']);
    if (!is_string($idemKey) || strlen($idemKey) < 8 || strlen($idemKey) > 128) out(400, ['ok'=>false,'error'=>'BAD_IDEMPOTENCY_KEY']);
    $res = with_lock($STATE_DIR, function() use ($STATE_DIR,$STATE_FILE,$approver,$pid,$planHash,$idemKey,$ttl,$boundJobId) {
        $st = load_state($STATE_DIR, $STATE_FILE);
        if ($boundJobId !== null) {
            foreach ($st['jobs'] as $j) {
                if ($j['job_id'] === $boundJobId && ($j['proposer_id'] ?? null) === $approver['id']) {
                    audit_event($st, 'APPROVE_REJECTED', ['actor_id'=>$approver['id'],'job_id'=>$boundJobId,'error'=>'SEPARATION_OF_DUTIES_PROPOSER_APPROVER']);
                    save_state($STATE_FILE, $st);
                    return [403, ['ok'=>false,'error'=>'SEPARATION_OF_DUTIES_PROPOSER_APPROVER']];
                }
            }
        }
        $now = time();
        $aprId = 'APR-' . substr(hash('sha256', $approver['id'] . ':' . $idemKey . ':' . $planHash . ':' . $now . ':' . bin2hex(random_bytes(8))), 0, 16);
        $rec = [
            'approval_id' => $aprId,
            'job_id' => $boundJobId,
            'project_id' => $pid,
            'plan_hash' => $planHash,
            'idempotency_key' => $idemKey,
            'credit_ceiling' => 0,
            'approver_id' => $approver['id'],
            'approver_role' => $approver['role'],
            'approver_auth_at' => $approver['auth_at'],
            'created_at' => gmdate('c', $now),
            'expires_at' => gmdate('c', $now + $ttl),
            'used' => false,
            'used_at' => null,
            'used_by_job_id' => null,
        ];
        $st['approvals'][] = $rec;
        audit_event($st, 'APPROVAL_ISSUED', ['approval_id'=>$aprId,'approver_id'=>$approver['id'],'project_id'=>$pid,'idempotency_key'=>$idemKey,'plan_hash'=>$planHash,'expires_at'=>$rec['expires_at']]);
        save_state($STATE_FILE, $st);
        return [200, ['ok'=>true,'approval'=>$rec]];
    });
    out($res[0], $res[1]);
}

if ($route === '/submit') {
    $pl = is_array($body['payload'] ?? null) ? $body['payload'] : [];
    $claimedProposer = isset($pl['proposer_id']) && is_string($pl['proposer_id']) ? $pl['proposer_id']
        : (isset($body['proposer_id']) && is_string($body['proposer_id']) ? $body['proposer_id'] : null);
    $proposer = auth_principal($PRINCIPALS_FILE, 'submit', $claimedProposer, $STATE_DIR, $STATE_FILE, '/submit');
    $allowedTop = ['factory','step','payload','idempotency_key','credit_ceiling'];
    foreach (array_keys($body) as $k) if (!in_array($k, $allowedTop, true) && $k !== 'proposer_id') out(400, ['ok'=>false,'error'=>'EXTRA_FIELD','field'=>$k]);
    foreach ($allowedTop as $k) if (!array_key_exists($k, $body)) out(400, ['ok'=>false,'error'=>'MISSING_FIELD','field'=>$k]);
    check_factory($body['factory'], $FACTORIES);
    if (!is_string($body['step']) || !in_array($body['step'], $STEPS_BY_FACTORY[$body['factory']], true)) out(400, ['ok'=>false,'error'=>'BAD_STEP']);
    if (!is_array($body['payload'])) out(400, ['ok'=>false,'error'=>'BAD_PAYLOAD']);
    if (!is_string($body['idempotency_key']) || strlen($body['idempotency_key']) < 8 || strlen($body['idempotency_key']) > 128) out(400, ['ok'=>false,'error'=>'BAD_IDEMPOTENCY_KEY']);
    if ($body['credit_ceiling'] !== 0) out(403, ['ok'=>false,'error'=>'CREDIT_NOT_ALLOWED']);

    $pid = $pl['project_id'] ?? null;
    if (!is_string($pid) || !preg_match('/^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/', $pid)) out(400, ['ok'=>false,'error'=>'BAD_PROJECT_ID']);
    if (!in_array($pid, $ALLOWLIST, true)) out(403, ['ok'=>false,'error'=>'PROJECT_NOT_ALLOWLISTED','project_id'=>$pid]);

    $needsApprove = in_array($body['step'], ['HAU_KY_FACTORY_SUBMIT', 'HAU_KY_FACTORY_RENDER'], true);
    $aprId = $pl['approval_id'] ?? null;
    $planHash = $pl['plan_hash'] ?? null;
    $bodyHash = hash('sha256', $raw);
    $res = with_lock($STATE_DIR, function() use ($STATE_DIR,$STATE_FILE,$body,$pl,$pid,$bodyHash,$proposer,$needsApprove,$aprId,$planHash,$RENDER_DISABLED) {
        $st = load_state($STATE_DIR, $STATE_FILE);
        foreach ($st['jobs'] as $j) {
            if ($j['idempotency_key'] === $body['idempotency_key']) {
                if (($j['proposer_id'] ?? null) !== $proposer['id']) {
                    audit_event($st, 'REPLAY_REJECTED', ['actor_id'=>$proposer['id'],'idempotency_key'=>$body['idempotency_key'],'error'=>'IDEMPOTENCY_OWNER_MISMATCH']);
                    save_state($STATE_FILE, $st);
                    return [403, ['ok'=>false,'error'=>'IDEMPOTENCY_OWNER_MISMATCH']];
                }
                if ($j['body_hash'] !== $bodyHash) {
                    audit_event($st, 'REPLAY_REJECTED', ['actor_id'=>$proposer['id'],'idempotency_key'=>$body['idempotency_key'],'error'=>'IDEMPOTENCY_CONFLICT']);
                    save_state($STATE_FILE, $st);
                    return [409, ['ok'=>false,'error'=>'IDEMPOTENCY_CONFLICT']];
                }
                audit_event($st, 'JOB_REPLAYED', ['actor_id'=>$proposer['id'],'job_id'=>$j['job_id'],'idempotency_key'=>$body['idempotency_key']]);
                save_state($STATE_FILE, $st);
                return [200, ['ok'=>true,'duplicate'=>true,'job_id'=>$j['job_id'],'status'=>$j['status'],'receipt_seq'=>$j['receipt_seq'],'receipt_hash'=>$j['receipt_hash'],'result'=>$j['result'],'credit'=>0]];
            }
        }
        $approverMeta = null;
        $aprIdx = null;
        if ($needsApprove) {
            if (!is_string($aprId) || $aprId === '') return [403, ['ok'=>false,'error'=>'APPROVAL_REQUIRED']];
            if (!is_string($planHash) || !preg_match('/^[a-f0-9]{64}$/', $planHash)) return [400, ['ok'=>false,'error'=>'BAD_PLAN_HASH']];
            foreach ($st['approvals'] as $i => $a) {
                if (($a['approval_id'] ?? null) === $aprId) { $aprIdx = $i; break; }
            }
            if ($aprIdx === null) return [403, ['ok'=>false,'error'=>'APPROVAL_NOT_FOUND']];
            $apr = $st['approvals'][$aprIdx];
            if (($apr['used'] ?? false) === true) return [403, ['ok'=>false,'error'=>'APPROVAL_ALREADY_USED']];
            if (time() >= strtotime((string)$apr['expires_at'])) return [403, ['ok'=>false,'error'=>'APPROVAL_EXPIRED']];
            if (($apr['credit_ceiling'] ?? null) !== 0) return [403, ['ok'=>false,'error'=>'CREDIT_NOT_ALLOWED']];
            if (($apr['project_id'] ?? null) !== $pid) return [403, ['ok'=>false,'error'=>'APPROVAL_BINDING_MISMATCH','field'=>'project_id']];
            if (($apr['idempotency_key'] ?? null) !== $body['idempotency_key']) return [403, ['ok'=>false,'error'=>'APPROVAL_BINDING_MISMATCH','field'=>'idempotency_key']];
            if (($apr['plan_hash'] ?? null) !== $planHash) return [403, ['ok'=>false,'error'=>'APPROVAL_BINDING_MISMATCH','field'=>'plan_hash']];
            if (($apr['approver_id'] ?? null) === $proposer['id']) return [403, ['ok'=>false,'error'=>'SEPARATION_OF_DUTIES_PROPOSER_APPROVER']];
            $approverMeta = $apr;
        }
        $st['seq']++;
        $jobId = 'JOB-' . substr(hash('sha256', $body['idempotency_key'] . $bodyHash), 0, 16);
        if ($aprIdx !== null) {
            if ($st['approvals'][$aprIdx]['job_id'] !== null && $st['approvals'][$aprIdx]['job_id'] !== $jobId) {
                return [403, ['ok'=>false,'error'=>'APPROVAL_BINDING_MISMATCH','field'=>'job_id']];
            }
            $st['approvals'][$aprIdx]['used'] = true;
            $st['approvals'][$aprIdx]['used_at'] = gmdate('c');
            $st['approvals'][$aprIdx]['used_by_job_id'] = $jobId;
        }
        $receiptHash = hash('sha256', $st['last_hash'] . $jobId . $bodyHash);
        $safePayload = $pl;
        unset($safePayload['approval_token']);
        $job = [
            'job_id'=>$jobId,'factory'=>$body['factory'],'step'=>$body['step'],'payload'=>$safePayload,
            'idempotency_key'=>$body['idempotency_key'],'body_hash'=>$bodyHash,'status'=>'PENDING',
            'receipt_seq'=>$st['seq'],'receipt_hash'=>$receiptHash,'prev_hash'=>$st['last_hash'],
            'created_at'=>gmdate('c'),'result'=>null,
            'proposer_id'=>$proposer['id'],'proposer_role'=>$proposer['role'],'proposer_scopes'=>$proposer['scopes'],'proposer_auth_at'=>$proposer['auth_at'],
            'approver_id'=>$approverMeta['approver_id'] ?? null,'approver_role'=>$approverMeta['approver_role'] ?? null,'approver_auth_at'=>$approverMeta['approver_auth_at'] ?? null,
            'approval_id'=>$approverMeta['approval_id'] ?? null,'plan_hash'=>$planHash,
            'worker_id'=>null,'worker_role'=>null,'worker_scopes'=>null,'worker_auth_at'=>null,
            'render_disabled'=>$RENDER_DISABLED,
        ];
        $st['jobs'][] = $job;
        $st['last_hash'] = $receiptHash;
        audit_event($st, 'JOB_SUBMITTED', ['job_id'=>$jobId,'proposer_id'=>$proposer['id'],'approver_id'=>$job['approver_id'],'approval_id'=>$job['approval_id'],'plan_hash'=>$planHash,'credit'=>0]);
        save_state($STATE_FILE, $st);
        return [200, ['ok'=>true,'duplicate'=>false,'job_id'=>$jobId,'status'=>'PENDING','receipt_seq'=>$st['seq'],'receipt_hash'=>$receiptHash,'credit'=>0,'proposer_id'=>$proposer['id'],'approver_id'=>$job['approver_id'],'approval_id'=>$job['approval_id']]];
    });
    out($res[0], $res[1]);
}

if ($route === '/poll') {
    $claimedWorker = isset($body['worker_id']) && is_string($body['worker_id']) ? $body['worker_id']
        : (isset($body['poller_id']) && is_string($body['poller_id']) ? $body['poller_id'] : null);
    $worker = auth_principal($PRINCIPALS_FILE, 'worker', $claimedWorker, $STATE_DIR, $STATE_FILE, '/poll');
    check_factory($body['factory'] ?? null, $FACTORIES);
    $res = with_lock($STATE_DIR, function() use ($STATE_DIR,$STATE_FILE,$body,$worker) {
        $st = load_state($STATE_DIR, $STATE_FILE);
        foreach ($st['jobs'] as $i => $j) {
            if ($j['factory'] === $body['factory'] && $j['status'] === 'PENDING') {
                if (($j['proposer_id'] ?? null) === $worker['id']) return [403, ['ok'=>false,'error'=>'SEPARATION_OF_DUTIES_PROPOSER_WORKER']];
                if (($j['approver_id'] ?? null) === $worker['id']) return [403, ['ok'=>false,'error'=>'SEPARATION_OF_DUTIES_APPROVER_WORKER']];
                $st['jobs'][$i]['status'] = 'CLAIMED';
                $st['jobs'][$i]['claimed_at'] = gmdate('c');
                $st['jobs'][$i]['worker_id'] = $worker['id'];
                $st['jobs'][$i]['worker_role'] = $worker['role'];
                $st['jobs'][$i]['worker_scopes'] = $worker['scopes'];
                $st['jobs'][$i]['worker_auth_at'] = $worker['auth_at'];
                audit_event($st, 'JOB_CLAIMED', ['job_id'=>$j['job_id'],'worker_id'=>$worker['id'],'proposer_id'=>$j['proposer_id'] ?? null,'approver_id'=>$j['approver_id'] ?? null]);
                save_state($STATE_FILE, $st);
                return [200, ['ok'=>true,'job'=>['job_id'=>$j['job_id'],'factory'=>$j['factory'],'step'=>$j['step'],'payload'=>$j['payload'],'receipt_seq'=>$j['receipt_seq'],'proposer_id'=>$j['proposer_id'] ?? null,'approver_id'=>$j['approver_id'] ?? null,'worker_id'=>$worker['id']]]];
            }
        }
        return [200, ['ok'=>true,'job'=>null]];
    });
    out($res[0], $res[1]);
}

if ($route === '/complete') {
    $claimedWorker = isset($body['worker_id']) && is_string($body['worker_id']) ? $body['worker_id'] : null;
    $worker = auth_principal($PRINCIPALS_FILE, 'worker', $claimedWorker, $STATE_DIR, $STATE_FILE, '/complete');
    check_fields($body, ['factory','job_id','result']);
    check_factory($body['factory'], $FACTORIES);
    if (!is_string($body['job_id']) || !is_array($body['result'])) out(400, ['ok'=>false,'error'=>'BAD_COMPLETE']);
    $r = $body['result'];
    if (($r['credit'] ?? null) !== 0) out(403, ['ok'=>false,'error'=>'CREDIT_NOT_ALLOWED']);
    $f = $r['file'] ?? null; $rc = $r['receipt'] ?? null;
    if (!is_array($f) || !is_array($rc)) out(400, ['ok'=>false,'error'=>'BAD_RESULT']);
    $content = is_string($f['content_b64'] ?? null) ? base64_decode($f['content_b64'], true) : false;
    if ($content === false || strlen($content) > 32768) out(400, ['ok'=>false,'error'=>'BAD_FILE_CONTENT']);
    if (($f['bytes'] ?? null) !== strlen($content) || ($f['sha256'] ?? null) !== hash('sha256', $content)) out(400, ['ok'=>false,'error'=>'FILE_SHA_MISMATCH']);
    if (!is_string($rc['job_id'] ?? null) || $rc['job_id'] !== $body['job_id']) out(400, ['ok'=>false,'error'=>'RECEIPT_JOB_MISMATCH']);
    $res = with_lock($STATE_DIR, function() use ($STATE_DIR,$STATE_FILE,$body,$r,$worker) {
        $st = load_state($STATE_DIR, $STATE_FILE);
        foreach ($st['jobs'] as $i => $j) {
            if ($j['job_id'] === $body['job_id']) {
                if ($j['factory'] !== $body['factory']) return [403, ['ok'=>false,'error'=>'FACTORY_MISMATCH']];
                if (($j['worker_id'] ?? null) !== null && $j['worker_id'] !== $worker['id']) return [403, ['ok'=>false,'error'=>'WORKER_ID_MISMATCH']];
                if ($j['status'] === 'COMPLETED') {
                    if (json_encode($j['result']) !== json_encode($body['result'])) return [409, ['ok'=>false,'error'=>'COMPLETE_CONFLICT']];
                    return [200, ['ok'=>true,'duplicate'=>true,'job_id'=>$j['job_id'],'status'=>'COMPLETED','credit'=>0]];
                }
                if ($j['status'] !== 'CLAIMED') return [409, ['ok'=>false,'error'=>'NOT_CLAIMED','status'=>$j['status']]];
                if (in_array($j['step'], ['HAU_KY_FACTORY_RENDER', 'HAU_KY_FACTORY_SUBMIT'], true)) {
                    $qc = $r['qc'] ?? null;
                    $qcOk = is_array($qc) && ($qc['pass'] ?? null) === true && ($qc['frame_diff'] ?? null) === 0
                        && is_numeric($qc['ssim'] ?? null) && (float)$qc['ssim'] >= 0.99
                        && is_string($qc['preview_sha256'] ?? null) && (bool)preg_match('/^[a-f0-9]{64}$/', $qc['preview_sha256'])
                        && is_string($qc['export_sha256'] ?? null) && (bool)preg_match('/^[a-f0-9]{64}$/', $qc['export_sha256']);
                    if (!$qcOk) {
                        audit_event($st, 'COMPLETE_REJECTED', ['job_id'=>$j['job_id'],'worker_id'=>$worker['id'],'error'=>'QC_GATE_FAILED']);
                        save_state($STATE_FILE, $st);
                        return [422, ['ok'=>false,'error'=>'QC_GATE_FAILED','status'=>'CLAIMED']];
                    }
                }
                $st['jobs'][$i]['status'] = 'COMPLETED';
                $st['jobs'][$i]['result'] = $body['result'];
                $st['jobs'][$i]['completed_at'] = gmdate('c');
                audit_event($st, 'JOB_COMPLETED', ['job_id'=>$j['job_id'],'worker_id'=>$worker['id'],'credit'=>0]);
                save_state($STATE_FILE, $st);
                return [200, ['ok'=>true,'duplicate'=>false,'job_id'=>$j['job_id'],'status'=>'COMPLETED','credit'=>0]];
            }
        }
        return [404, ['ok'=>false,'error'=>'JOB_NOT_FOUND']];
    });
    out($res[0], $res[1]);
}

// POST /status — strictly sender-bound (propose scope ONLY, exact owner proposer_id ONLY, zero leak on deny).
if ($route === '/status') {
    $claimedSender = isset($body['sender_id']) && is_string($body['sender_id']) ? $body['sender_id']
        : (isset($body['proposer_id']) && is_string($body['proposer_id']) ? $body['proposer_id'] : null);
    $sender = auth_principal($PRINCIPALS_FILE, 'propose', $claimedSender, $STATE_DIR, $STATE_FILE, '/status');
    if (!is_string($body['job_id'] ?? null) || $body['job_id'] === '') out(400, ['ok'=>false,'error'=>'BAD_JOB_ID']);
    $res = with_lock($STATE_DIR, function() use ($STATE_DIR,$STATE_FILE,$body,$sender) {
        $st = load_state($STATE_DIR, $STATE_FILE);
        foreach ($st['jobs'] as $j) {
            if ($j['job_id'] === $body['job_id']) {
                if (($j['proposer_id'] ?? null) !== $sender['id']) {
                    audit_event($st, 'STATUS_ACCESS_DENIED', ['actor_id'=>$sender['id'],'job_id'=>$body['job_id'],'reason'=>'OWNER_MISMATCH']);
                    save_state($STATE_FILE, $st);
                    return [403, ['ok'=>false,'error'=>'STATUS_ACCESS_DENIED']];
                }
                audit_event($st, 'STATUS_READ', ['actor_id'=>$sender['id'],'job_id'=>$j['job_id']]);
                save_state($STATE_FILE, $st);
                return [200, ['ok'=>true,'job_id'=>$j['job_id'],'factory'=>$j['factory'],'step'=>$j['step'],'status'=>$j['status'],'receipt_seq'=>$j['receipt_seq'],'receipt_hash'=>$j['receipt_hash'],'created_at'=>$j['created_at'] ?? null,'claimed_at'=>$j['claimed_at'] ?? null,'completed_at'=>$j['completed_at'] ?? null,'proposer_id'=>$j['proposer_id'] ?? null,'approver_id'=>$j['approver_id'] ?? null,'worker_id'=>$j['worker_id'] ?? null,'approval_id'=>$j['approval_id'] ?? null,'result'=>$j['result']]];
            }
        }
        audit_event($st, 'STATUS_ACCESS_DENIED', ['actor_id'=>$sender['id'],'job_id'=>$body['job_id'],'reason'=>'NOT_FOUND_OR_DENIED']);
        save_state($STATE_FILE, $st);
        return [403, ['ok'=>false,'error'=>'STATUS_ACCESS_DENIED']];
    });
    out($res[0], $res[1]);
}

out(404, ['ok'=>false,'error'=>'ROUTE_NOT_FOUND','route'=>$route]);

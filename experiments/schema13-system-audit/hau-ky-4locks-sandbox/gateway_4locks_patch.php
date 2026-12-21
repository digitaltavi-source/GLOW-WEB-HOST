<?php
/**
 * Sandbox candidate delta for Hostinger gateway (index-hau-ky-candidate.php).
 * NOT deployed to live production Hostinger outside sandbox.
 * Closes all 4 remaining safety locks from commit d062cfc744bbff974e2501a0566b67faf119135e:
 *   1) Explicit project_id allowlist (synthetic fake project ONLY)
 *   2) Hard-locked credit === 0 on submit and complete
 *   3) Separate approve principal token enforced downstream before HAU_KY_FACTORY_SUBMIT
 *   4) Video QC PASS gate enforced BEFORE /complete transitions to COMPLETED
 */

declare(strict_types=1);

const HAU_KY_ALLOWED_PROJECTS = ['proj-d8701b44ad06'];

function assert_hau_ky_project_allowed(string $projectId): array {
    if (!in_array($projectId, HAU_KY_ALLOWED_PROJECTS, true)) {
        return [403, ['ok' => false, 'error' => 'PROJECT_NOT_ALLOWLISTED', 'project_id' => $projectId]];
    }
    return [200, ['ok' => true]];
}

function assert_zero_credit(mixed $credit): array {
    if ($credit !== 0) {
        return [403, ['ok' => false, 'error' => 'CREDIT_NOT_ALLOWED']];
    }
    return [200, ['ok' => true]];
}

function assert_video_qc_pass(array $result): array {
    if (($result['mode'] ?? null) !== 'HAU_KY_MCP') {
        return [400, ['ok' => false, 'error' => 'BAD_RESULT_MODE']];
    }
    $creditCheck = assert_zero_credit($result['credit'] ?? null);
    if ($creditCheck[0] !== 200) {
        return $creditCheck;
    }
    $qc = $result['qc'] ?? null;
    if (!is_array($qc)) {
        return [422, ['ok' => false, 'error' => 'QC_MISSING']];
    }
    if (($qc['pass'] ?? null) !== true) {
        return [422, ['ok' => false, 'error' => 'QC_GATE_FAILED']];
    }
    if (($qc['same_plan_hash'] ?? null) !== true) {
        return [422, ['ok' => false, 'error' => 'QC_PLAN_HASH_MISMATCH']];
    }
    if (($qc['frame_diff'] ?? null) !== 0) {
        return [422, ['ok' => false, 'error' => 'QC_FRAME_DIFF_NONZERO']];
    }
    $ssim = $qc['ssim'] ?? null;
    if ((!is_float($ssim) && !is_int($ssim)) || !is_finite((float)$ssim) || (float)$ssim < 0.90 || (float)$ssim > 1.0) {
        return [422, ['ok' => false, 'error' => 'QC_SSIM_INVALID']];
    }
    $artifacts = $result['artifacts'] ?? null;
    if (!is_array($artifacts) || !isset($artifacts['preview_sha256'], $artifacts['export_sha256'])) {
        return [422, ['ok' => false, 'error' => 'QC_ARTIFACTS_MISSING']];
    }
    foreach (['preview_sha256', 'export_sha256'] as $k) {
        if (!is_string($artifacts[$k]) || !preg_match('/^[a-f0-9]{64}$/', $artifacts[$k])) {
            return [422, ['ok' => false, 'error' => 'QC_ARTIFACT_SHA_INVALID', 'field' => $k]];
        }
    }
    return [200, ['ok' => true]];
}

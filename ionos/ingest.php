<?php
/**
 * Module 4 Capstone — HTTPS ingest bridge for the Observer/Controller.
 * Attribution: Erik Ivan Rivera, DBA D3M13N 𖤐 CAPSULECRAFT
 *
 * Why this exists: shared hosting commonly blocks direct external
 * MariaDB connections (port 3306) from mobile-carrier / edge IPs.
 * This script runs on the webspace, beside the database on the
 * provider's internal network, and receives audit events from
 * oc_edge_node.py over HTTPS (port 443) instead.
 *
 * Deploy:
 *   1. Copy ionos/config.example.php to oc_config.php ABOVE the web
 *      root (never inside it), fill in your own values there.
 *   2. Copy this file into the web root as ingest.php.
 *      The config path below assumes exactly that layout: one level
 *      above this file's directory. If your layout differs, set the
 *      OC_CONFIG_PATH environment variable (server config) or edit
 *      the fallback path — keep the config outside the web root.
 *   3. Import schema.sql into your database (phpMyAdmin).
 *
 * Auth: Authorization: Bearer <token>. Only the SHA-256 hash of the
 * token is stored in the config; comparison uses hash_equals().
 * No credentials, hosts, or identifiers live in this file.
 *
 * external_actions_enabled = false: this endpoint only records
 * events it is sent. It never initiates connections or actions.
 */

declare(strict_types=1);

header('Content-Type: application/json');
header('Cache-Control: no-store');

function oc_respond(int $status, array $body): void
{
    http_response_code($status);
    echo json_encode($body);
    exit;
}

// ---- health (GET): liveness only, reveals nothing about the database
if ($_SERVER['REQUEST_METHOD'] === 'GET') {
    oc_respond(200, [
        'status' => 'ok',
        'service' => 'oc-ingest-bridge',
        'external_actions_enabled' => false,
    ]);
}

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    oc_respond(405, ['error' => 'method_not_allowed']);
}

// ---- config (above web root; placeholders in config.example.php)
$configPath = getenv('OC_CONFIG_PATH') ?: dirname(__DIR__) . '/oc_config.php';
if (!is_file($configPath)) {
    oc_respond(500, ['error' => 'server_not_configured']);
}
$config = require $configPath;
if (!is_array($config) || empty($config['ingest_token_hash'])) {
    oc_respond(500, ['error' => 'server_not_configured']);
}

// ---- bearer-token auth (constant-time compare of token hashes)
$authHeader = $_SERVER['HTTP_AUTHORIZATION'] ?? '';
if (!preg_match('/^Bearer\s+(.+)$/', $authHeader, $matches)) {
    oc_respond(401, ['error' => 'unauthorized']);
}
$presentedHash = hash('sha256', trim($matches[1]));
if (!hash_equals((string) $config['ingest_token_hash'], $presentedHash)) {
    oc_respond(401, ['error' => 'unauthorized']);
}

// ---- JSON body + validation
$raw = file_get_contents('php://input');
if ($raw === false || strlen($raw) > 16384) {
    oc_respond(400, ['error' => 'invalid_body']);
}
$event = json_decode($raw, true);
if (!is_array($event)) {
    oc_respond(400, ['error' => 'invalid_json']);
}

$labelPattern = '/^[A-Za-z0-9._-]{1,64}$/';
$hashPattern = '/^[a-f0-9]{64}$/';
$allowedActions = ['STEADY_STATE', 'SELF_HEAL_FAILOVER', 'SELF_HEAL_RESTORE'];

foreach (['node_id', 'carrier', 'route'] as $field) {
    if (!isset($event[$field]) || !is_string($event[$field])
        || !preg_match($labelPattern, $event[$field])) {
        oc_respond(422, ['error' => 'invalid_field', 'field' => $field]);
    }
}
if (!isset($event['action']) || !in_array($event['action'], $allowedActions, true)) {
    oc_respond(422, ['error' => 'invalid_field', 'field' => 'action']);
}
if (!isset($event['jitter_ms']) || !is_numeric($event['jitter_ms'])
    || (float) $event['jitter_ms'] < 0 || (float) $event['jitter_ms'] > 10000) {
    oc_respond(422, ['error' => 'invalid_field', 'field' => 'jitter_ms']);
}
foreach (['prev_hash', 'row_hash'] as $field) {
    if (!isset($event[$field]) || !is_string($event[$field])
        || !preg_match($hashPattern, $event[$field])) {
        oc_respond(422, ['error' => 'invalid_field', 'field' => $field]);
    }
}

// Note: row_hash is format-checked here, not recomputed — canonical
// JSON float formatting differs between PHP and Python, so a PHP-side
// recomputation could false-reject valid events. Chain integrity is
// verified end-to-end with scripts/verify_buffer.py against the
// JSONL buffer / a database export.

// ---- prepared INSERT (values never interpolated into SQL)
try {
    $dsn = sprintf(
        'mysql:host=%s;port=%d;dbname=%s;charset=utf8mb4',
        $config['db_host'],
        (int) ($config['db_port'] ?? 3306),
        $config['db_name']
    );
    $pdo = new PDO($dsn, $config['db_user'], $config['db_pass'], [
        PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
        PDO::ATTR_EMULATE_PREPARES => false,
    ]);
    $stmt = $pdo->prepare(
        'INSERT INTO oc_telecom_audit
         (node_id, carrier_tag, active_route, jitter_ms, action_taken, prev_hash, row_hash)
         VALUES (:node_id, :carrier_tag, :active_route, :jitter_ms, :action_taken, :prev_hash, :row_hash)'
    );
    $stmt->execute([
        ':node_id' => $event['node_id'],
        ':carrier_tag' => $event['carrier'],
        ':active_route' => $event['route'],
        ':jitter_ms' => (float) $event['jitter_ms'],
        ':action_taken' => $event['action'],
        ':prev_hash' => $event['prev_hash'],
        ':row_hash' => $event['row_hash'],
    ]);
} catch (Throwable $e) {
    // Generic error only: driver messages can echo host/user details.
    oc_respond(500, ['error' => 'storage_failed']);
}

oc_respond(201, [
    'status' => 'recorded',
    'row_hash' => $event['row_hash'],
    'external_actions_enabled' => false,
]);

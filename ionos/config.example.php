<?php
/**
 * Module 4 Capstone — ingest bridge config TEMPLATE.
 *
 * Copy this file to oc_config.php ABOVE your web root (so it can
 * never be served over HTTP), then replace every placeholder with
 * your own values. Never commit the filled-in copy.
 *
 * ingest_token_hash is the SHA-256 hex digest of the bearer token
 * your edge node sends — the token itself is never stored here.
 * Generate one, e.g. in Termux:
 *   TOKEN=$(head -c 32 /dev/urandom | base64)
 *   echo "$TOKEN" | tr -d '\n' | sha256sum
 * Put the token in OC_INGEST_TOKEN on the edge node, the hash here.
 */

return [
    'db_host' => 'YOUR_DB_HOST',
    'db_port' => 3306,
    'db_name' => 'YOUR_DB_NAME',
    'db_user' => 'YOUR_DB_USER',
    'db_pass' => 'YOUR_DB_PASSWORD',
    'ingest_token_hash' => 'REPLACE_WITH_SHA256_HEX_OF_YOUR_TOKEN',
];

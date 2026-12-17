# Deployment Runbook — Module 4 Observer/Controller

**Erik Ivan Rivera, DBA D3M13N 𖤐 CAPSULECRAFT**

Every host, user, database, and credential below is a **placeholder**
(`<your-…>`). Fill in your own values only on your own device /
hosting account — never commit them, never paste them into chat.
Jitter is SIMULATED in every component; `external_actions_enabled`
is `false` throughout.

---

## 1. Termux edge service

```bash
pkg update && pkg install -y python
pip install fastapi uvicorn pymysql
```

(PyMySQL is pure Python — no MariaDB C connector package is needed,
and `pymysql` is only imported if direct DB persistence is enabled.)

Configure by exporting variables in the shell (or keep them in a
local `.env` you source yourself — `.env` is git-ignored):

```bash
export NODE_ID="EDGE-NODE-01"
export CARRIER_TAG="carrier-5g"
export OC_THRESHOLD_MS="30"
export OC_INTERVAL_SECONDS="5"
```

Run it:

```bash
uvicorn oc_edge_node:app --host 127.0.0.1 --port 8080
```

With nothing else set, the service dual-writes every event to the
local `offline_audit_buffer.jsonl` and reports
`"db_enabled": false, "ingest_bridge_enabled": false` on `/health`.
That JSONL-only mode is the safe default.

### Verify locally (curl + cat / sed / awk)

```bash
# Health and chain verification (complete URLs):
curl -s http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8080/verify

# Authoritative chain check (stdlib only):
python3 scripts/verify_buffer.py offline_audit_buffer.jsonl

# Eyeball only the failover/restore events, hashes stripped for readability:
cat offline_audit_buffer.jsonl \
  | sed -E 's/"(prev_hash|row_hash)": "[a-f0-9]{64}",? ?//g' \
  | awk '/SELF_HEAL/ {print "[AUDIT-FAILOVER]", $0}'

# Count events by action:
awk -F'"action": "' '{split($2, a, "\""); count[a[1]]++} END {for (k in count) print k, count[k]}' \
  offline_audit_buffer.jsonl
```

Note: the `sed`-stripped view is for reading only — always verify
integrity against the untouched buffer with `verify_buffer.py`.

## 2. MariaDB schema (hosting / phpMyAdmin)

1. In your hosting panel, open **phpMyAdmin** and select **your**
   database.
2. Open the **SQL** tab, paste the contents of `schema.sql`, run it.
   It creates `oc_telecom_audit` (MariaDB 11.8, InnoDB, utf8mb4).
   The file contains no database name on purpose — it applies to
   whichever database you selected.
3. Confirm the table exists and is empty:
   `SELECT COUNT(*) FROM oc_telecom_audit;`

## 3. Persistence option A — PHP HTTPS ingest bridge (recommended)

Shared hosting commonly **blocks direct external MariaDB connections
(port 3306)** from mobile-carrier and other edge IPs. The bridge
avoids that: `ingest.php` runs on your webspace, reaches the database
over the provider's internal network, and your edge node POSTs events
to it over **HTTPS (port 443)**.

1. Generate a bearer token on the edge device and its SHA-256 hash:

   ```bash
   TOKEN=$(head -c 32 /dev/urandom | base64 | tr -d '\n')
   echo "$TOKEN"                      # keep this for OC_INGEST_TOKEN
   printf '%s' "$TOKEN" | sha256sum   # this hash goes in the config
   ```

2. Copy `ionos/config.example.php` to **`oc_config.php` one level
   above your web root** (never inside it, so it can never be served
   over HTTP). Replace every placeholder: your DB host/name/user/
   password from your hosting panel, and `ingest_token_hash` with
   the hash from step 1. Only the hash is stored server-side.
3. Copy `ionos/ingest.php` into the web root as `ingest.php`.
   (Its config lookup assumes exactly this layout; if yours differs,
   set the `OC_CONFIG_PATH` server environment variable.)
4. Smoke-test the bridge health endpoint (reveals nothing sensitive):

   ```bash
   curl -s https://<your-domain>/ingest.php
   # {"status":"ok","service":"oc-ingest-bridge","external_actions_enabled":false}
   ```

5. Point the edge node at it and restart the service:

   ```bash
   export OC_INGEST_URL="https://<your-domain>/ingest.php"
   export OC_INGEST_TOKEN="<the token from step 1>"
   uvicorn oc_edge_node:app --host 127.0.0.1 --port 8080
   curl -s http://127.0.0.1:8080/health   # ingest_bridge_ok should turn true
   ```

   Then confirm rows are landing:
   `SELECT id, node_id, active_route, jitter_ms, action_taken, created_at
    FROM oc_telecom_audit ORDER BY id DESC LIMIT 5;`

## 4. Persistence option B — direct MariaDB from the edge node

Only if your host actually allows external port-3306 access from
your edge network (often it does not — see option A). Set **all
four** variables; persistence stays disabled unless every one is set:

```bash
export DB_HOST="<your-db-host>"
export DB_PORT="3306"
export DB_NAME="<your-db-name>"
export DB_USER="<your-db-user>"
export DB_PASS="<your-db-password>"   # type it only in your own shell
uvicorn oc_edge_node:app --host 127.0.0.1 --port 8080
curl -s http://127.0.0.1:8080/health   # db_enabled true; db_connected per last write
```

If `db_connected` stays `false` on a mobile connection, that is the
expected port-3306 block — switch to option A. The JSONL buffer keeps
recording either way; nothing is lost.

## 5. Syncing artifacts to the webspace (SFTP)

Placeholder syntax only — substitute your own host/user from your
hosting panel, and authenticate with your key/password interactively
(never script a password):

```bash
sftp -P 22 <your-sftp-user>@<your-sftp-host>
# at the sftp> prompt:
#   put ionos/ingest.php ingest.php
#   put offline_audit_buffer.jsonl
```

Remember: `oc_config.php` goes **above** the web root, `ingest.php`
goes **in** it, and the filled-in config is never committed to git
(`.gitignore` already excludes it).

## 6. GitHub Pages dashboard

`index.html` at the repository root is the whole site: self-contained,
no CDN, no external calls. Enable Pages from the branch root and the
simulated dashboard (observer loop, chart, hash ledger, verify,
JSONL export) runs in each visitor's tab. It does not connect to the
Termux service, the bridge, or any database — those states are
labelled CODE READY on the page, honestly.

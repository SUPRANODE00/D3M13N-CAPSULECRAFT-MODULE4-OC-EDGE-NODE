# Module 4 Capstone — Observer/Controller Edge Node

**Erik Ivan Rivera, DBA D3M13N 𖤐 CAPSULECRAFT**

An Observer/Controller (OC) edge-telemetry capstone: a simulated jitter
observer, a threshold failover controller (`primary-sbc-01` ↔
`failover-sbc-02`), and a SHA-256 hash-chained, tamper-evident audit
ledger — as an interactive GitHub Pages dashboard, a Termux FastAPI
service, a MariaDB schema, and a PHP HTTPS ingest bridge.

**Honest-state labelling, up front:**

- Jitter is **SIMULATED** (`random.uniform(8, 46)` ms) everywhere in
  this project. It is not a live radio, SIP, or RTP measurement.
- The GitHub Pages dashboard runs entirely in your browser tab.
  GitHub Pages is static hosting — **no database or server is live
  behind the page**, and none is claimed.
- `external_actions_enabled = false` in every component. The
  controller records failover *decisions*; it reroutes no real traffic.
- No credentials, database hosts/users, SFTP targets, or device
  identifiers are in this repository. Configuration is environment /
  above-web-root config only, with placeholders in the examples.
  Node identity is the generic, configurable `EDGE-NODE-01`.

## Architecture

```
  ┌──────────────────────────── edge device (Termux) ───────────────────────────┐
  │  oc_edge_node.py (FastAPI)                                                  │
  │    Observer loop ── simulated jitter ──► decide_action()                    │
  │    GET /health · GET /verify            (oc_core.py, pure stdlib)           │
  │         │                                                                   │
  │         ├─► offline_audit_buffer.jsonl   (always: local chained copy)       │
  │         ├─► MariaDB oc_telecom_audit     (only if DB_* env complete)        │
  │         └─► HTTPS POST ─► ionos/ingest.php ─► MariaDB                       │
  │                            (only if OC_INGEST_* set; for blocked port 3306) │
  └─────────────────────────────────────────────────────────────────────────────┘

  Browser (GitHub Pages): index.html — same loop, ledger, and hash
  construction in-tab (crypto.subtle), with JSONL export that
  scripts/verify_buffer.py verifies byte-for-byte.
```

Hash chain: `row_hash = SHA-256(prev_hash | canonical-JSON(payload))`,
genesis `prev_hash` = 64 zeroes. Payload fields: `ts`, `node_id`,
`carrier`, `route`, `jitter_ms`, `action`
(`STEADY_STATE` / `SELF_HEAL_FAILOVER` / `SELF_HEAL_RESTORE`).

## Services — honest states

| Service | Where it runs | State |
|---|---|---|
| Browser Observer (simulated jitter loop) | GitHub Pages tab | **ACTIVE — SIMULATED** |
| Hash Ledger (`crypto.subtle`) | GitHub Pages tab | **ACTIVE — SIMULATED** |
| Failover Controller | GitHub Pages tab | **ACTIVE — SIMULATED** |
| JSONL Export | GitHub Pages tab | **ACTIVE — SIMULATED** |
| Termux FastAPI service (`oc_edge_node.py`) | Erik's Termux device | CODE READY — deploy on Termux |
| MariaDB schema (`schema.sql`) | Erik's hosting database | CODE READY — import via phpMyAdmin |
| PHP ingest bridge (`ionos/ingest.php`) | Erik's webspace | CODE READY — deploy on hosting |
| Buffer verifier (`scripts/verify_buffer.py`) | Any Python 3 host | CODE READY — local CLI |
| Enterprise Telecom Reference (`telecom.html`) | GitHub Pages tab | **ACTIVE** — reference only |

## Enterprise Telecom Reference

[`telecom.html`](telecom.html) (markdown edition:
[docs/ENTERPRISE-TELECOM.md](docs/ENTERPRISE-TELECOM.md)) is an architectural
reference companion: core components (PBX/UCaaS, SIP trunking, SBC, CCaaS),
SBC design (B2BUA, media anchoring, NAT pinholes, header normalization, SIP
lifecycle, TLS/SRTP, 1+1 failover), phased PBX→UCaaS/CCaaS migration (audit,
QoS thresholds — including the 30 ms jitter budget this node's observer uses —
CSR/porting/FOC, PSTN models, E911 Kari's Law + RAY BAUM'S Act), and IVR/ACD
routing, with a mapping table back to this edge node and its honest simulated
states.

Corporate context, verified: Waterfield Technologies (a Waterfield Private
Equity Fund I subsidiary) acquired Altura Communication Solutions in June 2021
(<https://waterfield.com/waterfield-news/>); Altura now operates under the
Waterfield Tech brand. **Reference only — no affiliation, partnership,
sponsorship, or endorsement is claimed**, and terms such as "active-partner
shared-organic-source injunction" are not documented legal or technical
frameworks for these companies; no such injunction is presented as real.

## Quickstart

**Dashboard:** open `index.html` (or the GitHub Pages site), press
*Start loop*, watch failovers, *Verify chain*, *Export JSONL*.

**Core + tests (stdlib only, nothing to install):**

```bash
python3 -m unittest discover -s tests -v
python3 scripts/verify_buffer.py offline_audit_buffer.jsonl
```

**Edge service (Termux):**

```bash
pkg update && pkg install -y python
pip install fastapi uvicorn pymysql
cp .env.example .env   # fill in your own values, or export them
uvicorn oc_edge_node:app --host 127.0.0.1 --port 8080
curl -s http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8080/verify
```

With no `DB_*` / `OC_INGEST_*` set, the service runs JSONL-only —
that is the safe default, not an error. Full steps, including the
MariaDB import, the PHP bridge, and `cat`/`sed`/`awk` buffer
inspection, are in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Files

| File | Purpose |
|---|---|
| `index.html` | Self-contained Pages dashboard (no CDN, no external calls) |
| `telecom.html` | Enterprise Telecom Reference page (no CDN; source link only) |
| `docs/ENTERPRISE-TELECOM.md` | Markdown edition of the telecom reference + sources |
| `oc_core.py` | Pure-stdlib core: hashing, failover decision, ledger, JSONL |
| `oc_edge_node.py` | FastAPI wrapper: lifespan worker, `/health`, `/verify`, dual-write |
| `schema.sql` | `oc_telecom_audit` table (MariaDB 11.8) |
| `ionos/ingest.php` | Bearer-token HTTPS ingest bridge (PDO, prepared statements) |
| `ionos/config.example.php` | Placeholder config — real copy lives above the web root |
| `scripts/verify_buffer.py` | Stdlib JSONL chain verifier CLI |
| `tests/test_oc_core.py` | Unittest suite (chain, tamper, failover, JSONL) |
| `docs/DEPLOYMENT.md` | Termux + hosting deployment runbook |
| `.env.example` | Placeholder environment template |

## Corrections to the original spec

The pasted Module 4 spec was built as specified in intent, with these
defects fixed (see SECURITY.md for the sanitization rules):

1. **Hardcoded infrastructure identifiers removed.** The spec embedded
   real database/SFTP hosts, users, and a device-serial-derived node
   label as code defaults. All are now environment/config only, with
   generic defaults (`EDGE-NODE-01`, `carrier-5g`) and placeholders.
2. **Deprecated `@app.on_event("startup")`** → FastAPI `lifespan`
   context manager, with a stop event and thread join on shutdown
   (the original worker could never be stopped).
3. **Hash-chain race.** `persist_event` re-read shared `last_hash`
   after the hash was computed, so concurrent events could chain onto
   a stale `prev_hash`. `Ledger.append` now holds a lock across hash
   computation and the last-hash update; shared state is lock-guarded.
4. **Connection leak.** The DB connection was closed only on success;
   it is now closed in a `finally` block, and driver errors (which can
   echo host/user) are never logged or returned.
5. **DB silently attempted with empty password.** Persistence is now
   disabled unless `DB_HOST`/`DB_NAME`/`DB_USER`/`DB_PASS` are *all*
   set; JSONL dual-write is always on, so the chain survives outages.
6. **Truncated verification command.** The spec's
   `curl -s http://127.0.0` is completed to
   `curl -s http://127.0.0.1:8080/health` in the runbook.
7. **Unlabelled simulated jitter.** The random jitter is now labelled
   SIMULATED in code, payloads' health output, dashboard, and docs.
8. **Unneeded Termux package.** `mariadb-connector-c` is not required:
   PyMySQL is pure Python. The runbook installs only what's used.
9. **No chain verification existed.** Added `GET /verify`, the
   dashboard *Verify chain* button, and `scripts/verify_buffer.py`
   with tamper/reorder detection and tests.
10. **Ingest bridge was only a suggestion.** It is now implemented
    (`ionos/ingest.php`): hashed bearer token with `hash_equals`,
    strict JSON validation, PDO prepared INSERT, config above the
    web root — plus the matching client path in `oc_edge_node.py`.

## License

MIT — see [LICENSE](LICENSE). © Erik Ivan Rivera, DBA D3M13N 𖤐 CAPSULECRAFT.

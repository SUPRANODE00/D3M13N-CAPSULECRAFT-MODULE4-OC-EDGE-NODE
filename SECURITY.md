# Security — Module 4 Observer/Controller

**Erik Ivan Rivera, DBA D3M13N 𖤐 CAPSULECRAFT**

## Sanitization rules for this repository

This project was built from a spec that referenced real
infrastructure. The following must **never** appear in this repo
(code, docs, examples, commit history, or issues):

- Database hosts, database names, database users, or passwords
- SFTP/SSH hosts or users
- Device identifiers of any kind (IMEI, EID, serial numbers, phone
  numbers) or labels derived from them
- Bearer tokens or any other credential

Instead: generic configurable labels (`EDGE-NODE-01`, `carrier-5g`),
environment variables (`.env.example` placeholders), and an
above-web-root PHP config (`ionos/config.example.php` placeholders).
Before every push, grep the tree for identifier patterns from your
hosting/device paperwork and confirm zero hits. If a real credential
is ever pasted into chat, a commit, or an issue, treat it as exposed
and rotate it in the provider panel — deleting the text is not enough.

## Design boundaries

- `external_actions_enabled = false` in every component. The system
  observes its own **simulated** jitter and records decisions; it
  does not reroute traffic, contact third parties, or probe networks.
- Jitter is simulated and labelled as such in code, health output,
  dashboard, and docs. Nothing here is a live measurement.
- The GitHub Pages dashboard is static and in-tab only. It holds no
  credentials and makes no network calls.
- Database persistence is opt-in and all-or-nothing: unless
  `DB_HOST`/`DB_NAME`/`DB_USER`/`DB_PASS` are all set in the
  environment, no connection is attempted. The local JSONL buffer is
  always written, so disabling the DB never loses the audit chain.
- The PHP ingest bridge stores only the SHA-256 **hash** of its
  bearer token, compares with `hash_equals()`, validates every field
  against strict patterns/allowlists, inserts with PDO prepared
  statements (emulation off), caps body size, and returns generic
  errors that never echo host/user/driver details.
- The filled-in `oc_config.php` lives **above the web root** and is
  git-ignored, as are `.env` and `*.jsonl` buffers.
- Error paths in `oc_edge_node.py` deliberately suppress exception
  detail, because database driver errors can echo host/user values
  into logs. Health output exposes booleans, not endpoints.

## Reporting

This is a personal capstone project. If you find a credential or
identifier in this repository, do not quote it publicly — notify the
owner (Erik Ivan Rivera, DBA D3M13N 𖤐 CAPSULECRAFT) so it can be
rotated and purged.

"""Module 4 Capstone — Termux Edge Observer/Controller (FastAPI wrapper).

Attribution: Erik Ivan Rivera, DBA D3M13N 𖤐 CAPSULECRAFT.

Run on the edge device (Android Termux) or any host with Python:

    pip install fastapi uvicorn pymysql
    uvicorn oc_edge_node:app --host 127.0.0.1 --port 8080

Honest-state labelling:
  * Jitter is SIMULATED (random.uniform) — not a live radio/SIP/RTP
    measurement. Every payload and /health response says so.
  * MariaDB persistence is DISABLED unless DB_HOST, DB_NAME, DB_USER
    and DB_PASS are all set in the environment. There are no default
    hosts, users, database names, or passwords in this file.
  * The PHP HTTPS ingest bridge is likewise disabled unless
    OC_INGEST_URL and OC_INGEST_TOKEN are both set.
  * The local JSONL buffer is always written (dual-write), so the
    tamper-evident chain survives DB/network outages.
  * external_actions_enabled = False. This service observes its own
    simulated loop and records it; it does not reroute real traffic.
"""

from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.request
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI

from oc_core import (
    DEFAULT_CARRIER_TAG,
    DEFAULT_NODE_ID,
    DEFAULT_THRESHOLD_MS,
    EXTERNAL_ACTIONS_ENABLED,
    PRIMARY_ROUTE,
    Ledger,
    append_jsonl,
    decide_action,
    make_payload,
    simulated_jitter_ms,
)

# ---------------------------------------------------------------- config
# Environment only. Generic defaults for labels; NO defaults at all for
# any host, user, database, or credential.

NODE_ID = os.getenv("NODE_ID", DEFAULT_NODE_ID)
CARRIER_TAG = os.getenv("CARRIER_TAG", DEFAULT_CARRIER_TAG)
BUFFER_PATH = os.getenv("OC_BUFFER_PATH", "offline_audit_buffer.jsonl")


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, "") or default)
    except ValueError:
        return default


THRESHOLD_MS = _env_float("OC_THRESHOLD_MS", DEFAULT_THRESHOLD_MS)
INTERVAL_SECONDS = max(0.1, _env_float("OC_INTERVAL_SECONDS", 5.0))

_DB_ENV = ("DB_HOST", "DB_NAME", "DB_USER", "DB_PASS")
DB_ENABLED = all(os.getenv(name) for name in _DB_ENV)
INGEST_ENABLED = bool(os.getenv("OC_INGEST_URL") and os.getenv("OC_INGEST_TOKEN"))


def _db_config() -> dict[str, Any]:
    """Built at call time from the environment; never stored or logged."""
    return {
        "host": os.environ["DB_HOST"],
        "port": int(os.getenv("DB_PORT", "3306")),
        "database": os.environ["DB_NAME"],
        "user": os.environ["DB_USER"],
        "password": os.environ["DB_PASS"],
        "autocommit": True,
        "connect_timeout": 5,
    }


# ------------------------------------------------------------------ state

ledger = Ledger()
_state_lock = threading.Lock()
_record_lock = threading.Lock()  # serializes whole ticks: decide -> chain -> write
_state: dict[str, Any] = {
    "active_route": PRIMARY_ROUTE,
    "last_jitter_ms": None,
    "last_action": None,
    "db_connected": False,
    "ingest_ok": False,
    "events_recorded": 0,
}
_stop_event = threading.Event()


def _set_state(**updates: Any) -> None:
    with _state_lock:
        _state.update(updates)


def _get_state() -> dict[str, Any]:
    with _state_lock:
        return dict(_state)


# ------------------------------------------------------------- persistence

def _persist_db(entry: dict[str, Any]) -> bool:
    """Insert one entry into MariaDB. False (never raises) on any failure.

    The connection is closed in a finally block — the pasted spec only
    closed it on the success path, leaking connections on errors.
    """
    if not DB_ENABLED:
        return False
    conn = None
    try:
        import pymysql  # optional dependency, only needed with DB enabled

        conn = pymysql.connect(**_db_config())
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO oc_telecom_audit
                (node_id, carrier_tag, active_route, jitter_ms,
                 action_taken, prev_hash, row_hash)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    entry["node_id"],
                    entry["carrier"],
                    entry["route"],
                    entry["jitter_ms"],
                    entry["action"],
                    entry["prev_hash"],
                    entry["row_hash"],
                ),
            )
        return True
    except Exception:
        # Deliberately no exception detail: driver errors can echo the
        # host/user back into logs. Status is visible via /health.
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _persist_ingest(entry: dict[str, Any]) -> bool:
    """POST one entry to the PHP HTTPS ingest bridge, if configured.

    Use this when direct MariaDB port 3306 is unreachable from the
    edge network (common on shared hosting + mobile carriers): the
    bridge runs beside the database and receives over HTTPS/443.
    The bearer token travels in the Authorization header only and is
    never logged.
    """
    if not INGEST_ENABLED:
        return False
    request = urllib.request.Request(
        os.environ["OC_INGEST_URL"],
        data=json.dumps(entry).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {os.environ['OC_INGEST_TOKEN']}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return 200 <= response.status < 300
    except (urllib.error.URLError, TimeoutError, ValueError):
        return False


def record_event(jitter_ms: float) -> dict[str, Any]:
    """One Observer/Controller tick: decide, chain, dual-write.

    The record lock spans the whole tick so a route decision can
    never interleave with another tick's chain append.
    """
    with _record_lock:
        return _record_event_locked(jitter_ms)


def _record_event_locked(jitter_ms: float) -> dict[str, Any]:
    with _state_lock:
        current_route = _state["active_route"]
    new_route, action = decide_action(jitter_ms, THRESHOLD_MS, current_route)
    payload = make_payload(
        node_id=NODE_ID,
        carrier=CARRIER_TAG,
        route=new_route,
        jitter_ms=jitter_ms,
        action=action,
    )
    # Ledger.append holds its own lock across hash + last-hash update,
    # so prev_hash always matches the hash that was actually computed.
    entry = ledger.append(payload)
    append_jsonl(BUFFER_PATH, entry)  # always: local tamper-evident copy
    db_ok = _persist_db(entry)
    ingest_ok = _persist_ingest(entry)
    _set_state(
        active_route=new_route,
        last_jitter_ms=entry["jitter_ms"],
        last_action=action,
        db_connected=db_ok if DB_ENABLED else False,
        ingest_ok=ingest_ok if INGEST_ENABLED else False,
        events_recorded=len(ledger),
    )
    return entry


def _observer_loop() -> None:
    while not _stop_event.is_set():
        record_event(simulated_jitter_ms())  # SIMULATED jitter
        _stop_event.wait(INTERVAL_SECONDS)


# --------------------------------------------------------------------- app

@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Start/stop the observer thread with the app.

    Replaces the pasted spec's deprecated @app.on_event("startup"),
    which also had no shutdown path — the thread could not be stopped.
    """
    _stop_event.clear()
    worker = threading.Thread(target=_observer_loop, name="oc-observer", daemon=True)
    worker.start()
    try:
        yield
    finally:
        _stop_event.set()
        worker.join(timeout=INTERVAL_SECONDS + 2)


app = FastAPI(title="Organic Telecom Observer/Controller (SIMULATED jitter)", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, Any]:
    state = _get_state()
    return {
        "status": "online",
        "service": "oc-edge-node",
        "node_id": NODE_ID,
        "carrier": CARRIER_TAG,
        "jitter_source": "SIMULATED",
        "threshold_ms": THRESHOLD_MS,
        "interval_seconds": INTERVAL_SECONDS,
        "active_route": state["active_route"],
        "last_jitter_ms": state["last_jitter_ms"],
        "last_action": state["last_action"],
        "events_recorded": state["events_recorded"],
        "last_hash": ledger.last_hash,
        "db_enabled": DB_ENABLED,
        "db_connected": state["db_connected"],
        "ingest_bridge_enabled": INGEST_ENABLED,
        "ingest_bridge_ok": state["ingest_ok"],
        "buffer_path": BUFFER_PATH,
        "external_actions_enabled": EXTERNAL_ACTIONS_ENABLED,
    }


@app.get("/verify")
def verify() -> dict[str, Any]:
    ok, errors = ledger.verify()
    return {
        "chain_valid": ok,
        "entries": len(ledger),
        "last_hash": ledger.last_hash,
        "errors": errors,
        "external_actions_enabled": EXTERNAL_ACTIONS_ENABLED,
    }

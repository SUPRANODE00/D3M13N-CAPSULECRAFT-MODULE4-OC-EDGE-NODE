"""Module 4 Capstone — Observer/Controller core (pure standard library).

Attribution: Erik Ivan Rivera, DBA D3M13N 𖤐 CAPSULECRAFT.

This module contains only the testable, dependency-free logic:
SHA-256 hash chaining, failover decisions, and a JSONL audit buffer.

Honest-state labelling:
  * Jitter produced here is SIMULATED (random), never a live radio,
    SIP, or RTP measurement.
  * Nothing in this module performs external actions.
    external_actions_enabled = False, always, in this codebase.
"""

from __future__ import annotations

import hashlib
import json
import random
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

EXTERNAL_ACTIONS_ENABLED = False

GENESIS_HASH = "0" * 64
PRIMARY_ROUTE = "primary-sbc-01"
FAILOVER_ROUTE = "failover-sbc-02"

ACTION_STEADY = "STEADY_STATE"
ACTION_FAILOVER = "SELF_HEAL_FAILOVER"
ACTION_RESTORE = "SELF_HEAL_RESTORE"

DEFAULT_NODE_ID = "EDGE-NODE-01"
DEFAULT_CARRIER_TAG = "carrier-5g"
DEFAULT_THRESHOLD_MS = 30.0

# Fields that make up the hashed payload, in canonical (sorted) order.
PAYLOAD_FIELDS = ("action", "carrier", "jitter_ms", "node_id", "route", "ts")


def utc_now_iso() -> str:
    """Current UTC time as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


def canonical_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Return only the hashed fields, so extra keys cannot alter the hash."""
    return {field: payload[field] for field in PAYLOAD_FIELDS}


def compute_hash(prev_hash: str, payload: dict[str, Any]) -> str:
    """SHA-256 over ``prev_hash | canonical-json(payload)``.

    The browser dashboard uses the identical construction
    (``prev_hash + "|" + JSON.stringify(sortedPayload)``), so a chain
    exported from the page verifies with ``scripts/verify_buffer.py``
    and vice versa. Note Python's json separators are (', ', ': ');
    the dashboard reproduces that spacing exactly.
    """
    raw = f"{prev_hash}|{json.dumps(canonical_payload(payload), sort_keys=True)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def decide_action(
    jitter_ms: float,
    threshold_ms: float,
    active_route: str,
) -> tuple[str, str]:
    """Pure failover decision. Returns (new_route, action).

    jitter >  threshold on primary  -> failover route, SELF_HEAL_FAILOVER
    jitter <= threshold on failover -> primary route,  SELF_HEAL_RESTORE
    otherwise                       -> unchanged,      STEADY_STATE
    """
    if jitter_ms > threshold_ms and active_route == PRIMARY_ROUTE:
        return FAILOVER_ROUTE, ACTION_FAILOVER
    if jitter_ms <= threshold_ms and active_route == FAILOVER_ROUTE:
        return PRIMARY_ROUTE, ACTION_RESTORE
    return active_route, ACTION_STEADY


def simulated_jitter_ms(rng: Optional[random.Random] = None) -> float:
    """SIMULATED jitter in milliseconds. Not a measurement of any link."""
    source = rng if rng is not None else random
    return round(source.uniform(8.0, 46.0), 2)


def make_payload(
    *,
    node_id: str,
    carrier: str,
    route: str,
    jitter_ms: float,
    action: str,
    ts: Optional[str] = None,
) -> dict[str, Any]:
    return {
        "ts": ts or utc_now_iso(),
        "node_id": node_id,
        "carrier": carrier,
        "route": route,
        "jitter_ms": round(float(jitter_ms), 2),
        "action": action,
    }


class Ledger:
    """Thread-safe in-memory hash-chained ledger.

    Each entry is ``{"prev_hash": ..., "row_hash": ..., **payload}`` —
    the same shape written to the JSONL buffer and exported from the
    browser dashboard.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: list[dict[str, Any]] = []
        self._last_hash = GENESIS_HASH

    @property
    def last_hash(self) -> str:
        with self._lock:
            return self._last_hash

    @property
    def entries(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(entry) for entry in self._entries]

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def append(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Append one payload atomically; returns the chained entry.

        Holding the lock across hash computation and the last-hash
        update is the fix for the pasted spec's race, where
        ``persist_event`` re-read shared state after the hash was
        computed and concurrent events could chain onto a stale
        prev_hash.
        """
        with self._lock:
            prev_hash = self._last_hash
            row_hash = compute_hash(prev_hash, payload)
            entry = {"prev_hash": prev_hash, "row_hash": row_hash, **canonical_payload(payload)}
            self._entries.append(entry)
            self._last_hash = row_hash
            return dict(entry)

    def verify(self) -> tuple[bool, list[str]]:
        return verify_chain(self.entries)


def verify_chain(entries: Iterable[dict[str, Any]]) -> tuple[bool, list[str]]:
    """Verify prev-hash linkage and every row hash.

    Returns (ok, errors). Errors name the 1-based entry position so a
    tampered or reordered line can be located in the JSONL buffer.
    """
    errors: list[str] = []
    expected_prev = GENESIS_HASH
    for position, entry in enumerate(entries, start=1):
        try:
            prev_hash = entry["prev_hash"]
            row_hash = entry["row_hash"]
            payload = canonical_payload(entry)
        except (KeyError, TypeError) as exc:
            errors.append(f"entry {position}: missing field {exc}")
            continue
        if prev_hash != expected_prev:
            errors.append(
                f"entry {position}: prev_hash does not match previous row_hash"
            )
        if compute_hash(prev_hash, payload) != row_hash:
            errors.append(f"entry {position}: row_hash mismatch (tampered or corrupt)")
        expected_prev = row_hash
    return (not errors, errors)


def append_jsonl(path: str | Path, entry: dict[str, Any]) -> None:
    """Append one entry as a JSON line (creates parent dirs)."""
    target = Path(path)
    if target.parent and str(target.parent) not in ("", "."):
        target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")


def write_jsonl(path: str | Path, entries: Iterable[dict[str, Any]]) -> int:
    """Write all entries to ``path`` (overwrites). Returns the count."""
    target = Path(path)
    if target.parent and str(target.parent) not in ("", "."):
        target.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with target.open("w", encoding="utf-8") as handle:
        for entry in entries:
            handle.write(json.dumps(entry, sort_keys=True) + "\n")
            count += 1
    return count


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    """Read a JSONL buffer, skipping blank lines.

    Raises ValueError naming the line number on malformed JSON, so a
    corrupt buffer fails loudly instead of verifying as empty.
    """
    entries: list[dict[str, Any]] = []
    with Path(path).open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"line {line_number}: invalid JSON ({exc.msg})") from exc
    return entries

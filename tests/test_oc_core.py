"""Stdlib unittest suite for oc_core. Run from the repo root:

    python3 -m unittest discover -s tests -v
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import oc_core
from oc_core import (
    ACTION_FAILOVER,
    ACTION_RESTORE,
    ACTION_STEADY,
    FAILOVER_ROUTE,
    GENESIS_HASH,
    PRIMARY_ROUTE,
    Ledger,
    append_jsonl,
    compute_hash,
    decide_action,
    make_payload,
    read_jsonl,
    verify_chain,
    write_jsonl,
)


def sample_payload(route=PRIMARY_ROUTE, jitter=12.5, action=ACTION_STEADY, ts="2026-01-01T00:00:00+00:00"):
    return make_payload(
        node_id="EDGE-NODE-01",
        carrier="carrier-5g",
        route=route,
        jitter_ms=jitter,
        action=action,
        ts=ts,
    )


class HashChainTests(unittest.TestCase):
    def test_genesis_and_linkage(self):
        ledger = Ledger()
        first = ledger.append(sample_payload())
        second = ledger.append(sample_payload(jitter=20.0, ts="2026-01-01T00:00:05+00:00"))
        self.assertEqual(first["prev_hash"], GENESIS_HASH)
        self.assertEqual(second["prev_hash"], first["row_hash"])
        self.assertEqual(len(first["row_hash"]), 64)

    def test_valid_chain_verifies(self):
        ledger = Ledger()
        for i in range(5):
            ledger.append(sample_payload(jitter=10.0 + i, ts=f"2026-01-01T00:00:0{i}+00:00"))
        ok, errors = ledger.verify()
        self.assertTrue(ok, errors)
        self.assertEqual(errors, [])

    def test_empty_chain_verifies(self):
        ok, errors = verify_chain([])
        self.assertTrue(ok)
        self.assertEqual(errors, [])

    def test_tampered_jitter_detected(self):
        ledger = Ledger()
        ledger.append(sample_payload())
        ledger.append(sample_payload(jitter=20.0, ts="2026-01-01T00:00:05+00:00"))
        entries = ledger.entries
        entries[0]["jitter_ms"] = 999.99  # tamper after hashing
        ok, errors = verify_chain(entries)
        self.assertFalse(ok)
        self.assertTrue(any("entry 1" in e and "row_hash" in e for e in errors), errors)

    def test_reordered_entries_detected(self):
        ledger = Ledger()
        ledger.append(sample_payload())
        ledger.append(sample_payload(jitter=20.0, ts="2026-01-01T00:00:05+00:00"))
        entries = ledger.entries
        ok, errors = verify_chain([entries[1], entries[0]])
        self.assertFalse(ok)
        self.assertTrue(any("prev_hash" in e for e in errors), errors)

    def test_compute_hash_deterministic_and_sensitive(self):
        payload = sample_payload()
        self.assertEqual(compute_hash(GENESIS_HASH, payload), compute_hash(GENESIS_HASH, dict(payload)))
        changed = dict(payload, action=ACTION_FAILOVER)
        self.assertNotEqual(compute_hash(GENESIS_HASH, payload), compute_hash(GENESIS_HASH, changed))


class FailoverDecisionTests(unittest.TestCase):
    def test_high_jitter_on_primary_fails_over(self):
        route, action = decide_action(45.0, 30.0, PRIMARY_ROUTE)
        self.assertEqual((route, action), (FAILOVER_ROUTE, ACTION_FAILOVER))

    def test_low_jitter_on_failover_restores(self):
        route, action = decide_action(10.0, 30.0, FAILOVER_ROUTE)
        self.assertEqual((route, action), (PRIMARY_ROUTE, ACTION_RESTORE))

    def test_steady_states(self):
        self.assertEqual(decide_action(10.0, 30.0, PRIMARY_ROUTE), (PRIMARY_ROUTE, ACTION_STEADY))
        self.assertEqual(decide_action(45.0, 30.0, FAILOVER_ROUTE), (FAILOVER_ROUTE, ACTION_STEADY))

    def test_threshold_boundary_is_steady_on_primary(self):
        # jitter == threshold does not fail over; on failover it restores.
        self.assertEqual(decide_action(30.0, 30.0, PRIMARY_ROUTE), (PRIMARY_ROUTE, ACTION_STEADY))
        self.assertEqual(decide_action(30.0, 30.0, FAILOVER_ROUTE), (PRIMARY_ROUTE, ACTION_RESTORE))


class JsonlRoundtripTests(unittest.TestCase):
    def test_write_read_verify_roundtrip(self):
        ledger = Ledger()
        for i in range(3):
            ledger.append(sample_payload(jitter=11.0 + i, ts=f"2026-01-01T00:00:0{i}+00:00"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "buffer.jsonl"
            self.assertEqual(write_jsonl(path, ledger.entries), 3)
            loaded = read_jsonl(path)
        self.assertEqual(loaded, ledger.entries)
        ok, errors = verify_chain(loaded)
        self.assertTrue(ok, errors)

    def test_append_jsonl_accumulates(self):
        ledger = Ledger()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "buffer.jsonl"
            append_jsonl(path, ledger.append(sample_payload()))
            append_jsonl(path, ledger.append(sample_payload(jitter=20.0, ts="2026-01-01T00:00:05+00:00")))
            loaded = read_jsonl(path)
        self.assertEqual(len(loaded), 2)
        ok, _ = verify_chain(loaded)
        self.assertTrue(ok)

    def test_malformed_line_raises_with_line_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "buffer.jsonl"
            path.write_text('{"ok": true}\nnot-json\n', encoding="utf-8")
            with self.assertRaises(ValueError) as ctx:
                read_jsonl(path)
        self.assertIn("line 2", str(ctx.exception))


class LabellingTests(unittest.TestCase):
    def test_external_actions_disabled(self):
        self.assertFalse(oc_core.EXTERNAL_ACTIONS_ENABLED)

    def test_simulated_jitter_range(self):
        for _ in range(200):
            value = oc_core.simulated_jitter_ms()
            self.assertGreaterEqual(value, 8.0)
            self.assertLessEqual(value, 46.0)


if __name__ == "__main__":
    unittest.main()

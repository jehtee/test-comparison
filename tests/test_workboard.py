"""Synthetic fixtures only: no real boards, tokens, networking or inference."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from comparison.runner import Journal, Notifier, project
from comparison.workboard import WorkBoardChannel


class WorkBoardTests(unittest.TestCase):
    def setUp(self):
        scratch = Path(os.environ["TMPDIR"]).resolve()
        if scratch.is_relative_to(Path.home() / "workspaces"):
            raise RuntimeError("synthetic fixture must be outside ~/workspaces")
        self.temp = tempfile.TemporaryDirectory(prefix="synthetic-workboard-", dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.board = self.root / "board"
        self.folder = self.board
        self.status_path = self.board.parent / ".workboard" / "status.json"
        self.url = "https://results.invalid/comparison/run-1"
        self.channel = WorkBoardChannel(self.board, self.url)
        self.notice = dict(id="notice-1", notice_kind="start", payload={})

    def events(self):
        return [json.loads(line) for line in (self.folder / "events.jsonl").read_text().splitlines()]

    def status(self, event, **changes):
        value = dict(confirmed=True, event=event, receipt="external-receipt-1")
        value.update(changes)
        target = self.status_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value))
        self.assertEqual(json.loads(target.read_text()), value)

    def test_exact_event_and_progress_readback_no_self_confirmation(self):
        with patch("comparison.workboard.time.time", return_value=1234567890.75):
            result = self.channel.deliver(self.notice)
        event, = self.events()
        self.assertEqual(set(event), {"ts", "event", "step", "agent", "delegated_by",
                                      "purpose", "status", "note"})
        self.assertIs(type(event["ts"]), int)
        self.assertEqual(event["ts"], 1234567890)
        self.assertEqual((event["event"], event["step"], event["status"]),
                         ("start", "start", "running"))
        self.assertEqual(event["agent"], "hermes")
        self.assertEqual(event["delegated_by"], "owner -> sponsor (claude) -> hermes")
        self.assertEqual(event["purpose"], "Model comparison (tests/test-comparison)")
        self.assertIn(self.url, event["note"])
        self.assertEqual(json.loads(event["note"])["notice"], self.notice)
        self.assertEqual(json.loads((self.folder / "log.txt").read_text()), event)
        self.assertEqual(result, dict(confirmed=False, channel="workboard", receipt=None))
        self.assertFalse(self.status_path.exists())
        self.assertFalse((self.board / ".workboard").exists())

    def test_external_confirmation_and_restart_dedup(self):
        self.channel.deliver(self.notice)
        event, = self.events()
        self.status(event)
        before = self.status_path.read_bytes()
        restarted = WorkBoardChannel(self.board, self.url)
        self.assertEqual(restarted.deliver(self.notice),
                         dict(confirmed=True, channel="workboard", receipt="external-receipt-1"))
        self.assertEqual(self.events(), [event])
        self.assertEqual((self.folder / "log.txt").read_text().count("\n"), 1)
        self.assertEqual(self.status_path.read_bytes(), before)

    def test_pending_malformed_and_every_event_field_mismatch(self):
        self.channel.deliver(self.notice)
        event, = self.events()
        for field in event:
            changed = dict(event, **{field: "mismatch"})
            self.status(changed)
            self.assertFalse(self.channel.deliver(self.notice)["confirmed"], field)
        for changes in ({"confirmed": False}, {"confirmed": "true"}, {"receipt": ""},
                        {"receipt": 4}, {"unexpected": True}, {"receipt": "  "}):
            self.status(event, **changes)
            self.assertFalse(self.channel.deliver(self.notice)["confirmed"])
        for raw in ("{", "null", "[]", "{}"):
            self.status_path.write_text(raw)
            self.assertFalse(self.channel.deliver(self.notice)["confirmed"])
        self.assertEqual(len(self.events()), 1)

    def test_only_configured_status_is_used(self):
        self.channel.deliver(self.notice)
        event, = self.events()
        wrong = self.board / "status.json"
        wrong.write_text(json.dumps(dict(confirmed=True, event=event, receipt="wrong-target")))
        self.assertFalse(self.channel.deliver(self.notice)["confirmed"])
        other = WorkBoardChannel(self.root / "other" / "board", self.url)
        other.deliver(self.notice)
        self.status(event)
        self.assertFalse(other.deliver(self.notice)["confirmed"])

    def test_explicit_status_path_and_unknown_collector_schema(self):
        explicit = self.root / "synthetic-status.json"
        channel = WorkBoardChannel(self.board, self.url, status_path=explicit)
        channel.deliver(self.notice)
        event, = self.events()
        self.status(event)
        self.assertFalse(channel.deliver(self.notice)["confirmed"])
        explicit.write_text(json.dumps({"status": "delivered", "owner": True}))
        self.assertFalse(channel.deliver(self.notice)["confirmed"])
        explicit.write_text(json.dumps(dict(confirmed=True, event=event, receipt="synthetic")))
        self.assertEqual(channel.deliver(self.notice)["receipt"], "synthetic")

    def test_mapping_validation_and_conflicting_retry(self):
        for index, kind in enumerate(("start", "progress", "end", "fault/stall")):
            self.channel.deliver(dict(id=str(index), notice_kind=kind, payload={}))
        self.assertEqual([(e["event"], e["status"]) for e in self.events()],
                         [("start", "running"), ("step", "running"),
                          ("end", "done"), ("step", "failed")])
        explicit = dict(id="custom", notice_kind="update",
                        payload=dict(event="end", step="grading", status="failed"))
        self.channel.deliver(explicit)
        self.assertEqual(self.events()[-1]["step"], "grading")
        with self.assertRaises(ValueError):
            self.channel.deliver(dict(explicit, payload={}))
        for payload in ({"event": "bad"}, {"status": "pending"}, {"step": ""}):
            with self.assertRaises(ValueError):
                self.channel.deliver(dict(self.notice, payload=payload))
        with self.assertRaises(ValueError):
            WorkBoardChannel(self.board, "not-a-url")

    def test_notifier_retries_until_external_acknowledgement(self):
        journal = Journal(self.root / "runner.jsonl")
        notifier = Notifier(journal, self.channel)
        notice_id = notifier.send("start", step="step3")
        self.assertFalse(project(journal.read())["notices"][notice_id]["confirmed"])
        event, = self.events()
        self.status(event)
        notifier.retry()
        delivered = project(journal.read())["notices"][notice_id]
        self.assertTrue(delivered["confirmed"])
        self.assertEqual(delivered["channel"], "workboard")
        self.assertEqual(delivered["receipt"], "external-receipt-1")
        self.assertEqual(self.events(), [event])


if __name__ == "__main__":
    unittest.main()

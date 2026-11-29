"""Filesystem-only Work board channel; never an owner-delivery channel."""
import fcntl
import json
import os
from pathlib import Path
import time
from urllib.parse import urlsplit


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _append_verified(handle, text):
    handle.seek(0, os.SEEK_END)
    offset = handle.tell()
    handle.write(text)
    handle.flush()
    os.fsync(handle.fileno())
    handle.seek(offset)
    if handle.read() != text:
        raise OSError("board append readback failed")


class WorkBoardChannel:
    """Synthetic, explicitly configured board; no discovery or owner delivery.

    WorkBoardChannel(board_folder, results_url).deliver(notice) implements
    runner.Notifier's channel contract. Append-only events.jsonl and log.txt live
    directly in board_folder. Status defaults to board_folder.parent/.workboard/
    status.json, or an explicitly configured status_path; it is ONLY read.
    Each notice is {id: nonempty str, notice_kind: str, payload: dict}.
    Optional payload event/step/status select event start|step|end, a nonempty
    step name, and status running|done|failed. Defaults: kind start/end maps to
    that event, otherwise step; step defaults to kind; end defaults to done,
    fault/stall to failed, otherwise running. note is canonical JSON containing
    the original notice and results_url. This preserves notice IDs for durable
    retry deduplication, including after restart; conflicting reuse fails closed.
    Events have EXACTLY ts,event,step,agent,delegated_by,purpose,status,note;
    ts is integer epoch seconds. log.txt contains the same JSON progress lines.
    STRICT SYNTHETIC RECEIPT CONTRACT ONLY: a fixture consumer writes exactly
    {"confirmed": true, "event": <entire emitted event>, "receipt": <nonempty str>}.
    Missing, invalid, pending or mismatched status returns confirmed=False.
    Equality includes ts and note, not merely the step. No receipt is invented.
    The real collector schema is unknown; integration and real owner delivery
    confirmation remain unresolved. Unknown schemas always fail closed.
    File locking serializes this channel's writers; damaged JSONL fails closed.
    """
    def __init__(self, board_folder, results_url, status_path=None):
        if not str(board_folder).strip():
            raise ValueError("explicit board folder required")
        url = urlsplit(results_url)
        if url.scheme not in ("http", "https") or not url.netloc:
            raise ValueError("absolute http(s) results URL required")
        self.folder = Path(board_folder).expanduser().absolute()
        self.status_path = (Path(status_path).expanduser().absolute() if status_path is not None
                            else self.folder.parent / ".workboard" / "status.json")
        self.results_url = results_url

    def deliver(self, notice):
        if (not isinstance(notice, dict) or set(notice) != {"id", "notice_kind", "payload"}
                or not isinstance(notice["id"], str) or not notice["id"]
                or not isinstance(notice["notice_kind"], str) or not notice["notice_kind"]
                or not isinstance(notice["payload"], dict)):
            raise ValueError("invalid notice")
        kind, payload = notice["notice_kind"], notice["payload"]
        event: dict = dict(event=payload.get("event", kind if kind in ("start", "end") else "step"),
                     step=payload.get("step", kind), agent="hermes",
                     delegated_by="owner -> sponsor (claude) -> hermes",
                     purpose="Model comparison (tests/test-comparison)",
                     status=payload.get("status", "failed" if kind == "fault/stall" else
                                        "done" if kind == "end" else "running"),
                     note=_json(dict(notice=notice, results_url=self.results_url)))
        if (event["event"] not in ("start", "step", "end")
                or event["status"] not in ("running", "done", "failed")
                or not isinstance(event["step"], str) or not event["step"].strip()):
            raise ValueError("invalid board event")
        self.folder.mkdir(parents=True, exist_ok=True)
        with (self.folder / "events.jsonl").open("a+", encoding="utf-8") as events:
            fcntl.flock(events, fcntl.LOCK_EX)
            events.seek(0)
            previous = []
            for line in events:
                if not line.endswith("\n"):
                    raise ValueError("incomplete board event")
                stored = json.loads(line)
                original = json.loads(stored["note"])["notice"]
                if original["id"] == notice["id"]:
                    previous.append(stored)
            if previous:
                stored = previous[0]
                if (len(previous) != 1 or set(stored) != set(event) | {"ts"}
                        or type(stored["ts"]) is not int
                        or _json({k: v for k, v in stored.items() if k != "ts"}) != _json(event)):
                    raise ValueError("notice ID conflict or corrupt duplicate")
                event = stored
            else:
                event["ts"] = int(time.time())
                _append_verified(events, _json(event) + "\n")
            line = _json(event) + "\n"
            with (self.folder / "log.txt").open("a+", encoding="utf-8") as log:
                log.seek(0)
                if line not in log.readlines():
                    _append_verified(log, line)
        return self.confirm(event)

    def confirm(self, event) -> dict:
        result = dict(confirmed=False, channel="workboard", receipt=None)
        try:
            status = json.loads(self.status_path.read_text(encoding="utf-8"))
            if (isinstance(status, dict) and set(status) == {"confirmed", "event", "receipt"}
                    and status["confirmed"] is True and _json(status["event"]) == _json(event)
                    and isinstance(status["receipt"], str) and status["receipt"].strip()):
                result.update(confirmed=True, receipt=status["receipt"])
        except (OSError, ValueError, TypeError):
            pass
        return result


class ArtifactBoardChannel(WorkBoardChannel):
    """Owner-authorized local spool; confirms durable writes, not relay delivery."""
    def confirm(self, event) -> dict:
        return dict(confirmed=True, channel='artifact-board',
                    receipt='durable-local-write:' + str(event['ts']))

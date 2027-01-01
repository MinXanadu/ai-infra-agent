"""End-to-end HTTP contracts. No paid API calls or external recipients."""
import datetime as dt
import json
import os
import subprocess
import sys
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen
from zoneinfo import ZoneInfo
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import briefing as b
import inbox

NOW = dt.datetime(2026, 6, 15, 10, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
QUOTE = "The utility commissioned 84 racks after a signed load test."
BODY = QUOTE + " The site published a dated acceptance certificate for phase one."


@contextmanager
def running(http):
    with http:
        thread = threading.Thread(target=http.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{http.server_port}"
        finally:
            http.shutdown()
            thread.join()


@pytest.fixture
def local(tmp_path, monkeypatch):
    for key in b.DEFAULTS:
        monkeypatch.delenv(key, raising=False)
    flags = dict(push=200, quote=QUOTE, date=NOW.date().isoformat(), body=BODY)
    calls = []

    class Endpoint(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, req, self.headers))
            code = 200
            if self.path == "/search":
                assert self.headers["Authorization"] == "Bearer search-test"
                assert req["include_raw_content"] and req["include_published_date"]
                sources = [dict(title="Test <script>", url=f"https://{host}.example/site",
                                raw_content=flags["body"], published_date=flags["date"])
                           for host in ("one", "one", "two")]
                reply = {"results": sources}
            elif self.path == "/model":
                assert self.headers["Authorization"] == "Bearer model-test"
                assert req["response_format"]["type"] == "json_object"
                assert "search-test" not in str(req)
                item = dict(finding="验收完成 <script>", mechanism="可用容量增加",
                            alternative="分期交付", reversal="验收记录撤回", next_check="复核计量表",
                            priority="high", citations=[dict(source=i, quote=flags["quote"]) for i in (1, 2)])
                reply = {"choices": [{"message": {"content": json.dumps({"findings": [item]})}}]}
            else:
                assert self.path == "/push"
                assert not self.headers.get("Authorization")
                assert self.headers["Idempotency-Key"]
                assert "model-test" not in str(req) and "search-test" not in str(req)
                code = flags["push"]
                reply = {}
            self.send_response(code)
            self.end_headers()
            self.wfile.write(json.dumps(reply).encode())

    with running(ThreadingHTTPServer(("127.0.0.1", 0), Endpoint)) as url:
        path = tmp_path / "config"
        path.write_text(f"""OPENAI_API_KEY=model-test
TAVILY_API_KEY=search-test
SEARCH_URL={url}/search
MODEL_URL={url}/model
PUSH_URL={url}/push
TOPICS=AI grid
""")
        yield b.config(path), tmp_path / "reports", calls, flags, path


def test_monday_and_inbox(local):
    cfg, base, calls, flags, _ = local
    assert b.tick(cfg, base, "tick", NOW.replace(hour=7)) == 0
    assert not calls
    assert b.tick(cfg, base, "tick", NOW.replace(hour=8)) == 0
    assert [x[0] for x in calls] == ["/search", "/model", "/push"]
    assert b.tick(cfg, base, "tick", NOW) == 0
    assert b.tick(cfg, base, "tick", NOW) == 0
    assert len(calls) == 6
    assert calls[3][1]["time_range"] == "week"
    assert calls[-1][1]["id"] == "2026-06-15-weekly"
    report = json.loads((base / "2026-06-15-weekly/brief.json").read_text())
    assert report["history"] == ["2026-06-15-daily"]
    assert len(report["sources"]) == 2
    assert report["findings"][0]["priority"] == "high"
    with running(inbox.server(base, 0)) as url:
        assert len(json.load(urlopen(url + "/index"))) == 2
        page = urlopen(url + "/2026-06-15-weekly").read().decode()
        assert "验收完成" in page and "<script>" not in page and QUOTE in page
        assert page == calls[-1][1]["html"]
        with pytest.raises(b.urllib.error.HTTPError):
            urlopen(url + "/2026-06-15-weekly/brief.json")


def test_retry_without_research(local):
    cfg, base, calls, flags, _ = local
    flags["push"] = 503
    assert b.tick(cfg, base, "daily", NOW) == 1
    assert list(base.glob("*/pending.json"))
    flags["push"] = 204
    assert b.tick(cfg, base, "retry", NOW) == 0
    assert list(base.glob("*/sent.json"))
    assert calls[-1][2]["Idempotency-Key"] == calls[-2][2]["Idempotency-Key"]
    assert [r[0] for r in calls] == ["/search", "/model", "/push", "/push"]


@pytest.mark.parametrize("change", [{"quote": "This quotation was fabricated."},
                                    {"body": ""}, {"date": "2030-02-01"}, {"date": None}])
def test_bad_evidence_stops_delivery(local, change):
    cfg, base, calls, flags, _ = local
    flags.update(change)
    assert b.tick(cfg, base, "daily", NOW) == 1
    assert not list(base.glob("*/brief.md"))
    assert "/push" not in [r[0] for r in calls]


def test_cli_and_discord(local):
    cfg, base, calls, flags, path = local
    path.write_text(path.read_text() + "PUSH_FORMAT=discord\n")
    flags["date"] = dt.datetime.now(NOW.tzinfo).date().isoformat()
    args = [sys.executable, "-B", str(ROOT / "scripts/briefing.py"), "daily",
            "--config", str(path), "--directory", str(base)]
    result = subprocess.run(args, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "model-test" not in result.stdout + result.stderr
    assert calls[-1][1]["allowed_mentions"] == {"parse": []}


def test_archive_and_no_push(local):
    cfg, base, calls, flags, path = local
    cfg["PUSH_URL"] = ""
    assert b.tick(cfg, base, "daily", NOW) == 0
    flags["body"] = ""
    assert b.tick(cfg, base, "weekly", NOW + dt.timedelta(days=3)) == 0
    assert not list(base.glob("*/pending.json"))
    assert calls[-1][0] == "/model"
    assert QUOTE in str(calls[-1][1])


def test_schedule_and_configuration(local):
    cfg, base, calls, flags, path = local
    cfg["QUARTERLY"] = "on"
    assert "quarterly" in b.due(cfg, NOW.replace(month=1))
    path.write_text("OPENAI_API_KEY=x\nTAVILY_API_KEY=y\nPUSH_URL=http://example.org\n")
    with pytest.raises(ValueError):
        b.config(path)


def test_repeated_evidence_and_budget(local):
    cfg, base, calls, flags, path = local
    cfg["DAILY_PUSH"] = "important"
    assert b.tick(cfg, base, "daily", NOW) == 0
    assert b.tick(cfg, base, "daily", NOW + dt.timedelta(days=1)) == 0
    assert len([c for c in calls if c[0] == "/push"]) == 1
    flags["body"] = ""
    calls.clear()
    for _ in range(5):
        assert b.tick(cfg, base, "tick", NOW + dt.timedelta(days=2)) == 1
    assert len(calls) == 3


def test_keys_only(local):
    cfg, base, calls, flags, path = local
    path.write_text("OPENAI_API_KEY=model-test\nTAVILY_API_KEY=search-test\n")
    defaults = b.config(path)
    assert defaults["INBOX"] == "on" and not defaults["PUSH_URL"]
    assert list(b.due(defaults, NOW)) == ["daily", "weekly"]


def test_background_service(local):
    import time
    cfg, base, calls, flags, path = local
    flags["date"] = dt.datetime.now(NOW.tzinfo).date().isoformat()
    path.write_text(path.read_text() + "INBOX=off\nDAILY_AT=00:00\n")
    args = [sys.executable, "-B", str(ROOT / "scripts/briefing.py"), "serve",
            "--config", str(path), "--directory", str(base)]
    process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for _ in range(100):
            if list(base.glob("*-daily/sent.json")) or process.poll() is not None:
                break
            time.sleep(0.05)
        assert list(base.glob("*-daily/sent.json"))
        assert process.poll() is None
    finally:
        process.terminate()
        process.communicate(timeout=5)

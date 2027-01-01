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
                item = dict(category="power", subject="Demo grid", change="Initial", finding="验收完成 <script>", mechanism="可用容量增加",
                            alternative="分期交付", reversal="验收记录撤回", next_check="复核计量表",
                            priority="high", citations=[dict(source=i, quote=flags["quote"]) for i in (1, 2)])
                response = {"findings": [item]}
                item["measurement"] = flags.get("measurement")
                if flags.get("forecast"):
                    item["forecast"] = flags["forecast"]
                if req["messages"][0]["content"].startswith("You are a separate"):
                    response = {"verdict":flags.get("verdict","approve"), "reason":"Reviewed excerpts",
                                "checks":dict(evidence=True, scope=True, countercase=True, forecast=True)}
                if req["messages"][0]["content"].startswith("Independently extract"):
                    assert "probability" not in req["messages"][1]["content"]
                    assert "threshold" not in req["messages"][1]["content"]
                    response = dict(status="observed", value=flags.get(req["model"], 84),
                                    source=1, quote=flags["body"])
                reply = {"choices": [{"message": {"content": json.dumps(response)}}]}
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
    assert [x[0] for x in calls] == ["/search", "/model", "/model", "/push"]
    assert b.tick(cfg, base, "tick", NOW) == 0
    assert b.tick(cfg, base, "tick", NOW) == 0
    assert len(calls) == 8
    assert calls[4][1]["time_range"] == "week"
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
    assert [r[0] for r in calls] == ["/search", "/model", "/model", "/push", "/push"]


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


def test_rejection_blocks_everything(local):
    cfg, base, calls, flags, _ = local
    flags["verdict"] = "reject"
    assert b.tick(cfg, base, "daily", NOW) == 1
    assert list(base.glob("desk/reviews/*.json"))
    assert not list(base.rglob("brief.json")) and not list(base.rglob("cases/*.json"))
    assert calls[2][1]["model"] != calls[1][1]["model"]
    assert not any(c[0] == "/push" for c in calls)


def test_automatic_revision(local):
    cfg, base, calls, flags, _ = local
    assert b.tick(cfg, base, "daily", NOW) == 0
    flags["body"] += " Additional confirmed phase."
    flags["date"] = "2026-06-16"
    assert b.tick(cfg, base, "daily", NOW + dt.timedelta(days=1)) == 0
    assert b.tick(cfg, base, "weekly", NOW + dt.timedelta(days=1)) == 0
    versions = sorted(base.glob("desk/data/research/versions/*/*.json"))
    assert len(versions) == 2
    assert b.desk.get(versions[1])["cases"][0]["revision_of"] == b.desk.digest(b.desk.get(versions[0])["cases"][0])
    assert b.desk.run_portfolio(base / "desk")["status"] == "analyzed"


@pytest.mark.parametrize("scenario", ["hit", "miss", "conflict", "wrong_period", "wrong_unit", "stale"])
def test_automatic_forecast_lifecycle(local, scenario):
    cfg, base, calls, flags, _ = local
    now = dt.datetime.now(NOW.tzinfo)
    deadline = now + dt.timedelta(days=3)
    flags.update(date=now.date().isoformat(), forecast=dict(
        entity="Orchid", period="Q3", metric="shipments", unit="racks", operator=">=",
        threshold=80, deadline=deadline.isoformat(), probability=0.8, domain="one.example",
        rationale="Scheduled expansion"))
    assert b.tick(cfg, base, "daily", now) == 0
    root = base / "desk"
    assert b.desk.scores(root, now + dt.timedelta(minutes=1))[0]["status"] == "pending"
    count = len(calls)
    assert b.tick(cfg, base, "backtest", now + dt.timedelta(days=1)) == 0
    assert len(calls) == count
    flags["date"] = (deadline + dt.timedelta(days=1)).date().isoformat()
    flags["body"] = "Orchid Q3 shipments reached 84 racks. A previous plan called for 78 racks."
    if scenario == "conflict":
        flags[cfg["REVIEW_MODEL"]] = 78
    if scenario == "miss":
        flags[cfg["MODEL"]] = flags[cfg["REVIEW_MODEL"]] = 78
        flags["body"] = "Orchid Q3 shipments reached 78 racks."
    if scenario == "wrong_period":
        flags["body"] = flags["body"].replace("Q3", "Q2")
    if scenario == "wrong_unit":
        flags["body"] = flags["body"].replace("racks", "MW")
    if scenario == "stale":
        flags["date"] = now.date().isoformat()
    later = deadline + dt.timedelta(days=2)
    assert b.tick(cfg, base, "backtest", later) == 0
    record, = b.desk.scores(root, later)
    if scenario in ("hit", "miss"):
        assert record["status"] == "resolved"
        assert record["brier"] == pytest.approx(.04 if scenario == "hit" else .64)
        assert record["baseline_brier"] == .25
    else:
        assert record["status"] == "awaiting_evidence" and record["brier"] is None
    count = len(calls)
    assert b.tick(cfg, base, "backtest", later) == 0
    assert len(calls) == count


def test_dashboard_api(local):
    cfg, base, calls, flags, path = local
    assert b.tick(cfg, base, "daily", NOW) == 0
    with running(inbox.server(base, 0)) as url:
        result = json.load(urlopen(url + "/api/dashboard"))
        assert not result["demo"] and len(result["cases"]) == 1
        assert result["reviews"][0]["verdict"] == "approve"
        assert result["reports"][0]["delivery"] == "sent"
        assert "model-test" not in str(result) and "search-test" not in str(result)
        assert json.load(urlopen(url + "/api/demo"))["demo"]
        assert "AI Infrastructure Research" in urlopen(url).read().decode()
        assert len(json.load(urlopen(url + "/api/dashboard"))["cases"]) == 1
        next(base.glob("desk/data/research/versions/*/*.json")).write_text("{}")
        with pytest.raises(b.urllib.error.HTTPError) as error:
            urlopen(url + "/api/dashboard")
        assert error.value.code == 503


def test_explicit_historical_import(local):
    from import_history import import_history
    cfg, base, calls, flags, _ = local
    now = dt.datetime.now(NOW.tzinfo)
    deadline = now + dt.timedelta(days=2)
    flags.update(date=now.date().isoformat(), forecast=dict(entity="Orchid", period="Q3",
        metric="shipments", unit="racks", operator=">=", threshold=80, deadline=deadline.isoformat(),
        probability=.8, domain="one.example", rationale="Capacity"))
    assert b.tick(cfg, base, "daily", now) == 0
    src = base / "desk"
    key = b.desk.rows(src, b.desk.PREDICTIONS)[0]["prediction_id"]
    dest = base.parent / "import destination"
    mapping = {key: {"domain": "one.example", "period": "Q3"}}
    assert import_history(src, dest, mapping) == 1
    assert import_history(src, dest, mapping) == 1
    flags.update(body="Orchid Q3 shipments reached 84 racks.", date=(deadline + dt.timedelta(days=1)).date().isoformat())
    later = deadline + dt.timedelta(days=2)
    assert b.tick(cfg, dest, "backtest", later) == 0
    assert b.desk.scores(dest/"desk", later)[0]["brier"] == pytest.approx(.04)
    assert not b.desk.rows(src, b.desk.OUTCOMES)
    assert not (dest/"desk/data/research/cases").exists()
    (src / b.desk.PREDICTIONS).write_text("{}")
    with pytest.raises(ValueError):
        import_history(src, dest, mapping)


def test_numeric_case_crossing_and_blocked_threshold(local):
    cfg, base, calls, flags, path = local
    for i, value in enumerate((78, 86, 91)):
        quote = f"Q2 power reached {value} MW against the target of 80 MW."
        current = NOW + dt.timedelta(days=i)
        flags.update(quote=quote, body=quote + " More information about the load test and commissioning.",
                     date=current.date().isoformat(), measurement=dict(metric="power", period="Q2",
                     value=value, unit="MW", threshold=80 if i < 2 else 90, operator="ge"))
        assert b.tick(cfg, base, "daily", current) == int(i == 2)
    snapshots = sorted(base.glob("desk/data/research/versions/*/*.json"))
    assert len(snapshots) == 2
    assert [b.desk.get(p)["results"][0]["analysis"]["verdict"] for p in snapshots] == [
        "below_threshold", "above_threshold"]
    assert len(b.desk.dashboard(base)["cases"]) == 2

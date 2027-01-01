"""Host-native research without .env, API keys, direct network calls or automatic delivery."""
import argparse
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

import briefing
import desk

PROTOCOL = "air/1"


def plan():
    return {"protocol": PROTOCOL, "version": 1, "needs_keys": False, "direct_network": False,
        "delivery": "local_only", "timezone": "Asia/Shanghai",
        "capabilities": ["search", "read_full_text", "write", "isolated_review"],
        "schedule": {"daily": "0 8 * * *", "weekly": "30 9 * * 1", "optional_quarterly": "0 10 15 1,4,7,10 *"},
        "topics": list(briefing.TOPICS),
        "operations": {"search": {"results": [{"url": "https://...", "title": "...",
             "published_date": "YYYY-MM-DD", "raw_content": "dated body, not a search snippet"}]},
             "write": "Follow instructions in request. Return a JSON object.",
             "review": "New isolated context. Follow request. Never auto-approve."},
        "manual": "docs/agents.md", "entry": "python3 -B scripts/agent.py next daily"}


def host_config(callback, writer="Host analyst", reviewer="Host reviewer", language="zh"):
    # Never load config(), credentials, inherited webhook routes or user profiles.
    return {**briefing.DEFAULTS, "_host": callback, "MODEL": writer, "REVIEW_MODEL": reviewer,
            "LANGUAGE": language, "PUSH_URL": "", "INBOX": "off"}


def packet(role, task):
    return dict(protocol=PROTOCOL, id=desk.digest([role, task]), operation=role, request=task)


def answer(request, reply):
    if request["id"] != reply.get("id") or not isinstance(reply.get("result"), dict):
        raise ValueError("Reply must match the current request id and contain a result object")
    return reply["result"]


def stdio(role, task):
    request = packet(role, task)
    print(json.dumps(request, ensure_ascii=False), flush=True)
    line = sys.stdin.readline()
    if not line:
        raise EOFError("Missing host response")
    return answer(request, json.loads(line))


class Pending(Exception):
    pass


def step(base, kind, now, reply=None, writer="Host analyst", reviewer="Host reviewer", language="zh"):
    """Resume from private request/reply files. No long-lived agent process needed."""
    event = now.date().isoformat() + "-" + kind
    folder = base / ".host" / event
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if (base / event).exists():
        return {"status":"complete", "report":str(base / event / "brief.html")}
    state = folder / "session.json"
    if not state.exists():
        briefing.write(state, json.dumps(dict(at=now.isoformat(), writer=writer, reviewer=reviewer, language=language)))
    settings = desk.get(state)
    when = dt.datetime.fromisoformat(settings["at"])
    pending = folder / "request.json"
    if reply is not None:
        if not pending.exists():
            raise ValueError("No pending request")
        request = desk.get(pending)
        if request["id"] != packet(request["operation"], request["request"])["id"]:
            raise ValueError("Request modified. Restart this exchange")
        answer(request, reply)
        briefing.write(folder / (request["id"] + ".json"), json.dumps(reply, ensure_ascii=False))
        pending.unlink()
    def exchange(role, task):
        request = packet(role, task)
        saved = folder / (request["id"] + ".json")
        if saved.exists():
            return answer(request, desk.get(saved))
        briefing.write(pending, json.dumps(request, ensure_ascii=False, indent=2))
        raise Pending(role)
    cfg = host_config(exchange, settings["writer"], settings["reviewer"], settings["language"])
    # One batched research assignment for a conversational agent.
    def batch(role, task):
        if role == "search":
            task = {**task, "topics": list(briefing.TOPICS), "through": when.date().isoformat(),
                    "max_results": 12, "query": "AI infrastructure", "format":plan()["operations"]["search"]}
        return exchange(role, task)
    cfg.update(_host=batch, TOPICS="AI infrastructure")
    try:
        briefing.produce(cfg, base, kind, when)
    except Pending as needed:
        return {"status":"needs_host", "operation":str(needed), "request":str(pending)}
    return {"status":"complete", "report":str(base / event / "brief.html")}


def main():
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["plan", "next", "stdio"])
    cli.add_argument("kind", nargs="?", choices=[*briefing.DAYS, "tick", "backtest"], default="daily")
    cli.add_argument("--directory", type=Path, default=briefing.ROOT / "local/reports")
    cli.add_argument("--reply", type=Path)
    cli.add_argument("--restart", action="store_true", help="Archive an unfinished exchange and request fresh evidence")
    cli.add_argument("--writer", default="Host analyst")
    cli.add_argument("--reviewer", default="Host reviewer")
    cli.add_argument("--language", choices=["zh","en"], default="zh")
    args = cli.parse_args()
    now = dt.datetime.now(ZoneInfo("Asia/Shanghai"))
    if args.mode == "plan":
        print(json.dumps(plan(), ensure_ascii=False, indent=2))
        return 0
    if args.mode == "stdio":
        cfg = host_config(stdio, args.writer, args.reviewer, args.language)
        return briefing.tick(cfg, args.directory, args.kind, now)
    if args.kind not in briefing.DAYS:
        cli.error("For tick and backtest use stdio")
    args.directory.mkdir(parents=True, exist_ok=True)
    with (args.directory / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.restart:
            if args.reply:
                cli.error("Restart without a reply")
            folder = args.directory / ".host" / (now.date().isoformat() + "-" + args.kind)
            if folder.exists() and not (args.directory / folder.name).exists():
                folder.rename(folder.with_name(folder.name + "-" + now.strftime("%H%M%S%f")))
        result = step(args.directory, args.kind, now, desk.get(args.reply) if args.reply else None,
                      args.writer, args.reviewer, args.language)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, KeyError, TypeError, ValueError, EOFError, IndexError) as exc:
        print(json.dumps({"status":"blocked", "error":str(exc) if type(exc) is ValueError else type(exc).__name__}))
        sys.exit(1)

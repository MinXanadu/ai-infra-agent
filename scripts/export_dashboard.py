"""Create a local snapshot with embedded reviewed reports. Keep it private."""
import argparse
import base64
import json
import os
from pathlib import Path
import re

from desk import dashboard

ROOT = Path(__file__).resolve().parents[1]


def export(base, target, theme="auto"):
    data = dashboard(base)
    files = {}
    for row in data["reports"]:
        key = row["id"]
        if not re.fullmatch(r"\d{4}-\d\d-\d\d-(daily|weekly|quarterly)", key):
            raise ValueError("Unknown report ID")
        files[key] = base64.b64encode((base / key / "brief.html").read_bytes()).decode("ascii")
    page = (ROOT/"scripts/dashboard.html").read_text(encoding="utf-8")
    page = page.replace('<html lang="zh-CN">', f'<html lang="zh-CN" data-theme="{theme}">', 1)
    page = page.replace('const attachments={};','const attachments='+json.dumps(files)+';',1)
    page = page.replace('const embedded=null;', 'const embedded=' +
                        json.dumps(data, allow_nan=False).replace("<", r"\u003c") + ';',1)
    with target.open("x", encoding="utf-8") as out:
        out.write(page)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--directory", type=Path, default=ROOT / "local/reports")
    parser.add_argument("--theme", choices=["auto","dark","light"], default="auto")
    args = parser.parse_args()
    export(args.directory, args.target, args.theme)

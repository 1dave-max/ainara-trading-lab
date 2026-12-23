#!/usr/bin/env python3
"""The market right now, between scans (information only: nothing trades on it).

Twice an hour it asks Ataria's screener on this machine for Bitcoin alone, which takes about half a minute, and saves the
market direction it reports for the lab's Now page. "bearish" is what a scan calls RISK_OFF.
It places, changes and cancels no orders, changes no settings and reads no keys. It keeps clear of the scans, never runs
while a plan is running, and skips its turn if the trading service is using a lot of memory.
Writes: ~/lab-share/www/market_now.json
"""
import json
import os
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

BUREAU = os.environ.get("BUREAU", "http://127.0.0.1:8010") + "/v1/conductor/status"
RUN = os.environ.get("ORAKLE", "http://127.0.0.1:8100") + "/run/khromalabs_ataria_crypto_screener"
OUT = Path(os.environ.get("MARKET_NOW", str(Path.home() / "lab-share/www/market_now.json")))
PROC = Path(os.environ.get("MARKET_PROC", "/proc"))
MAX_MB = 9000
KEEP = 96                     # two days of readings


def now():
    return datetime.fromisoformat(os.environ["NOW"]) if os.environ.get("NOW") else datetime.now().astimezone()


def service_mb():
    kb = 0
    for p in PROC.iterdir():
        if p.name.isdigit():
            try:
                if "/ainara-scheduler.service" in (p / "cgroup").read_text():
                    kb += next((int(x.split()[1]) for x in (p / "status").read_text().splitlines() if x.startswith("VmRSS:")), 0)
            except (OSError, ValueError, IndexError):
                pass
    return kb // 1024


def scan_near(t, st):
    """True around the scans: the plans' own next runs aren't in the status, so this goes by the 4-hour clock"""
    m = (t.hour % 4) * 60 + t.minute
    return m <= 30 or m >= 235 or any(isinstance(v, dict) and v.get("state") == "running" for v in (st or {}).values())


def main():
    t = now()
    try:
        with urllib.request.urlopen(BUREAU, timeout=8) as r:
            st = json.load(r)
    except Exception as ex:  # noqa: BLE001
        print("skipped: the scheduler didn't answer (%s)" % str(ex)[:80])
        return
    if scan_near(t, st):
        print("skipped: a plan is running or a scan is near")
        return
    if service_mb() > MAX_MB:
        print("skipped: the trading service is using a lot of memory")
        return
    try:
        req = urllib.request.Request(RUN, json.dumps({"coin_ids": ["btc"], "force": True, "include_derivatives": False}).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=180) as r:
            body = json.load(r)
        res = body.get("result", body)
        o = ((res if isinstance(res, dict) else {}).get("macro_trend") or {}).get("overall") or {}
        direction = str(o.get("direction") or "").lower()
        if not direction:
            raise ValueError("no direction in the answer")
    except Exception as ex:  # noqa: BLE001
        print("no reading: %s" % str(ex)[:120])
        return
    try:
        old = json.loads(OUT.read_text()).get("readings") or []
    except (OSError, ValueError, AttributeError):
        old = []

    def num(v):
        return round(v, 3) if isinstance(v, (int, float)) else None

    x = {"at": t.isoformat(timespec="seconds"), "direction": direction, "drive": num(o.get("weighted_drive")), "chop": num(o.get("weighted_choppiness"))}
    cut = (t - timedelta(days=2)).isoformat()
    rows = [r for r in old if isinstance(r, dict) and str(r.get("at")) > cut][-(KEEP - 1):] + [x]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".part")
    tmp.write_text(json.dumps({"version": 1, "readings": rows}))
    tmp.replace(OUT)
    print("%s: %s, drive %s, choppiness %s" % (x["at"][11:16], direction, x["drive"], x["chop"]))


if __name__ == "__main__":
    main()

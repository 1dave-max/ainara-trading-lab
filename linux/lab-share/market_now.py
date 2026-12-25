#!/usr/bin/env python3
"""The market right now, between scans (information only: nothing trades on it).

Twice an hour it asks Ataria's screener on this machine for Bitcoin alone, which takes about half a minute, and saves the
market direction it reports for the lab's Now page. "bearish" is what a scan calls RISK_OFF.
Once a day it also notes how Bitcoin's last daily close compares with its 200-day average (the bigger picture), from
Hyperliquid's public prices.
It places, changes and cancels no orders, changes no settings and reads no keys. It keeps clear of the scans, never runs
while a plan is running, and skips its turn if the trading service is using a lot of memory.
Writes: ~/lab-share/www/market_now.json
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BUREAU = os.environ.get("BUREAU", "http://127.0.0.1:8010") + "/v1/conductor/status"
RUN = os.environ.get("ORAKLE", "http://127.0.0.1:8100") + "/run/khromalabs_ataria_crypto_screener"
OUT = Path(os.environ.get("MARKET_NOW", str(Path.home() / "lab-share/www/market_now.json")))
PRICES = os.environ.get("PRICES", "https://api.hyperliquid.xyz/info")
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


def load():
    try:
        doc = json.loads(OUT.read_text())
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


def save(**new):
    doc = {**load(), "version": 1, **new}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".part")
    tmp.write_text(json.dumps(doc))
    tmp.replace(OUT)


def big_picture(t):
    """Bitcoin's last finished day against its 200-day average. One small request a day; a failure leaves the old answer."""
    day = 86400000
    ms = int(t.timestamp() * 1000)
    last = datetime.fromtimestamp((ms // day - 1) * day / 1000, timezone.utc).strftime("%Y-%m-%d")
    if (load().get("big") or {}).get("day") == last:
        return
    try:
        req = urllib.request.Request(PRICES, json.dumps({"type": "candleSnapshot", "req": {
            "coin": "BTC", "interval": "1d", "startTime": ms - 700 * day, "endTime": ms}}).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            rows = [(x["t"], float(x["c"])) for x in json.load(r) if x["t"] + day <= ms]
        if len(rows) < 201 or rows[-1][0] != (ms // day - 1) * day:
            raise ValueError("%d days came back" % len(rows))
        c = [x[1] for x in sorted(rows)]
        gaps = [c[i] / (sum(c[i - 199:i + 1]) / 200) - 1 for i in range(199, len(c))]
        up, n = gaps[-1] > 0, 0
        while n < len(gaps) and (gaps[-1 - n] > 0) == up:
            n += 1
        save(big={"day": last, "gap": round(100 * gaps[-1], 2), "days": n, "more": n == len(gaps)})
        print("bigger picture: Bitcoin closed %.1f%% %s its 200-day average on %s, day %d" % (
            abs(100 * gaps[-1]), "above" if up else "below", last, n))
    except Exception as ex:  # noqa: BLE001
        print("no bigger picture: %s" % str(ex)[:120])


def main():
    t = now()
    if "--big" in sys.argv:
        big_picture(t)
        return
    try:
        with urllib.request.urlopen(BUREAU, timeout=8) as r:
            st = json.load(r)
    except Exception as ex:  # noqa: BLE001
        print("skipped: the scheduler didn't answer (%s)" % str(ex)[:80])
        return
    if scan_near(t, st):
        print("skipped: a plan is running or a scan is near")
        return
    big_picture(t)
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
    old = load().get("readings") or []

    def num(v):
        return round(v, 3) if isinstance(v, (int, float)) else None

    x = {"at": t.isoformat(timespec="seconds"), "direction": direction, "drive": num(o.get("weighted_drive")), "chop": num(o.get("weighted_choppiness"))}
    cut = (t - timedelta(days=2)).isoformat()
    rows = [r for r in old if isinstance(r, dict) and str(r.get("at")) > cut][-(KEEP - 1):] + [x]
    save(readings=rows)
    print("%s: %s, drive %s, choppiness %s" % (x["at"][11:16], direction, x["drive"], x["chop"]))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
lab_share: publish a read-only snapshot of the trading lab for viewer machines.

Runs on the TRADING machine (every 2 minutes from lab-snapshot.timer). It asks the trading lab
skill for exactly what the lab's status bar shows and writes it, plus the learning journal and the watchlist, to
~/lab-share/www/ (plus the lab's settings and trade history every 10 minutes). While a scan or the
rules routine runs, or is about to, it rewrites the status every 15 seconds so the lab can show the progress. lab-share-web.service
serves that folder read-only on the home network: a viewer machine's lab (with sentinel_url in
lab_share.yaml) shows it, and a copy of the lab page placed in that folder opens in any browser or
phone at http://<this machine>:8766/.

It does not change the lab, the scheduler or any trading. No keys are written.
"""
import json
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

HOME = Path.home()
AINARA = Path(os.environ.get("AINARA_DIR", HOME / "ainara"))
OUT = Path(os.environ.get("LAB_SHARE_DIR", HOME / "lab-share" / "www"))


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _stale(path: Path, seconds: float) -> bool:
    return not path.exists() or time.time() - path.stat().st_mtime > seconds


FOLLOW_S, EVERY_S = 100, 15      # stop before the timer's next run, two minutes after this one started


def _scan_near(status: dict, soon: float = 2.2) -> bool:
    """A scan or the rules routine is running, due before the next snapshot would be written, or was due just now: for a
    few seconds the next run already reads hours away while this one isn't marked as running yet."""
    for p in status.get("plans") or []:
        if p.get("kind") not in ("trading", "deterministic") or not p.get("enabled"):
            continue
        n, every = p.get("next_in_min"), p.get("interval_min")
        if p.get("live_run") or (isinstance(n, (int, float)) and (n <= soon or (every and every - n < 1.5))):
            return True
    return False


def _follow(t, status: dict, began: float) -> int:
    """Rewrite only the status while a scan runs. Prices and positions keep the values just read, so this asks the
    exchange for nothing extra."""
    n = 0
    while _scan_near(status) and time.monotonic() - began < FOLLOW_S:
        time.sleep(EVERY_S)
        for name in ("_LIVE_CACHE", "_MKT_CACHE"):
            c = getattr(t, name, None)
            if isinstance(c, dict) and c.get("data"):
                c["t"] = datetime.now().timestamp()
        status = (getattr(t, "_local_status", None) or t.system_status)()
        status.pop("mirror", None)
        snap = {"version": 1, "written_at": datetime.now().astimezone().isoformat(timespec="seconds"), "status": status}
        _atomic_write(OUT / "snapshot.json", json.dumps(snap, default=str, separators=(",", ":")))
        n += 1
    return n


def main() -> int:
    began = time.monotonic()
    sys.path.insert(0, str(AINARA))
    sys.path.insert(0, str(AINARA / "ainara" / "my_skills" / "crypto"))
    os.chdir(AINARA)
    import tradinglab as t  # the same skill file the lab uses; nothing in it is changed

    status = (getattr(t, "_local_status", None) or t.system_status)()
    status.pop("mirror", None)
    OUT.mkdir(parents=True, exist_ok=True)
    snap = {"version": 1, "written_at": datetime.now().astimezone().isoformat(timespec="seconds"), "status": status}
    _atomic_write(OUT / "snapshot.json", json.dumps(snap, default=str, separators=(",", ":")))
    jp = getattr(t, "_journal_path", None)
    if jp:
        src = jp()
        if src.exists():
            tmp = OUT / "trade_journal.json.part"
            shutil.copyfile(src, tmp)
            tmp.replace(OUT / "trade_journal.json")
    # settings and trade history change slowly: refresh them every 10 minutes (for the phone / browser view). Reading them
    # can take a minute or two, so around a scan they wait (up to half an hour) and the scan is followed instead
    wait = 1800 if _scan_near(status, 5) else 0
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    if _stale(OUT / "lab.json", wait or 600):
        try:
            _atomic_write(OUT / "lab.json", json.dumps({"written_at": stamp, "lab": t.build_lab_data(True)}, default=str))
        except Exception as e:  # noqa: BLE001
            _atomic_write(OUT / "lab.json", json.dumps({"written_at": stamp, "error": str(e)[:300]}))
    if _stale(OUT / "history.json", wait or 600):
        try:
            h = t.fetch_trade_history(t._cfg_get("apis.cryptoexchanges.hyperliquid.wallet_address"), None)
            body = {"written_at": stamp, "history": h} if h.get("ok") else {"written_at": stamp, "error": h.get("error")}
            if h.get("ok") and hasattr(t, "ataria_results"):
                try:  # only the trades Ataria's AI opened (manual trades left out), for the phone's Results
                    body["ataria"] = t.ataria_results(h)
                except Exception as e:  # noqa: BLE001
                    body["ataria_error"] = str(e)[:200]
        except Exception as e:  # noqa: BLE001
            body = {"written_at": stamp, "error": str(e)[:300]}
        _atomic_write(OUT / "history.json", json.dumps(body, default=str))
    if hasattr(t, "learning_data") and _stale(OUT / "learning.json", wait or 600):
        try:  # the learning journal: AI decisions with context, outcomes, scorecards, settings log
            if hasattr(t, "update_shadow"):
                try:  # follow each decision's plan through later prices (public candles, a few calls)
                    t.update_shadow()
                except Exception as e:  # noqa: BLE001
                    print(f"shadow check skipped: {str(e)[:120]}")
            _atomic_write(OUT / "learning.json", json.dumps({"written_at": stamp, "data": t.learning_data()}, default=str))
        except Exception as e:  # noqa: BLE001
            _atomic_write(OUT / "learning.json", json.dumps({"written_at": stamp, "error": str(e)[:300]}))
    if hasattr(t, "paper_data") and _stale(OUT / "watch.json", wait or 300):
        try:  # the Watchlist tab: hypothetical positions for coins scoring 10+ that the AI is not planning
            if hasattr(t, "paper_update"):
                try:  # open new ones from the latest scans and follow the open ones (public candles, a few calls)
                    t.paper_update()
                except Exception as e:  # noqa: BLE001
                    print(f"watchlist update skipped: {str(e)[:120]}")
            _atomic_write(OUT / "watch.json", json.dumps({"written_at": stamp, "data": t.paper_data()}, default=str))
        except Exception as e:  # noqa: BLE001
            _atomic_write(OUT / "watch.json", json.dumps({"written_at": stamp, "error": str(e)[:300]}))
    print(f"snapshot written {snap['written_at']} ({(OUT / 'snapshot.json').stat().st_size // 1024} KB)")
    try:
        n = _follow(t, status, began)
        if n:
            print(f"followed a scan: status rewritten {n} times")
    except Exception as e:  # noqa: BLE001
        print(f"following the scan stopped: {str(e)[:120]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

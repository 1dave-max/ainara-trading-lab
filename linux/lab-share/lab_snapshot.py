#!/usr/bin/env python3
"""
lab_share: publish a read-only snapshot of the trading lab for viewer machines.

Runs on the TRADING machine (every 2 minutes from lab-snapshot.timer). It asks the trading lab
skill for exactly what the lab's status bar shows and writes it, plus the learning journal and the watchlist, to
~/lab-share/www/ (plus the lab's settings and trade history every 10 minutes). lab-share-web.service
serves that folder read-only on the home network: a viewer machine's lab (with sentinel_url in
lab_share.yaml) shows it, and a copy of the lab page placed in that folder opens in any browser or
phone at http://<this machine>:8766/.

It does not change the lab, the scheduler or any trading. No keys are written.
"""
import json
import os
import shutil
import sys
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
    import time
    return not path.exists() or time.time() - path.stat().st_mtime > seconds


def main() -> int:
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
    # settings and trade history change slowly: refresh them every 10 minutes (for the phone / browser view)
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    if _stale(OUT / "lab.json", 600):
        try:
            _atomic_write(OUT / "lab.json", json.dumps({"written_at": stamp, "lab": t.build_lab_data(True)}, default=str))
        except Exception as e:  # noqa: BLE001
            _atomic_write(OUT / "lab.json", json.dumps({"written_at": stamp, "error": str(e)[:300]}))
    if _stale(OUT / "history.json", 600):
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
    if hasattr(t, "learning_data") and _stale(OUT / "learning.json", 600):
        try:  # the learning journal: AI decisions with context, outcomes, scorecards, settings log
            if hasattr(t, "update_shadow"):
                try:  # follow each decision's plan through later prices (public candles, a few calls)
                    t.update_shadow()
                except Exception as e:  # noqa: BLE001
                    print(f"shadow check skipped: {str(e)[:120]}")
            _atomic_write(OUT / "learning.json", json.dumps({"written_at": stamp, "data": t.learning_data()}, default=str))
        except Exception as e:  # noqa: BLE001
            _atomic_write(OUT / "learning.json", json.dumps({"written_at": stamp, "error": str(e)[:300]}))
    if hasattr(t, "paper_data") and _stale(OUT / "watch.json", 300):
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
    return 0


if __name__ == "__main__":
    sys.exit(main())

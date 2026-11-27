#!/usr/bin/env python3
"""
Trade notifier for Ainara + Ataria on Hyperliquid  ->  push messages via ntfy.

Read-only: it only reads your account from Hyperliquid's public info API using your
WALLET ADDRESS (no keys, no signing) and never places, edits or cancels anything.

Every minute it compares your account with the last check and sends a push message when:
  - an entry order is placed, cancelled or expires
  - a trade opens (entry filled), is added to, partly closed or fully closed (with P&L)
  - the stop on an open trade moves (e.g. the guardian trails it)
  - the circuit breaker trips (from the guardian's latest report)

Usage
  trade_notify.py --setup      create ~/.config/ainara/notify.yaml with a private topic
  trade_notify.py --test       send a test message
  trade_notify.py --once       one check, print what would be sent (sends nothing)
  trade_notify.py              run forever (what the systemd service does)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

HOME = Path.home()
CFG_PATH = HOME / ".config" / "ainara" / "notify.yaml"
STATE_PATH = HOME / ".local" / "state" / "ainara" / "trading_lab" / "notify_state.json"
HL_INFO = "https://api.hyperliquid.xyz/info"
INTERVAL_S = 60


# --------------------------------------------------------------------------- config
def _yaml():
    try:
        import yaml  # type: ignore
        return yaml
    except Exception:
        return None


def load_cfg() -> Dict[str, Any]:
    y = _yaml()
    if not CFG_PATH.exists():
        return {}
    txt = CFG_PATH.read_text()
    if y:
        return y.safe_load(txt) or {}
    out = {}
    for line in txt.splitlines():  # tiny fallback parser for "key: value"
        if ":" in line and not line.lstrip().startswith("#"):
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip().strip('"\'')
    return out


def wallet_address(cfg: Dict[str, Any]) -> Optional[str]:
    if cfg.get("wallet_address"):
        return str(cfg["wallet_address"]).strip()
    try:  # Ainara's own config (same place the lab reads it)
        sys.path.insert(0, str(HOME / "ainara"))
        from ainara.framework.config import config as acfg  # type: ignore
        a = acfg.get_exact("apis.cryptoexchanges.hyperliquid.wallet_address", None)
        if a:
            return str(a).strip()
    except Exception:
        pass
    y = _yaml()
    p = HOME / ".config" / "ainara" / "ainara.yaml"
    if y and p.exists():
        try:
            d = y.safe_load(p.read_text()) or {}
            a = ((d.get("apis") or {}).get("cryptoexchanges") or {}).get("hyperliquid", {}).get("wallet_address")
            if a:
                return str(a).strip()
        except Exception:
            pass
    return None


# --------------------------------------------------------------------------- io
def hl(payload: Dict[str, Any]) -> Any:
    req = urllib.request.Request(HL_INFO, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode())


def send(cfg: Dict[str, Any], title: str, body: str, tags: str = "", priority: str = "default") -> None:
    server = str(cfg.get("ntfy_server") or "https://ntfy.sh").rstrip("/")
    topic = cfg.get("ntfy_topic")
    if not topic:
        raise SystemExit("No ntfy_topic in ~/.config/ainara/notify.yaml - run with --setup first.")
    headers = {"Title": title.encode("ascii", "ignore").decode(), "Priority": priority, "Markdown": "yes"}
    if tags:
        headers["Tags"] = tags
    if cfg.get("ntfy_token"):
        headers["Authorization"] = f"Bearer {cfg['ntfy_token']}"
    req = urllib.request.Request(f"{server}/{topic}", data=body.encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=15) as r:
        r.read()


def load_state() -> Dict[str, Any]:
    try:
        return json.loads(STATE_PATH.read_text())
    except Exception:
        return {}


def save_state(st: Dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1))
    tmp.replace(STATE_PATH)


# --------------------------------------------------------------------------- formatting
def f(x: Any) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def px(v: float) -> str:
    v = float(v)
    if v >= 1000:
        return f"${v:,.0f}"
    if v >= 1:
        return f"${v:,.3f}".rstrip("0").rstrip(".")
    return f"${v:.6g}"


def usd(v: float, sign: bool = False) -> str:
    s = f"{'+' if sign and v >= 0 else '-' if v < 0 else ''}${abs(v):,.2f}"
    return s


def dur(ms: float) -> str:
    m = int(ms / 60000)
    if m < 60:
        return f"{m}m"
    h, m = divmod(m, 60)
    return f"{h}h {m}m" if h < 48 else f"{h // 24}d {h % 24}h"


def side_of(szi: float) -> str:
    return "LONG" if szi > 0 else "SHORT"


# --------------------------------------------------------------------------- snapshot
def snapshot(addr: str) -> Dict[str, Any]:
    ch = hl({"type": "clearinghouseState", "user": addr})
    orders = hl({"type": "frontendOpenOrders", "user": addr})
    pos = {}
    for ap in ch.get("assetPositions", []):
        p = ap.get("position", {})
        szi = f(p.get("szi"))
        if szi:
            pos[p["coin"]] = {"szi": szi, "entry": f(p.get("entryPx")), "upnl": f(p.get("unrealizedPnl")),
                              "lev": (p.get("leverage") or {}).get("value")}
    entries, stops, targets = {}, {}, {}
    for o in orders:
        coin, ot = o.get("coin"), str(o.get("orderType", "")).lower()
        if o.get("isTrigger") or o.get("reduceOnly"):
            trig = f(o.get("triggerPx")) or f(o.get("limitPx"))
            if "stop" in ot:
                stops.setdefault(coin, []).append(trig)
            elif "take profit" in ot:
                targets.setdefault(coin, []).append(trig)
            continue
        entries[str(o.get("oid"))] = {"coin": coin, "side": "LONG" if o.get("side") == "B" else "SHORT",
                                      "px": f(o.get("limitPx")), "sz": f(o.get("sz")), "t": o.get("timestamp")}
    return {"equity": f((ch.get("marginSummary") or {}).get("accountValue")), "pos": pos, "entries": entries,
            "stops": stops, "targets": targets}


def stop_for(snap: Dict[str, Any], coin: str, szi: float) -> Optional[float]:
    s = snap["stops"].get(coin) or []
    if not s:
        return None
    return max(s) if szi > 0 else min(s)  # the one that would hit first


def target_for(snap: Dict[str, Any], coin: str, side: str) -> Optional[float]:
    t = snap["targets"].get(coin) or []
    if not t:
        return None
    return min(t) if side == "LONG" else max(t)


def _reports_dir() -> Path:
    """Bureau's report folder: from Ainara's config when available (works on Linux and Windows)."""
    try:
        sys.path.insert(0, str(HOME / "ainara"))
        from ainara.framework.config import config as acfg  # type: ignore
        base = acfg.get_exact("logging.directory", None) or acfg.get_default_log_dir()
        if base:
            return Path(base).expanduser() / "bureau" / "reports"
    except Exception:
        pass
    return HOME / ".local" / "share" / "ainara" / "logs" / "bureau" / "reports"


_REPORTS: Optional[Path] = None


def breaker_tripped() -> Optional[str]:
    global _REPORTS
    _REPORTS = _REPORTS or _reports_dir()
    rep = _REPORTS
    try:
        files = sorted(rep.glob("plan_guardian*.md"), key=lambda p: p.stat().st_mtime)
    except Exception:
        return None
    if not files:
        return None
    txt = files[-1].read_text(errors="replace")
    if re.search(r'"is_tripped"\s*:\s*true', txt):
        m = re.search(r'"reason"\s*:\s*"([^"]*)"', txt)
        return (m.group(1) if m else "") or "loss limit reached"
    return None


# --------------------------------------------------------------------------- the check
def check(cfg: Dict[str, Any], addr: str, st: Dict[str, Any]) -> List[Dict[str, str]]:
    msgs: List[Dict[str, str]] = []
    now_ms = int(time.time() * 1000)
    snap = snapshot(addr)
    eq = snap["equity"]
    first = not st.get("init")
    since = int(st.get("last_fill_ms") or now_ms - 60_000)
    fills = hl({"type": "userFillsByTime", "user": addr, "startTime": since + 1}) if not first else []
    fills = sorted((x for x in fills if int(x.get("time", 0)) > since), key=lambda x: int(x["time"]))
    trades: Dict[str, Any] = st.setdefault("trades", {})
    filled_oids = set()

    # group fills per coin + direction so partial fills give one message
    groups: Dict[tuple, Dict[str, Any]] = {}
    for x in fills:
        filled_oids.add(str(x.get("oid")))
        k = (x["coin"], x.get("dir", ""))
        g = groups.setdefault(k, {"sz": 0.0, "notional": 0.0, "pnl": 0.0, "fee": 0.0, "t": int(x["time"])})
        g["sz"] += f(x.get("sz")); g["notional"] += f(x.get("sz")) * f(x.get("px"))
        g["pnl"] += f(x.get("closedPnl")); g["fee"] += f(x.get("fee")); g["t"] = int(x["time"])
        st["last_fill_ms"] = max(int(st.get("last_fill_ms") or 0), int(x["time"]))

    for (coin, d), g in groups.items():
        avg = g["notional"] / g["sz"] if g["sz"] else 0
        p = snap["pos"].get(coin)
        tr = trades.setdefault(coin, {"opened": g["t"], "pnl": 0.0, "fee": 0.0, "side": None, "max_val": 0.0})
        tr["fee"] += g["fee"]
        if d.startswith("Open"):
            side = "LONG" if "Long" in d else "SHORT"
            new = tr.get("side") is None
            tr["side"] = side
            tr["max_val"] = max(tr.get("max_val", 0.0), abs(p["szi"]) * p["entry"] if p else g["notional"])
            sl = stop_for(snap, coin, p["szi"]) if p else None
            tp = target_for(snap, coin, side)
            risk = ""
            if p and sl:
                r = abs(p["entry"] - sl) * abs(p["szi"])
                risk = f"\nRisk to stop: **{usd(r)}** ({r / eq * 100:.1f}% of account)" if eq else ""
            msgs.append({
                "title": f"{coin} {side} {'opened' if new else 'added to'}",
                "tags": "green_circle" if side == "LONG" else "red_circle",
                "body": f"**{coin} {side}** {'opened' if new else 'increased'} at **{px(avg)}**, size {g['sz']:g} {coin} (≈{usd(g['notional'])})"
                        + (f"\nStop {px(sl)}" if sl else "\n⚠️ No stop order seen yet")
                        + (f" · Target {px(tp)}" if tp else "") + risk
                        + (f"\nLeverage {p['lev']}x" if p and p.get("lev") else "")})
        else:  # Close Long / Close Short (stop, target, guardian or manual)
            side = "LONG" if "Long" in d else "SHORT"
            tr["pnl"] += g["pnl"]
            net_part = g["pnl"] - g["fee"]
            if p:  # still open: partial close
                msgs.append({"title": f"{coin} {side} partly closed",
                             "tags": "heavy_minus_sign",
                             "body": f"**{coin} {side}** partly closed: {g['sz']:g} {coin} at **{px(avg)}**, "
                                     f"{usd(net_part, True)} on this part. Still holding {abs(p['szi']):g} {coin}."})
            else:
                net = tr["pnl"] - tr["fee"]
                base = tr.get("max_val") or g["notional"]
                pct = f" ({net / base * 100:+.1f}% of position)" if base else ""
                won = net >= 0
                msgs.append({"title": f"{coin} {side} closed {'+' if won else '-'}${abs(net):,.2f}",
                             "tags": "white_check_mark" if won else "x",
                             "priority": "high",
                             "body": f"**{coin} {side} closed** at **{px(avg)}**\n"
                                     f"Result: **{usd(net, True)}**{pct} after {usd(tr['fee'])} fees\n"
                                     f"Held {dur(g['t'] - tr['opened'])} · Account now **{usd(eq)}**"})
                trades.pop(coin, None)

    if not first:
        # entry orders placed / gone
        old_e = st.get("entries") or {}
        for oid, o in snap["entries"].items():
            if oid not in old_e:
                sl = stop_for(snap, o["coin"], 1 if o["side"] == "LONG" else -1)
                tp = target_for(snap, o["coin"], o["side"])
                msgs.append({"title": f"{o['coin']} {o['side']} entry order placed", "tags": "inbox_tray",
                             "body": f"**{o['coin']} {o['side']}** limit order at **{px(o['px'])}**, "
                                     f"size {o['sz']:g} (≈{usd(o['px'] * o['sz'])})"
                                     + (f"\nStop {px(sl)}" if sl else "") + (f" · Target {px(tp)}" if tp else "")
                                     + "\nWaiting for the price to reach the entry."})
        for oid, o in old_e.items():
            if oid not in snap["entries"] and oid not in filled_oids and o["coin"] not in snap["pos"]:
                msgs.append({"title": f"{o['coin']} entry order gone", "tags": "wastebasket",
                             "body": f"**{o['coin']} {o['side']}** entry at {px(o['px'])} was cancelled or expired "
                                     "without filling. No trade, no loss."})
        # stop moved on an open position
        old_s = st.get("stop") or {}
        for coin, p in snap["pos"].items():
            sl = stop_for(snap, coin, p["szi"])
            prev = old_s.get(coin)
            if sl and prev and abs(sl - prev) / prev > 1e-6:
                better = (sl > prev) if p["szi"] > 0 else (sl < prev)
                be = (sl >= p["entry"]) if p["szi"] > 0 else (sl <= p["entry"])
                msgs.append({"title": f"{coin} stop moved", "tags": "shield",
                             "body": f"**{coin} {side_of(p['szi'])}** stop {px(prev)} → **{px(sl)}**"
                                     + (" — now at break-even or better" if be and better else
                                        " (tightened)" if better else " (widened!)")
                                     + f"\nOpen P&L {usd(p['upnl'], True)}"})
        # breaker
        why = breaker_tripped()
        if why and not st.get("breaker"):
            msgs.append({"title": "Circuit breaker tripped", "tags": "rotating_light", "priority": "urgent",
                         "body": f"Trading has been halted: {why}\nAccount {usd(eq)}"})
        st["breaker"] = bool(why)

    st["entries"] = snap["entries"]
    st["stop"] = {c: stop_for(snap, c, p["szi"]) for c, p in snap["pos"].items()}
    for coin, p in snap["pos"].items():  # positions that existed before the notifier started
        trades.setdefault(coin, {"opened": now_ms, "pnl": 0.0, "fee": 0.0, "side": side_of(p["szi"]),
                                 "max_val": abs(p["szi"]) * p["entry"]})
    if first:
        st["init"] = True
        st["last_fill_ms"] = now_ms
        st["breaker"] = bool(breaker_tripped())
        msgs.append({"title": "Trade notifier started", "tags": "satellite",
                     "body": f"Watching your Hyperliquid account. Equity {usd(eq)}, "
                             f"{len(snap['pos'])} open position(s), {len(snap['entries'])} entry order(s)."})
    st["equity"] = eq
    return msgs


# --------------------------------------------------------------------------- main
def setup() -> None:
    CFG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if CFG_PATH.exists():
        print(f"{CFG_PATH} already exists:\n" + CFG_PATH.read_text())
        return
    topic = "ainara-" + secrets.token_urlsafe(15).replace("_", "").replace("-", "")[:18].lower()
    CFG_PATH.write_text(
        "# Trade notifier (trade_notify.py). Keep the topic private: anyone who knows it can read the messages.\n"
        f"ntfy_server: https://ntfy.sh\nntfy_topic: {topic}\n"
        "# wallet_address: 0x...   # optional, otherwise read from Ainara's config\n")
    os.chmod(CFG_PATH, 0o600)
    print(f"Created {CFG_PATH}\n\nYour private topic:  {topic}\n\n"
          "On your phone: install the ntfy app, tap +, 'Subscribe to topic', enter the topic above "
          "(server ntfy.sh). Then run:  trade_notify.py --test")


def _tee(path: Path) -> None:
    """Send print() output to the console (if any) and to a small rotating log file."""
    import builtins
    path.parent.mkdir(parents=True, exist_ok=True)
    orig = builtins.print

    def p(*args, **kw):
        kw.pop("file", None)
        msg = " ".join(str(x) for x in args)
        try:
            if path.exists() and path.stat().st_size > 1_000_000:
                path.replace(path.with_suffix(".log.1"))
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(msg + "\n")
        except Exception:
            pass
        try:
            orig(*args, **kw)
        except Exception:  # pythonw has no console
            pass
    builtins.print = p


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows consoles may not do UTF-8
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except Exception:
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--setup", action="store_true")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--once", action="store_true", help="one check, print messages, send nothing, save nothing")
    ap.add_argument("--logfile", help="also append the log to this file (used on Windows, where there is no journal)")
    a = ap.parse_args()
    if a.logfile:
        _tee(Path(a.logfile).expanduser())
    if a.setup:
        setup(); return 0
    cfg = load_cfg()
    if a.test:
        send(cfg, "Ainara test message", "If you can read this, trade notifications will reach this phone. ✅",
             tags="tada")
        print("Test message sent."); return 0
    addr = wallet_address(cfg)
    if not addr:
        print("No Hyperliquid wallet address found (Ainara config or wallet_address in notify.yaml).")
        return 1
    if a.once:
        st = load_state()
        for m in check(cfg, addr, st):
            print(f"--- {m['title']}\n{m['body']}\n")
        return 0
    print(f"trade notifier running, checking every {INTERVAL_S}s", flush=True)
    fails = 0
    while True:
        st = load_state()
        try:
            for m in check(cfg, addr, st):
                try:
                    send(cfg, m["title"], m["body"], m.get("tags", ""), m.get("priority", "default"))
                    print(f"{datetime.now():%H:%M:%S} sent: {m['title']}", flush=True)
                except Exception as e:
                    print(f"{datetime.now():%H:%M:%S} send failed ({e}): {m['title']}", flush=True)
            save_state(st)
            fails = 0
        except Exception as e:
            fails += 1
            print(f"{datetime.now():%H:%M:%S} check failed: {e}", flush=True)
        time.sleep(INTERVAL_S if fails < 5 else 300)


if __name__ == "__main__":
    sys.exit(main())

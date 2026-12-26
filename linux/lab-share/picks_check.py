#!/usr/bin/env python3
"""Your picks against the market (information only: nothing trades on it).

For every short and long the lab follows that fits the rules, this replays the same trade on every other coin at the same
moment, with the same exits, and keeps score. It answers one question: is the picking helping, or is it just the market?
  shorts   RISK_OFF, not up over 20% in a day: stop 1.5 x ATR, 2R target, stop to entry at +1R
  longs    the interest your longs need: stop 1.5 x ATR, 2R target, the guardian's ladder and early close
On hourly prices, in at the first full hour after the scan, 0.19% off for costs, 14 days at most. Trades still running count
at the latest price.
It places, changes and cancels no orders and reads no keys: only the lab's own watch.json and public prices, paced to about a
third of the exchange's limit and kept clear of the 4-hourly scans.
Writes: ~/lab-share/www/picks.json
"""
import datetime as dt
import json
import os
import random
import time
import urllib.request
from pathlib import Path

BIG = ("BTC ETH SOL BNB XRP DOGE ADA AVAX LINK LTC BCH SUI NEAR AAVE UNI TAO ENA HYPE DOT ARB WLD INJ ONDO ICP "
       "HBAR TRX ZEC ETC XLM").split()
HOUR, DAY, KEEP, LONGEST = 3600000, 86400000, 1600, 14 * 24
HOME = Path.home()
WWW = Path(os.environ.get("LAB_WWW", str(HOME / "lab-share/www")))
STATE = Path(os.environ.get("PICKS_STATE", str(HOME / ".local/state/ainara/trading_lab/picks_state.json")))
CACHE = Path(os.environ.get("PICKS_CACHE", str(HOME / ".cache/picks_check")))
PRICES = os.environ.get("PRICES", "https://api.hyperliquid.xyz/info")
PACE = float(os.environ.get("PACE", "7"))
COST, PUMP, LONG_MIN = 0.0019, 20, 11
LADDER = [(.90, .74), (.80, .62), (.70, .50), (.60, .36), (.50, .23), (.40, .12), (.28, .01)]


def now_ms():
    return int(os.environ["NOW_MS"]) if os.environ.get("NOW_MS") else int(time.time() * 1000)


def read(path, other):
    try:
        v = json.loads(path.read_text())
        return v if isinstance(v, type(other)) else other
    except (OSError, ValueError):
        return other


def write(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(doc, separators=(",", ":")))
    tmp.replace(path)


def quiet():
    """Wait while the scans run (5 minutes before each 4-hour mark to 25 after)."""
    while not os.environ.get("NOW_MS"):
        n = dt.datetime.now(dt.timezone.utc)
        if 25 <= (n.hour % 4) * 60 + n.minute < 235:
            return
        time.sleep(30)


def candles(coin, now):
    f = CACHE / (coin + ".json")
    rows = read(f, [])
    start = max(now - KEEP * HOUR, rows[-1][0] + 1 if rows else 0)
    if rows and rows[-1][0] + 2 * HOUR > now:
        return rows
    quiet()
    body = json.dumps({"type": "candleSnapshot", "req": {"coin": coin, "interval": "1h", "startTime": start, "endTime": now}})
    req = urllib.request.Request(PRICES, body.encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=40) as r:
        got = json.loads(r.read()) or []
    time.sleep((20 + len(got) / 60) / PACE)
    last = rows[-1][0] if rows else 0
    rows = [x for x in rows if x[0] >= now - KEEP * HOUR]
    rows += [[x["t"]] + [float(x[k]) for k in "ohlc"] for x in got if x["t"] > last and x["t"] + HOUR <= now]
    write(f, rows)
    return rows


def prepare(rows):
    t, o, h, l, c = (list(x) for x in zip(*rows))
    bars, atr, a, prev, n = {}, {}, None, None, 0
    for i, x in enumerate(t):
        b = bars.get(x // (4 * HOUR))
        bars[x // (4 * HOUR)] = [max(b[0], h[i]), min(b[1], l[i]), c[i]] if b else [h[i], l[i], c[i]]
    for k in sorted(bars):
        hh, ll, cc = bars[k]
        tr = hh - ll if prev is None else max(hh - ll, abs(hh - prev), abs(ll - prev))
        a, prev, n = tr if a is None else a + (tr - a) / 14, cc, n + 1
        if n >= 20:
            atr[k] = a
    return dict(o=o, h=h, l=l, c=c, atr=atr, at={x: i for i, x in enumerate(t)}, n=len(t))


def replay(d, t0, side):
    """In at the first full hour after t0. -> (R after costs, still running) or None if it can't be traded then"""
    j, a = d["at"].get((t0 // HOUR + 1) * HOUR), d["atr"].get(t0 // (4 * HOUR) - 1)
    if j is None or not a:
        return None
    entry, dist, s, px, k = d["o"][j], 1.5 * a, side, None, j
    stop, end = entry - s * dist, min(d["n"], j + LONGEST)
    near, far = (d["l"], d["h"]) if s > 0 else (d["h"], d["l"])
    while k < end:
        if s * (d["o"][k] - stop) <= 0:
            px = d["o"][k]
        elif s * (near[k] - stop) <= 0:
            px = stop
        elif s * (far[k] - entry) >= 2 * dist:
            px = entry + s * 2 * dist
        if px is not None:
            break
        gone = s * (d["c"][k] - entry) / dist
        if s > 0:
            if gone <= -.85 and stop < entry:
                px = d["c"][k]
                break
            stop = next((max(stop, entry + 2 * lock * dist) for trig, lock in LADDER if gone >= 2 * trig), stop)
        elif s * (far[k] - entry) >= dist:
            stop = entry
        k += 1
    running = px is None and end - j < LONGEST
    if px is None:
        px = d["c"][end - 1]
    return (s * (px - entry) - entry * COST) / dist, running


def chg24(d, t0):
    i = d["at"].get((t0 // HOUR - 1) * HOUR)
    return None if i is None or i < 24 else 100 * (d["c"][i] / d["c"][i - 24] - 1)


def wanted(h):
    if h.get("dir") == "SHORT":
        up = (h.get("m") or {}).get("chg24")
        return h.get("env") == "RISK_OFF" and (up is None or up <= PUMP)
    return h.get("dir") == "LONG" and (h.get("interest") or 0) >= 10


def score(rows):
    """Picks against the average coin. The range and the hat are both worked out by drawing at random, with a fixed seed."""
    n = len(rows)
    if not n:
        return dict(n=0)
    avg = [sum(r["rest"]) / len(r["rest"]) for r in rows]
    mine, rnd, days = sum(r["mine"] for r in rows), random.Random(1), {}
    for r, a in zip(rows, avg):
        days.setdefault(r["t0"] // DAY, []).append(r["mine"] - a)
    out = dict(n=n, days=len(days), open=sum(r["open"] for r in rows), mine=round(mine, 2), other=round(sum(avg), 2),
               beat=sum(r["mine"] > a for r, a in zip(rows, avg)))
    if n >= 10 and len(days) >= 5:
        ds = list(days.values())
        b = []
        for _ in range(3000):
            pick = [rnd.choice(ds) for _ in ds]
            b.append(sum(map(sum, pick)) / sum(map(len, pick)))
        b.sort()
        out.update(lo=round(b[150], 3), hi=round(b[2849], 3),
                   hat=round(100 * sum(sum(rnd.choice(r["rest"]) for r in rows) >= mine for _ in range(3000)) / 3000, 1))
    return out


def main():
    now = now_ms()
    data = read(WWW / "watch.json", {}).get("data") or {}
    H = [h for h in data.get("history") or [] if h.get("coin") and h.get("t0") and wanted(h)]
    st = read(STATE, {})
    st.setdefault("started", now)
    P = st.setdefault("picks", {})
    if not H and not P:
        print("nothing to compare yet: the lab hasn't followed any coins that fit")
        return
    for h in H:
        P.setdefault("%s-%s-%d" % (h["coin"], h["dir"], h["t0"]), dict(
            coin=h["coin"], side=1 if h["dir"] == "LONG" else -1, t0=h["t0"], iv=h.get("interest"), final=False))
    todo = [p for p in P.values() if not p["final"]]
    D, lost = {}, []
    if todo:
        for coin in sorted(set(BIG) | {p["coin"] for p in P.values()}):
            try:
                rows = candles(coin, now)
                if len(rows) >= 100:
                    D[coin] = prepare(rows)
            except Exception as ex:  # noqa: BLE001
                lost.append("%s (%s)" % (coin, str(ex)[:40]))
        if len(D) < 15:
            print("only %d coins' prices came back, so nothing was changed. %s" % (len(D), "; ".join(lost[:3])))
            return
    for p in todo:
        d = D.get(p["coin"])
        m = replay(d, p["t0"], p["side"]) if d else None
        old = now - p["t0"] > 21 * DAY
        if m is None:
            p["final"] = old                 # its prices never came: leave it as it is
            continue
        rest = {}
        for c, e in D.items():
            up = chg24(e, p["t0"]) if c != p["coin"] else None
            r = replay(e, p["t0"], p["side"]) if up is not None and (p["side"] > 0 or up <= PUMP) else None
            if r:
                rest[c] = r
        if len(rest) < 10 or len(rest) < .7 * len(p.get("rest") or []):
            continue                         # too many prices missing this time: keep what it had
        running = [r[1] for r in rest.values()]
        p.update(mine=round(m[0], 3), rest=[round(r[0], 3) for r in rest.values()], open=m[1], final=not m[1] and not any(running))
    write(STATE, st)
    g = ((data.get("rule") or {}).get("guard") or {}).get("long_min_interest")
    lmin = g if isinstance(g, (int, float)) else LONG_MIN
    out = dict(version=1, at=dt.datetime.fromtimestamp(now / 1000, dt.timezone.utc).isoformat(timespec="seconds"), started=st["started"],
               coins=len(D) or st.get("coins"), long_min=lmin)
    if D:
        st["coins"] = len(D)
        write(STATE, st)
    for name, side in (("shorts", -1), ("longs", 1)):
        rows = sorted((p for p in P.values() if p["side"] == side and p.get("rest") and (side < 0 or (p.get("iv") or 0) >= lmin)), key=lambda p: p["t0"])
        out[name] = dict(all=score(rows), new=score([p for p in rows if p["t0"] >= st["started"]]),
                         picks=[[p["t0"], p["coin"], p["mine"], round(sum(p["rest"]) / len(p["rest"]), 3), int(p["open"]), len(p["rest"])] for p in rows])
        s = out[name]["all"]
        print("%s: %d picks %+.1fR, any other coin %+.1fR%s" % (name, s["n"], s.get("mine", 0), s.get("other", 0),
              ", hat %.0f%%" % s["hat"] if "hat" in s else ""))
    write(WWW / "picks.json", out)
    if lost:
        print("no prices for: " + ", ".join(lost[:6]))


if __name__ == "__main__":
    main()

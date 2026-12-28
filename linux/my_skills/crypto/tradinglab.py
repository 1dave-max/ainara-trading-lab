"""Trading lab for Ataria auto-trading on Hyperliquid.

Reads the user's live Ataria wizard settings (risk limits, leverage, position
limits, circuit breaker, stop distances, screener gates), scores how much they
let auto-trading risk, reads the Hyperliquid account and trade history
(read-only public info API, wallet address only), and serves an interactive
lab card (my_skills/_components/CryptoTradinglab) where every slider move is
re-checked instantly.

Never places, edits or cancels orders and never writes the config: wizard
settings are changed by the user in the Setup Wizard.

Standalone:  python tradinglab.py [--changes "max_leverage=3"] [--no-live] [--out lab.html]
"""

import asyncio
import hashlib
import json
import logging
import os
import bisect
import math
import re
import sqlite3
import sys
import urllib.error
import urllib.request
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Any, Deque, Dict, List, Literal, Optional, Set, Tuple

import yaml

try:  # Inside Ainara
    from ainara.framework.config import config as _cfg
    from ainara.framework.config import get_data_dir
    from ainara.framework.skill import Skill

    _HAS_AINARA = True
except Exception:  # Standalone CLI run without the framework importable
    _cfg = None
    _HAS_AINARA = False

    def get_data_dir() -> Path:  # type: ignore[misc]
        win = Path.home() / "Saved Games" / "Ainara"
        if os.name == "nt" or win.is_dir():
            return win / "Data" if (win / "Data").is_dir() else win
        return Path.home() / ".local" / "state" / "ainara"

    class Skill:  # type: ignore[no-redef]
        def __init__(self):
            self.name = self.__class__.__name__


logger = logging.getLogger(__name__)

HL_INFO_URL = "https://api.hyperliquid.xyz/info"
ATARIA_APP = Path("nexus") / ".apps" / "khromalabs.ataria"
OUTPUT_SUBDIR = "trading_lab"

DOC_FALLBACK = {
    "skills.nexus.khromalabs.ataria.crypto.screener": {
        "scoring.min_rr_feasibility": 1.8,
        "labels.tier_frenzy": "Frenzy Momentum Entry",
        "overextension_drive.extreme_drive_threshold": 0.85,
        "regime_detection.chop_ranging_threshold": 50,
        "ranging_market.min_boundary_touches": 2,
        "ranging_market.sl_atr_buffer": 0.25,
        "risk_limits.max_positions": 10,
    },
    "skills.nexus.khromalabs.ataria.crypto.tradingorders": {
        "risk_limits.max_position_risk_pct": 3,
        "risk_limits.max_leverage": 5.0,
        "risk_limits.max_position_percentage": 0.15,
    },
}

# Ataria "Shared Properties" (market analysis service + CCXT provider) and their
# defaults as shown in the Polaris setup wizard for Ataria v0.3.2. These are not
# in the documentation site, so they are listed here for offline validation.
WIZARD_SHARED: Dict[str, Dict[str, Any]] = json.loads(r'''{"skills.nexus.khromalabs.ataria.crypto.framework.market_analysis_service": {"bias_intervals.15m": "1h", "bias_intervals.1d": "1w", "bias_intervals.1h": "4h", "bias_intervals.4h": "1d", "buffered_entry.aex_safety_factor": 1.3, "buffered_entry.drive_ceiling": 0.8, "buffered_entry.drive_floor": 0.4, "buffered_entry.dry_macro_drive": false, "buffered_entry.entry_atr_buffer": 0.3, "buffered_entry.max_sl_atr_buffer": 2.5, "buffered_entry.min_macro_entry_buffer": 0.05, "buffered_entry.sl_atr_buffer": 1.5, "buffered_entry.sl_chop_ceiling": 2.5, "buffered_entry.sl_chop_floor": 1.5, "buffered_entry.sl_chop_high": 100, "buffered_entry.sl_chop_low": 30, "buffered_entry.use_aex_sl_floor": false, "buffered_entry.use_choppiness_sl": true, "buffered_entry.use_macro_drive": true, "custom_intervals": [], "interval_profiles.15m.bos_lookback": 6, "interval_profiles.15m.drive_momentum_floor_pct": 0.8, "interval_profiles.15m.drive_momentum_full_pct": 3, "interval_profiles.15m.ema_regime_change_window": 50, "interval_profiles.15m.expansion_atr_multiple": 3, "interval_profiles.15m.htf_lookback": 120, "interval_profiles.15m.median_dev_lookback": 30, "interval_profiles.15m.median_overextension_atr": 2, "interval_profiles.15m.ob_lookback": 48, "interval_profiles.15m.obv_lookback": 48, "interval_profiles.15m.sma_long": 50, "interval_profiles.15m.sma_short": 20, "interval_profiles.15m.stop_hostility_lookback": 48, "interval_profiles.15m.wick_risk.killer_wick_multiple": 3, "interval_profiles.15m.wick_risk.killer_wick_repetitions": 2, "interval_profiles.15m.wick_risk.lookback": 20, "interval_profiles.15m.wick_risk.min_frequency": 0.25, "interval_profiles.15m.wick_risk.wick_atr_multiple": 2.5, "interval_profiles.1d.bos_lookback": 6, "interval_profiles.1d.drive_momentum_floor_pct": 4, "interval_profiles.1d.drive_momentum_full_pct": 15, "interval_profiles.1d.ema_regime_change_window": 30, "interval_profiles.1d.expansion_atr_multiple": 4, "interval_profiles.1d.htf_lookback": 120, "interval_profiles.1d.median_dev_lookback": 30, "interval_profiles.1d.median_overextension_atr": 2, "interval_profiles.1d.ob_lookback": 30, "interval_profiles.1d.obv_lookback": 14, "interval_profiles.1d.sma_long": 200, "interval_profiles.1d.sma_short": 20, "interval_profiles.1d.stop_hostility_lookback": 30, "interval_profiles.1d.wick_risk.killer_wick_multiple": 4, "interval_profiles.1d.wick_risk.killer_wick_repetitions": 2, "interval_profiles.1d.wick_risk.lookback": 20, "interval_profiles.1d.wick_risk.min_frequency": 0.25, "interval_profiles.1d.wick_risk.wick_atr_multiple": 2.5, "interval_profiles.1h.bos_lookback": 5, "interval_profiles.1h.drive_momentum_floor_pct": 1.5, "interval_profiles.1h.drive_momentum_full_pct": 5, "interval_profiles.1h.ema_regime_change_window": 30, "interval_profiles.1h.expansion_atr_multiple": 3.5, "interval_profiles.1h.htf_lookback": 120, "interval_profiles.1h.median_dev_lookback": 30, "interval_profiles.1h.median_overextension_atr": 2, "interval_profiles.1h.ob_lookback": 36, "interval_profiles.1h.obv_lookback": 36, "interval_profiles.1h.sma_long": 50, "interval_profiles.1h.sma_short": 20, "interval_profiles.1h.stop_hostility_lookback": 36, "interval_profiles.1h.wick_risk.killer_wick_multiple": 4, "interval_profiles.1h.wick_risk.killer_wick_repetitions": 2, "interval_profiles.1h.wick_risk.lookback": 20, "interval_profiles.1h.wick_risk.min_frequency": 0.25, "interval_profiles.1h.wick_risk.wick_atr_multiple": 2.5, "interval_profiles.4h.bos_lookback": 4, "interval_profiles.4h.drive_momentum_floor_pct": 2.5, "interval_profiles.4h.drive_momentum_full_pct": 8, "interval_profiles.4h.ema_regime_change_window": 30, "interval_profiles.4h.expansion_atr_multiple": 4, "interval_profiles.4h.htf_lookback": 120, "interval_profiles.4h.median_dev_lookback": 30, "interval_profiles.4h.median_overextension_atr": 2, "interval_profiles.4h.ob_lookback": 24, "interval_profiles.4h.obv_lookback": 20, "interval_profiles.4h.sma_long": 100, "interval_profiles.4h.sma_short": 50, "interval_profiles.4h.stop_hostility_lookback": 24, "interval_profiles.4h.wick_risk.killer_wick_multiple": 4, "interval_profiles.4h.wick_risk.killer_wick_repetitions": 2, "interval_profiles.4h.wick_risk.lookback": 20, "interval_profiles.4h.wick_risk.min_frequency": 0.25, "interval_profiles.4h.wick_risk.wick_atr_multiple": 2.5, "key_levels.atr_multiples": [1.3, 2.5], "key_levels.bos_extension_ratio": 1, "key_levels.confluence_threshold_atr": 0.3, "key_levels.max_levels": 10, "key_levels.ob_distance_tolerance_atr": 1, "order_blocks.impulse_window": 5, "order_blocks.min_impulse_atr": 1.5, "order_blocks.mitigation_mode": "wick", "order_blocks.ob_validation_mode": "intermediate", "range_boundaries.cluster_atr_tolerance": 0.5, "range_boundaries.min_touches": 2, "trend_continuation.ema_fast": 12, "trend_continuation.ema_slow": 50, "trend_continuation.min_body_ratio": 0.5, "trend_continuation.min_resumption_volume_ratio": 1, "trend_continuation.proximity_atr_mult": 0.5, "trend_continuation.pullback_lookback": 5, "trend_continuation.vol_contraction_strict": 0.7, "trend_continuation.vol_contraction_threshold": 0.8, "trend_continuation.volume_period": 20, "wick_risk.killer_wick_multiple": 4, "wick_risk.killer_wick_repetitions": 2, "wick_risk.lookback": 20, "wick_risk.min_frequency": 0.25, "wick_risk.wick_atr_multiple": 2.5}, "skills.nexus.khromalabs.ataria.crypto.providers.ccxt_trading": {"active_provider": "hyperliquid", "sandbox_mode": false}}''')
for _pre, _props in WIZARD_SHARED.items():
    DOC_FALLBACK.setdefault(_pre, {}).update(_props)

MARKET = "skills.nexus.khromalabs.ataria.crypto.framework.market_analysis_service"
SCREENER = "skills.nexus.khromalabs.ataria.crypto.screener"
ORDERS = "skills.nexus.khromalabs.ataria.crypto.tradingorders"

SEV_ORDER = {"critical": 0, "warning": 1, "info": 2, "good": 3}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _num(v: Any) -> Optional[float]:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip())
        except ValueError:
            return None
    return None


def _fmt(v: Any, nd: int = 2) -> str:
    if v is None:
        return "--"
    if isinstance(v, float):
        if v.is_integer():
            return str(int(v))
        out = f"{v:.{nd}f}"
        return out.rstrip("0").rstrip(".") if "." in out else out
    return str(v)


def _cfg_get(key: str, default=None):
    if not _HAS_AINARA:
        return default
    try:
        return _cfg.get_exact(key, default)
    except Exception:
        return default


# Names that must never have their value published: the lab is served over HTTP on the home network,
# so anything credential-shaped is listed by name only.
_SECRET_RE = re.compile(r"key|token|secret|password|passwd|credential|wallet|address|private|seed|mnemonic|cookie|auth", re.I)


_REF_RE = re.compile(r"^\s*\{\{\s*\$([\w.]+)\s*\}\}\s*$")


# Settings the lab reads and reasons about that are in neither Ataria's documentation nor, until you change
# one, your config. Without these the search cannot find the setting behind a row the lab itself shows --
# the stop-hostility gate being the one that matters, since a whole tuning row hangs on it.
LAB_KNOWN_SETTINGS = (
    (("skills.nexus.khromalabs.ataria.crypto.framework.market_analysis_service.stop_hostility.deep_gate_margin_pct",
      "skills.nexus.khromalabs.ataria.crypto.analysis.stop_hostility.deep_gate_margin_pct",
      "market_analysis.stop_hostility.deep_gate_margin_pct"),
     "stop_hostility.deep_gate_margin_pct", "market_analysis", 30.0,
     "How deep a stop may sit in hostile territory before the coin is dropped before the shortlist. "
     "Coins deeper than this never reach the screener's list, so the lab cannot test looser values."),
)


def _undocumented_lab_settings(have: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    seen = {o["path"] for o in have}
    for paths, key, section, default, summary in LAB_KNOWN_SETTINGS:
        if any(p in seen for p in paths):
            continue
        val, src = None, None
        for p in paths:
            val = _cfg_get(p)
            if val is not None:
                src = "your config"
                break
        rows.append({"path": paths[0], "section": section, "key": key,
                     "value": default if val is None else val,
                     "source": src or "Ataria default (not in its docs)",
                     "summary": summary, "origin": "Ataria"})
    return rows


def _resolve_setting_refs(rows: List[Dict[str, Any]]) -> None:
    """A plan can set one value to another: `{{$market_analysis.stop_hostility.deep_gate_margin_pct}}`
    means "whatever that setting is". Ataria resolves those at load; the lab was showing the placeholder,
    which tells you nothing about what is in force. Resolved in place, with the reference kept alongside."""
    by_tail: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        path = str(r.get("path") or "")
        for tail in (path, path.split(".", 1)[-1]):
            by_tail.setdefault(tail, r)
    for r in rows:
        m = _REF_RE.match(str(r.get("value") or ""))
        if not m:
            continue
        want = m.group(1)
        hit = by_tail.get(want) or next(
            (x for x in rows if str(x.get("path") or "").endswith("." + want)), None)
        if hit is None:
            # The alias a plan uses need not spell the config path: $market_analysis.stop_hostility.x
            # points at ...market_analysis_service.stop_hostility.x. Match on the trailing segments
            # instead, and only when exactly one setting ends that way.
            parts = want.split(".")
            for n in range(1, len(parts)):
                tail = ".".join(parts[n:])
                found = [x for x in rows
                         if x is not r and str(x.get("path") or "").endswith("." + tail)]
                if len(found) == 1:
                    hit = found[0]
                    break
        if hit is not None and hit is not r:
            r["ref"] = want
            r["value"] = hit.get("value")
            continue
        for pre in ("skills.nexus.khromalabs.ataria.crypto.framework.market_analysis_service.",
                    "skills.nexus.khromalabs.ataria.crypto.", "skills.nexus.khromalabs.ataria.", ""):
            tail = want.split(".", 1)[-1] if pre.endswith("market_analysis_service.") else want
            got = _cfg_get(pre + tail)
            if got is not None:
                r["ref"], r["value"] = want, got
                break


def _config_extras(documented: Set[str], limit: int = 400) -> List[Dict[str, Any]]:
    """Ataria settings that are in your config file but not in Ataria's generated documentation, so the
    documented list cannot see them (top_n is one). Only the Ataria subtree of the config is walked --
    never the rest of the file, which holds provider credentials -- and inside it any key whose name looks
    like a credential is listed without its value."""
    try:
        raw = yaml.safe_load((_config_dir() / "ainara.yaml").read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return []
    node: Any = raw
    for part in ("skills", "nexus", "khromalabs", "ataria"):
        node = node.get(part) if isinstance(node, dict) else None
        if not isinstance(node, dict):
            return []
    rows: List[Dict[str, Any]] = []

    def walk(d: Dict[str, Any], trail: List[str]) -> None:
        for k, v in sorted(d.items(), key=lambda kv: str(kv[0])):
            path = trail + [str(k)]
            if isinstance(v, dict):
                walk(v, path)
                continue
            if len(rows) >= limit:
                return
            full = "skills.nexus.khromalabs.ataria." + ".".join(path)
            if full in documented:
                continue
            if isinstance(v, (list, tuple)) and any(isinstance(x, (dict, list, tuple)) for x in v):
                continue      # a structure, not a setting a search box can usefully show
            secret = bool(_SECRET_RE.search(str(k)))
            rows.append({
                "path": full, "section": path[-2] if len(path) > 1 else "ataria", "key": str(k),
                "value": "hidden" if secret else (list(v) if isinstance(v, tuple) else v),
                "source": "your config (undocumented)",
                "summary": ("Value hidden: the name looks like a credential, so the lab lists it without its value. "
                            if secret else "")
                           + "In your config file but not in Ataria's documentation, so there is no description "
                             "or default to compare it against.",
                "origin": "your config"})

    walk(node, [])
    return rows


def _mask_addr(a: Optional[str]) -> str:
    if not a or len(a) < 10:
        return "--"
    return f"{a[:6]}...{a[-4:]}"


def _finding(sev: str, area: str, title: str, detail: str, param: str = "") -> Dict[str, str]:
    return {"sev": sev, "area": area, "title": title, "detail": detail, "param": param}



# ---------------------------------------------------------------------------
# Alias resolution (live config -> installed app registry -> docs -> fallback)
# ---------------------------------------------------------------------------
class AliasResolver:
    def __init__(self, overrides: Optional[Dict[str, Any]] = None):
        self.overrides = overrides or {}
        self.docs = self._load_docs()

    @staticmethod
    def _load_docs() -> Dict[str, Dict[str, Dict[str, Any]]]:
        """Parse the installed Ataria documentation site's search index.

        Returns {config_prefix: {key: {"default": v, "summary": text}}}.
        """
        out: Dict[str, Dict[str, Dict[str, Any]]] = {}
        try:
            idx = get_data_dir() / ATARIA_APP / "site" / "search" / "search_index.json"
            data = json.loads(idx.read_text(encoding="utf-8"))
        except Exception:
            return out
        for doc in data.get("docs", []):
            m = re.match(r"generated/(\w+)/(\w+)\.html#", doc.get("location", ""))
            if not m or "<code>" not in doc.get("title", ""):
                continue
            key = re.sub(r"</?code>", "", doc["title"])
            text = re.sub(r"<[^>]+>", "", doc.get("text", ""))
            prefix = f"skills.nexus.khromalabs.ataria.{m.group(1)}.{m.group(2)}"
            default: Any = None
            dm = re.search(r"Default Value:\s*(.+?)\s+Type:", text)
            if dm:
                raw = dm.group(1).strip()
                try:
                    default = yaml.safe_load(raw)
                except Exception:
                    default = raw
            summary = re.split(r"Default Value:", text)[0].strip()
            out.setdefault(prefix, {})[key] = {"default": default, "summary": summary}
        return out

    @staticmethod
    def _registry(prefix: str, key: str) -> Optional[Tuple[bool, Any]]:
        """Look the key up in the live _PROPERTIES of the installed app."""
        if not _HAS_AINARA or not prefix.startswith("skills.nexus"):
            return None
        try:
            import importlib

            from ainara.framework.skill_properties import ConfigurablePropertiesMixin

            mod = "ainara.nexus" + prefix[len("skills.nexus"):]
            importlib.import_module(mod)
            classes = ConfigurablePropertiesMixin._runtime_registry.get(mod) or set()
            if not classes:
                return None
            for c in classes:
                props = getattr(c, "_PROPERTIES", None) or {}
                if key in props:
                    d = props[key]
                    return True, d.get("default") if isinstance(d, dict) else None
            return False, None
        except Exception:
            return None

    def resolve(self, prefix: str, key: str) -> Dict[str, Any]:
        full = f"{prefix}.{key}"
        res: Dict[str, Any] = {"path": full, "value": None, "source": "unresolved",
                               "declared": None, "summary": ""}
        doc = self.docs.get(prefix, {}).get(key)
        if doc:
            res["summary"] = doc["summary"]
        reg = self._registry(prefix, key)
        if reg is not None:
            res["declared"] = reg[0]
        elif prefix in self.docs:
            res["declared"] = key in self.docs[prefix]
        elif prefix in WIZARD_SHARED:
            res["declared"] = key in WIZARD_SHARED[prefix]
        if full in self.overrides:
            res.update(value=self.overrides[full], source="what-if")
            return res
        live = _cfg_get(full)
        if live is not None:
            res.update(value=live, source="your config")
            return res
        if reg is not None and reg[0]:
            res.update(value=reg[1], source="app default")
            return res
        if doc is not None:
            res.update(value=doc["default"], source="documented default")
            return res
        fb = DOC_FALLBACK.get(prefix, {})
        if key in fb:
            res.update(value=fb[key], source="wizard default" if prefix in WIZARD_SHARED else "documented default")
            if res["declared"] is None:
                res["declared"] = True
        return res


# ---------------------------------------------------------------------------
# Hyperliquid (read-only public info endpoint)
# ---------------------------------------------------------------------------
def _hl_post(payload: Dict[str, Any], timeout: float = 10.0) -> Any:
    req = urllib.request.Request(
        HL_INFO_URL, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def fetch_hyperliquid(address: Optional[str]) -> Dict[str, Any]:
    live: Dict[str, Any] = {"ok": False, "error": None, "address": _mask_addr(address), **_stop_cost()}
    try:
        meta, ctxs = _hl_post({"type": "metaAndAssetCtxs"})
        rows = []
        for u, c in zip(meta.get("universe", []), ctxs):
            if u.get("isDelisted"):
                continue
            f = _num(c.get("funding")) or 0.0
            oi = (_num(c.get("openInterest")) or 0.0) * (_num(c.get("markPx")) or 0.0)
            rows.append({"coin": u.get("name"), "funding_1h": f, "oi_usd": oi})
        thr = 0.0002  # 0.02% "concerning funding" level
        live["funding"] = {
            "markets": len(rows),
            "beyond_thr_as_hourly": sum(1 for r in rows if abs(r["funding_1h"]) > thr),
            "beyond_thr_as_8h": sum(1 for r in rows if abs(r["funding_1h"] * 8) > thr),
            "top": sorted(rows, key=lambda r: r["oi_usd"], reverse=True)[:8],
        }
        live["ok"] = True
    except Exception as e:
        live["error"] = f"Hyperliquid market data unavailable: {e}"
        return live

    if not address:
        live["account_error"] = "No wallet address configured (apis.cryptoexchanges.hyperliquid.wallet_address)."
        return live
    try:
        st = _hl_post({"type": "clearinghouseState", "user": address})
        orders = _hl_post({"type": "frontendOpenOrders", "user": address})
        ms = st.get("marginSummary", {}) or {}
        equity = _num(ms.get("accountValue")) or 0.0
        positions = []
        for ap in st.get("assetPositions", []):
            p = ap.get("position", {})
            szi = _num(p.get("szi")) or 0.0
            if szi == 0:
                continue
            coin = p.get("coin")
            entry = _num(p.get("entryPx")) or 0.0
            stops = [o for o in orders if o.get("coin") == coin and o.get("isTrigger")
                     and o.get("reduceOnly") and "stop" in str(o.get("orderType", "")).lower()]
            risk_usd = None
            if stops:
                trig = [_num(o.get("triggerPx")) for o in stops if _num(o.get("triggerPx"))]
                if trig:
                    # The stop that would be hit first
                    sl = max(trig) if szi > 0 else min(trig)
                    risk_usd = max(0.0, (entry - sl) * szi) if szi > 0 else max(0.0, (sl - entry) * -szi)
            lev = (p.get("leverage") or {}).get("value")
            positions.append({
                "coin": coin, "side": "LONG" if szi > 0 else "SHORT",
                "value": _num(p.get("positionValue")) or 0.0,
                "upnl": _num(p.get("unrealizedPnl")) or 0.0,
                "leverage": lev, "liq": _num(p.get("liquidationPx")),
                "risk_usd": risk_usd,
                "risk_pct": (risk_usd / equity * 100) if (risk_usd is not None and equity) else None,
                "protected": bool(stops),
            })
        entry_orders = [o for o in orders if not o.get("reduceOnly")]
        live.update(
            equity=equity,
            margin_used=_num(ms.get("totalMarginUsed")) or 0.0,
            notional=_num(ms.get("totalNtlPos")) or 0.0,
            positions=positions,
            pending_entries=len(entry_orders),
            slots_used=len(positions) + len(entry_orders),
            open_risk_pct=sum(p["risk_pct"] or 0 for p in positions),
            unprotected=[p["coin"] for p in positions if not p["protected"]],
            account_ok=True,
        )
    except Exception as e:
        live["account_error"] = f"Account data unavailable: {e}"
    return live


def parse_changes(changes: Any) -> Dict[str, Any]:
    if not changes:
        return {}
    if isinstance(changes, dict):
        return dict(changes)
    s = str(changes).strip()
    if s.startswith("{"):
        try:
            return json.loads(s)
        except json.JSONDecodeError:
            pass
    out: Dict[str, Any] = {}
    for part in re.split(r"[,;\n]+", s):
        if "=" in part or ":" in part:
            k, _, val = re.split(r"(=|:)", part, maxsplit=1)
            k, val = k.strip(), val.strip()
            n = _num(val)
            out[k] = n if n is not None else val
    return out



# ---------------------------------------------------------------------------
# Trade history (Hyperliquid, read-only). Fills are rebuilt into round-trip
# trades per coin: a trade opens when the position leaves 0 and closes when it
# returns to 0 (a flip closes one trade and opens the next).
# ---------------------------------------------------------------------------
BREAKEVEN_FRACTION = 0.001  # |net| <= 0.1% of peak notional counts as breakeven


def _paged(kind: str, address: str, start_ms: int, key_time=lambda x: x.get("time", 0), cap: int = 10) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen = set()
    cursor = start_ms
    for _ in range(cap):
        page = _hl_post({"type": kind, "user": address, "startTime": cursor}, timeout=20) or []
        new = 0
        for x in page:
            ident = (x.get("tid"), x.get("hash"), key_time(x), json.dumps(x.get("delta", ""), sort_keys=True))
            if ident in seen:
                continue
            seen.add(ident)
            out.append(x)
            new += 1
        if not page or new == 0:
            break
        last = max(key_time(x) for x in page)
        if last <= cursor:
            break
        cursor = last  # same-ms duplicates are filtered by `seen`
        if len(page) < 500:
            break
    return out


def build_trades(fills: List[Dict[str, Any]], funding: List[Dict[str, Any]],
                 equity_hist: List[Tuple[int, float]]) -> Dict[str, Any]:
    perp = [f for f in fills if not str(f.get("coin", "")).startswith("@") and "/" not in str(f.get("coin", ""))]
    skipped_spot = len(fills) - len(perp)
    perp.sort(key=lambda f: (f.get("time", 0), f.get("tid", 0)))
    eps = 1e-12
    trades: List[Dict[str, Any]] = []
    cur: Dict[str, Dict[str, Any]] = {}
    pos: Dict[str, float] = {}

    def _new(coin, t, direction, partial):
        return {"coin": coin, "side": direction, "open": t, "close": None, "pnl": 0.0, "fees": 0.0,
                "funding": 0.0, "peak_notional": 0.0, "fills": 0, "liquidated": False, "partial": partial,
                "entry_px": None}

    for f in perp:
        coin = f["coin"]
        sz = _num(f.get("sz")) or 0.0
        px = _num(f.get("px")) or 0.0
        signed = sz if f.get("side") == "B" else -sz
        p0 = pos.get(coin)
        if p0 is None:
            p0 = _num(f.get("startPosition")) or 0.0
        p1 = p0 + signed
        t = int(f.get("time", 0))
        tr = cur.get(coin)
        if tr is None and abs(p0) > eps:
            tr = cur[coin] = _new(coin, t, "LONG" if p0 > 0 else "SHORT", True)
        if tr is None and abs(p1) > eps:
            tr = cur[coin] = _new(coin, t, "LONG" if p1 > 0 else "SHORT", False)
            tr["entry_px"] = px
        if tr is None:
            continue
        tr["pnl"] += _num(f.get("closedPnl")) or 0.0
        tr["fees"] += _num(f.get("fee")) or 0.0
        tr["fills"] += 1
        tr["peak_notional"] = max(tr["peak_notional"], abs(p1) * px, abs(p0) * px)
        if f.get("liquidation") or "liquidat" in str(f.get("dir", "")).lower():
            tr["liquidated"] = True
        flipped = abs(p0) > eps and abs(p1) > eps and (p0 > 0) != (p1 > 0)
        if abs(p1) <= eps or flipped:
            tr["close"] = t
            tr["close_oid"], tr["exit_px"] = f.get("oid"), px   # which order closed it (stop, target or a plain close)
            trades.append(tr)
            cur.pop(coin, None)
            if flipped:
                nt = cur[coin] = _new(coin, t, "LONG" if p1 > 0 else "SHORT", False)
                nt["entry_px"] = px
                nt["peak_notional"] = abs(p1) * px
        pos[coin] = 0.0 if abs(p1) <= eps else p1
    open_trades = list(cur.values())

    for ev in funding:
        d = ev.get("delta") or {}
        coin, t, usd = d.get("coin"), int(ev.get("time", 0)), _num(d.get("usdc")) or 0.0
        for tr in trades + open_trades:
            if tr["coin"] == coin and tr["open"] <= t <= (tr["close"] or 1 << 62):
                tr["funding"] += usd
                break

    def equity_at(ms: int) -> Optional[float]:
        best = None
        for ts, v in equity_hist:
            if ts <= ms:
                best = v
            else:
                break
        return best if best is not None else (equity_hist[0][1] if equity_hist else None)

    for tr in trades:
        tr["net"] = tr["pnl"] - tr["fees"] + tr["funding"]
        be = BREAKEVEN_FRACTION * max(tr["peak_notional"], 1e-9)
        tr["outcome"] = ("LIQUIDATED" if tr["liquidated"] else
                         "BREAKEVEN" if abs(tr["net"]) <= be else ("WIN" if tr["net"] > 0 else "LOSS"))
        eq = equity_at(tr["open"])
        tr["equity_at_open"] = eq
        tr["net_pct_equity"] = (tr["net"] / eq * 100) if eq else None
        tr["hours"] = (tr["close"] - tr["open"]) / 3_600_000
    return {"trades": trades, "open": open_trades, "skipped_spot_fills": skipped_spot}


def trade_stats(trades: List[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(trades)
    wins = [t for t in trades if t["outcome"] == "WIN"]
    losses = [t for t in trades if t["outcome"] in ("LOSS", "LIQUIDATED")]
    be = [t for t in trades if t["outcome"] == "BREAKEVEN"]
    liq = [t for t in trades if t["outcome"] == "LIQUIDATED"]
    gw = sum(t["net"] for t in wins)
    gl = -sum(t["net"] for t in losses)
    decided = len(wins) + len(losses)
    streak = worst = 0
    for t in sorted(trades, key=lambda x: x["close"]):
        streak = streak + 1 if t in losses else 0
        worst = max(worst, streak)
    cum = peak = dd = 0.0
    for t in sorted(trades, key=lambda x: x["close"]):
        cum += t["net"]
        peak = max(peak, cum)
        dd = max(dd, peak - cum)
    worst_pct = [t["net_pct_equity"] for t in losses if t.get("net_pct_equity") is not None]
    return {
        "trades": n, "wins": len(wins), "losses": len(losses) - len(liq), "breakeven": len(be), "liquidated": len(liq),
        "win_rate_pct": (len(wins) / decided * 100) if decided else None,
        "net_usd": sum(t["net"] for t in trades), "fees_usd": sum(t["fees"] for t in trades),
        "funding_usd": sum(t["funding"] for t in trades),
        "avg_win_usd": (gw / len(wins)) if wins else None, "avg_loss_usd": (gl / len(losses)) if losses else None,
        "payoff_ratio": ((gw / len(wins)) / (gl / len(losses))) if wins and losses and gl else None,
        "profit_factor": (gw / gl) if gl else None,
        "expectancy_usd": (sum(t["net"] for t in trades) / n) if n else None,
        "max_consecutive_losses": worst, "max_drawdown_usd": dd,
        "worst_loss_pct_equity": min(worst_pct) if worst_pct else None,
        "avg_hold_hours": (sum(t["hours"] for t in trades) / n) if n else None,
    }


def fetch_trade_history(address: Optional[str], days: Optional[int] = None) -> Dict[str, Any]:
    if not address:
        return {"ok": False, "error": "No Hyperliquid wallet address configured (apis.cryptoexchanges.hyperliquid.wallet_address)."}
    try:
        now = int(datetime.now().timestamp() * 1000)
        start = 0 if not days else now - days * 86_400_000
        fills = _paged("userFillsByTime", address, start)
        funding = _paged("userFunding", address, start)
        equity_hist: List[Tuple[int, float]] = []
        try:
            for name, body in _hl_post({"type": "portfolio", "user": address}) or []:
                if name in ("perpAllTime", "allTime"):
                    equity_hist = sorted((int(ts), float(v)) for ts, v in body.get("accountValueHistory", []))
                    if name == "perpAllTime" and equity_hist:
                        break
        except Exception:
            pass
        built = build_trades(fills, funding, equity_hist)
        trades = built["trades"]
        try:   # how each trade ended: the order type of its closing fill
            kinds: Dict[Any, str] = {}
            for h in _hl_post({"type": "historicalOrders", "user": address}, timeout=8.0) or []:
                o = (h or {}).get("order") or {}
                if o.get("oid") is not None:
                    kinds[o["oid"]] = str(o.get("orderType") or "").lower()
            for t in trades:
                ot = kinds.get(t.get("close_oid"), "")
                t["close_type"] = ("liquidated" if t.get("liquidated") else "stop" if "stop" in ot
                                   else "target" if "take profit" in ot else "market" if ot else None)
        except Exception:  # noqa: BLE001  the label is a nicety; never let it break the history
            pass
        keep = ("coin", "side", "open", "close", "net", "pnl", "fees", "funding", "outcome",
                "net_pct_equity", "hours", "peak_notional", "partial", "entry_px", "close_type")
        return {
            "ok": True, "address": _mask_addr(address), "fetched": now, "fills": len(fills),
            "skipped_spot_fills": built["skipped_spot_fills"],
            "fill_cap_hit": len(fills) >= 10000,
            "trades": [{k: t.get(k) for k in keep} for t in trades],
            "open_positions": [{"coin": t["coin"], "side": t["side"], "since": t["open"]} for t in built["open"]],
            "stats": trade_stats(trades),
            "equity_history": equity_hist[-400:],
        }
    except Exception as e:
        return {"ok": False, "error": f"Hyperliquid history unavailable: {e}"}


TRADINGACCOUNT = "skills.nexus.khromalabs.ataria.crypto.tradingaccount"
DOC_FALLBACK.setdefault(TRADINGACCOUNT, {}).update({"circuit_breaker_pct": -5.0, "pnl_window_hours": 24})
DOC_FALLBACK[SCREENER].update({"choppiness_breaker.grey_zone_threshold": 50, "choppiness_breaker.hard_block_threshold": 60,
                               "regime_detection.chop_trending_threshold": 38})
WIZ_ORDERS = "Setup Wizard > Skills > Ataria > Crypto/Tradingorders"
WIZ_SCREENER = "Setup Wizard > Skills > Ataria > Crypto/Screener"
WIZ_SHARED = "Setup Wizard > Skills > Ataria > Shared Properties"
WIZ_ACCOUNT = "Setup Wizard > Skills > Ataria > Crypto/Tradingaccount"

# The wizard settings that decide how much auto-trading can risk. The ~100
# other screener/analysis settings tune signal detection; they can only be
# judged by backtesting, so the lab shows but doesn't score them.
WIZARD_PARAMS: List[Dict[str, Any]] = [
    {"id": "cap_risk", "prefix": ORDERS, "key": "risk_limits.max_position_risk_pct", "where": WIZ_ORDERS,
     "group": "Risk per trade", "title": "Max risk per trade", "unit": "% of account",
     "lo": 1, "hi": 3, "min": 0.5, "max": 10, "step": 0.5,
     "meaning": "The most a single trade may lose if its stop-loss is hit. Ataria's AI picks the size of each trade, but can never go above this.",
     "raise": "Each losing trade costs more; good runs grow faster, bad runs dig deeper.",
     "lower": "Every trade is smaller -- smoother results, slower growth."},
    {"id": "lev", "prefix": ORDERS, "key": "risk_limits.max_leverage", "where": WIZ_ORDERS,
     "group": "Risk per trade", "title": "Max leverage", "unit": "x",
     "lo": 2, "hi": 5, "min": 1, "max": 40, "step": 1,
     "meaning": "Highest leverage used on Hyperliquid perps. Liquidation sits roughly 1/leverage away from entry.",
     "raise": "Less margin per trade, but liquidation moves closer -- a wide stop can end up beyond the liquidation price.",
     "lower": "Liquidation is far away, but bigger positions need more margin and may get shrunk by the margin cap."},
    {"id": "mpp", "prefix": ORDERS, "key": "risk_limits.max_position_percentage", "where": WIZ_ORDERS,
     "group": "Risk per trade", "title": "Max margin per position", "unit": "fraction",
     "lo": 0.1, "hi": 0.25, "min": 0.01, "max": 1, "step": 0.01,
     "meaning": "Largest share of your account one position can tie up as margin (0.15 = 15%). Also decides how many full-size positions fit at once.",
     "raise": "Positions can be bigger and fewer fit side by side; one trade can dominate the account.",
     "lower": "Tight-stop trades get shrunk below your max risk; more positions fit at once."},
    {"id": "halt", "prefix": SCREENER, "key": "risk_limits.max_positions", "where": WIZ_SCREENER,
     "group": "How much at once", "title": "Max open positions", "unit": "positions",
     "lo": 2, "hi": 6, "min": 1, "max": 30, "step": 1,
     "meaning": "Open positions + pending entry orders before the screener stops looking for new trades.",
     "raise": "More trades at the same time. Crypto coins usually move together, so they tend to win or lose together.",
     "lower": "Fewer simultaneous bets -- a single bad market day hurts less."},
    {"id": "cb", "prefix": TRADINGACCOUNT, "key": "circuit_breaker_pct", "where": WIZ_ACCOUNT,
     "group": "How much at once", "title": "Circuit breaker", "unit": "% in window",
     "lo": -8, "hi": -3, "min": -30, "max": -1, "step": 0.5,
     "meaning": "If total P&L in the window (default 24h) falls below this, trading pauses: no new trades, and the guardian closes every open trade whose stop isn't yet past entry. Set it wider than a normal bad day, or it cuts trades before their own stops.",
     "raise": "(closer to 0) Pauses after smaller losing days; may miss rebounds.",
     "lower": "(more negative) Keeps trading through deeper losing days."},
    {"id": "rr_feas", "prefix": SCREENER, "key": "scoring.min_rr_feasibility", "where": WIZ_SCREENER,
     "group": "Which trades qualify", "title": "Min reward:risk", "unit": "R",
     "lo": 1.5, "hi": 2.5, "min": 0.5, "max": 5, "step": 0.1,
     "meaning": "A setup needs a target at least this many times further away than its stop, or it's dropped.",
     "raise": "Fewer trades, each paying more -- you can be wrong more often and still profit.",
     "lower": "More trades, smaller wins -- you need to be right more often."},
    {"id": "frenzy", "prefix": SCREENER, "key": "overextension_drive.extreme_drive_threshold", "where": WIZ_SCREENER,
     "group": "Which trades qualify", "title": "Frenzy threshold (market-order chases)", "unit": "drive",
     "lo": 0.8, "hi": 0.9, "min": 0.5, "max": 1, "step": 0.01,
     "meaning": "How extreme a parabolic move must be before Ataria jumps in AT MARKET instead of waiting for a pullback.",
     "raise": "Market-order chases become rare.", "lower": "More chases of stretched moves -- the riskiest kind of entry."},
    {"id": "chop_grey", "prefix": SCREENER, "key": "choppiness_breaker.grey_zone_threshold", "where": WIZ_SCREENER,
     "group": "Which trades qualify", "title": "Choppiness grey zone", "unit": "CHOP",
     "lo": 45, "hi": 55, "min": 20, "max": 90, "step": 1,
     "meaning": "Above this choppiness, a setup needs a fresh break of structure to count.",
     "raise": "Choppy markets get through with less proof.", "lower": "Demands fresh structure in milder chop."},
    {"id": "chop_hard", "prefix": SCREENER, "key": "choppiness_breaker.hard_block_threshold", "where": WIZ_SCREENER,
     "group": "Which trades qualify", "title": "Choppiness hard block", "unit": "CHOP",
     "lo": 55, "hi": 65, "min": 20, "max": 90, "step": 1,
     "meaning": "Above this choppiness nothing is traded. Must sit above the grey zone.",
     "raise": "Trades in messier markets.", "lower": "Stands aside sooner when markets get choppy."},
    {"id": "chop_rng", "prefix": SCREENER, "key": "regime_detection.chop_ranging_threshold", "where": WIZ_SCREENER,
     "group": "Which trades qualify", "title": "Ranging threshold", "unit": "CHOP",
     "lo": 45, "hi": 55, "min": 20, "max": 90, "step": 1,
     "meaning": "Choppiness at or above which a market counts as ranging (traded as bounces between walls).",
     "raise": "Fewer markets treated as ranges.", "lower": "More markets treated as ranges."},
    {"id": "chop_trd", "prefix": SCREENER, "key": "regime_detection.chop_trending_threshold", "where": WIZ_SCREENER,
     "group": "Which trades qualify", "title": "Trending threshold", "unit": "CHOP",
     "lo": 34, "hi": 42, "min": 10, "max": 80, "step": 1,
     "meaning": "Choppiness at or below which a market counts as trending. Must sit below the ranging threshold.",
     "raise": "More markets treated as trends.", "lower": "Only clean trends count."},
    {"id": "t_sl", "prefix": MARKET, "key": "buffered_entry.sl_atr_buffer", "where": WIZ_SHARED,
     "group": "Stops", "title": "Trend stop: minimum distance", "unit": "x ATR",
     "lo": 1.0, "hi": 2.0, "min": 0.3, "max": 5, "step": 0.1,
     "meaning": "Narrowest stop for trend trades, in multiples of the coin's normal swing (ATR).",
     "raise": "Fewer stop-outs from normal noise; positions get smaller for the same risk.",
     "lower": "Bigger positions, more stop-outs from normal noise."},
    {"id": "t_max", "prefix": MARKET, "key": "buffered_entry.max_sl_atr_buffer", "where": WIZ_SHARED,
     "group": "Stops", "title": "Trend stop: maximum distance", "unit": "x ATR",
     "lo": 2.0, "hi": 3.0, "min": 0.5, "max": 6, "step": 0.1,
     "meaning": "Widest normal stop for trend trades.",
     "raise": "Accepts wider stops -- check they stay inside the liquidation distance.",
     "lower": "Setups that need a wide stop get skipped more often."},
    {"id": "rng_buf", "prefix": SCREENER, "key": "ranging_market.sl_atr_buffer", "where": WIZ_SCREENER,
     "group": "Stops", "title": "Range stop buffer", "unit": "x ATR",
     "lo": 0.25, "hi": 0.5, "min": 0, "max": 2, "step": 0.05,
     "meaning": "In ranging markets the stop sits this far beyond the range wall.",
     "raise": "Range trades survive more wicks; reward:risk falls.", "lower": "Tight, binary range trades."},
    {"id": "touches", "prefix": SCREENER, "key": "ranging_market.min_boundary_touches", "where": WIZ_SCREENER,
     "group": "Stops", "title": "Range wall touches required", "unit": "touches",
     "lo": 2, "hi": 3, "min": 1, "max": 6, "step": 1,
     "meaning": "How many times a range edge must be tested before Ataria trades a bounce off it.",
     "raise": "Only well-tested ranges.", "lower": "Trades young ranges; more fake-outs."},
]
LAB_ONLY = [
    {"id": "atr_pct", "group": "Lab assumption", "title": "Typical coin swing (ATR)", "unit": "% of price",
     "lo": 2, "hi": 5, "min": 0.5, "max": 15, "step": 0.5, "value": 3.0,
     "meaning": "Not a setting -- used to turn ATR multiples into real % stops. Majors swing ~2-3% per 4h candle, alts 4-8%.",
     "raise": "Models more volatile coins.", "lower": "Models calmer coins."},
]
PARAM_BY_ID = {p["id"]: p for p in WIZARD_PARAMS + LAB_ONLY}


def resolve_wizard(resolver: Optional["AliasResolver"] = None) -> Tuple[Dict[str, float], Dict[str, str]]:
    resolver = resolver or AliasResolver()
    vals, src = {}, {}
    for p in WIZARD_PARAMS:
        r = resolver.resolve(p["prefix"], p["key"])
        vals[p["id"]] = _num(r["value"])
        src[p["id"]] = r["source"]
    for p in LAB_ONLY:
        vals[p["id"]], src[p["id"]] = float(p["value"]), "assumption"
    try:  # a viewer machine uses the trading machine's settings, not its own copy of the config
        remote = ((_mirror_json("lab.json", 600) or {}).get("lab") or {}).get("params") or []
        for rp in remote:
            if rp.get("id") in vals and isinstance(rp.get("value"), (int, float)) and rp.get("source") != "assumption":
                vals[rp["id"]], src[rp["id"]] = float(rp["value"]), "trading machine"
    except Exception:  # noqa: BLE001
        pass
    return vals, src


STOP_COST_MIN = 8      # stopped trades needed before their real cost replaces the setting in the risk check
STOP_COST_LAST = 20    # how many of the latest ones it looks at


def _halt_hi(hi: float, cb: float, r_day: float, seen: bool) -> float:
    """The most open positions the risk check calls normal. The fixed range assumes every trade risks the full setting; when
    trades have really cost less, allow as many as keep a day of nothing but stops within twice the breaker (12 at most)."""
    return max(hi, float(min(12, int(2 * cb / max(r_day, 1e-9))))) if seen else hi


def _stop_cost_path() -> Path:
    return Path(get_data_dir()) / OUTPUT_SUBDIR / "stop_cost.json"


def _save_stop_cost(trades: List[Dict[str, Any]]) -> None:
    """Remember what the latest stopped trades cost, as a share of the account (the middle one), for the risk check."""
    import statistics
    v = [-float(t["net_pct_equity"]) for t in sorted(trades, key=lambda t: t.get("close") or 0)
         if t.get("close_type") == "stop" and t.get("outcome") == "LOSS" and isinstance(t.get("net_pct_equity"), (int, float))][-STOP_COST_LAST:]
    try:
        _stop_cost_path().parent.mkdir(parents=True, exist_ok=True)
        _stop_cost_path().write_text(json.dumps({"n": len(v), "pct": round(statistics.median(v), 3) if v else None}))
    except Exception:  # noqa: BLE001  only a refinement: the risk check falls back to the settings
        pass


def _stop_cost() -> Dict[str, Any]:
    remote = ((_mirror_json("lab.json", 600) or {}).get("lab") or {}).get("live") or {}
    if remote.get("stop_cost_n"):      # a viewer machine: the trading machine's figure
        return {"stop_cost_pct": remote.get("stop_cost_pct"), "stop_cost_n": remote.get("stop_cost_n")}
    try:
        d = json.loads(_stop_cost_path().read_text())
        return {"stop_cost_pct": d.get("pct"), "stop_cost_n": d.get("n")} if d.get("pct") else {}
    except Exception:  # noqa: BLE001
        return {}


def analyze_wizard(V: Dict[str, float], live: Dict[str, Any]) -> Dict[str, Any]:
    """Score the wizard settings. MIRRORED in the lab card's JS evaluate() -- change both."""
    f: List[Dict[str, str]] = []
    add = lambda sev, area, title, detail, param="": f.append(_finding(sev, area, title, detail, param))  # noqa: E731
    r, lev, mpp, halt, cb = V["cap_risk"], V["lev"], V["mpp"], int(round(V["halt"])), abs(V["cb"])
    atr, t_sl, t_max = V["atr_pct"], V["t_sl"], V["t_max"]

    stop_typ = t_sl * atr                       # typical (narrowest) trend stop, % of price
    notional_full = r / stop_typ * 100          # position size for full risk, % of account
    margin_full = notional_full / lev
    margin_used = min(margin_full, mpp * 100)
    r_eff = margin_used * lev * stop_typ / 100  # risk per trade the margin cap actually allows
    fit = max(1, int(100 // max(margin_used, 1e-9)))
    n_eff = min(halt, fit)
    # what stopped trades have really cost lately, when that is less than the settings allow (a smaller position cap, say)
    obs, obs_n = live.get("stop_cost_pct"), live.get("stop_cost_n") or 0
    seen = isinstance(obs, (int, float)) and obs > 0 and obs_n >= STOP_COST_MIN and obs < r_eff
    r_day = float(obs) if seen else r_eff
    basis = f" Your last {obs_n} stopped trades cost ~{_fmt(obs, 1)}% each, less than the ~{_fmt(r_eff, 1)}% your settings allow, so that is the figure used." if seen else ""
    cluster = n_eff * r_day

    if cluster > 4 * cb:
        add("critical", "Risk", "One bad market day could cost a large share of the account",
            f"About {_fmt(cluster, 0)}% of the account. Up to {n_eff} positions can be open at ~{_fmt(r_day, 1)}% risk each. Crypto coins usually fall together, so they can all "
            f"stop out at once. That's over four times your {_fmt(-cb)}% circuit breaker -- and by the time it trips the losses are already in; it then closes every trade whose stop isn't past entry. "
            "Lower max open positions or max risk per trade." + basis, "halt")
    elif cluster > 2 * cb:
        add("warning", "Risk", "A bad market day could cost a lot before anything stops it",
            f"About {_fmt(cluster, 0)}%: {n_eff} positions x ~{_fmt(r_day, 1)}% if they all stop out together. The {_fmt(-cb)}% breaker would trip partway through, and close every trade whose stop isn't past entry." + basis, "halt")
    elif cluster > cb:
        add("info", "Risk", "A cluster of stop-outs will trip the circuit breaker",
            f"{n_eff} x ~{_fmt(r_day, 1)}% = {_fmt(cluster, 1)}%, beyond the {_fmt(-cb)}% breaker -- trading pauses after a correlated wipe-out. That's the safety net working." + basis, "halt")
    else:
        add("good", "Risk", "Worst-case day stays inside the circuit breaker",
            f"Even if all {n_eff} positions stop out you lose ~{_fmt(cluster, 1)}%, under the {_fmt(-cb)}% breaker." + basis)
    if fit < halt:
        add("info", "Risk", "Margin, not the position limit, caps how many positions fit",
            f"Each full-risk position on a {_fmt(stop_typ, 1)}% stop needs ~{_fmt(margin_used, 1)}% margin, so ~{fit} fit, below your limit of {halt}.", "mpp")
    if margin_full > mpp * 100 + 1e-9:
        add("info", "Risk", "Tight-stop trades get shrunk by the margin cap",
            f"On a {_fmt(stop_typ, 1)}% stop, {_fmt(r)}% risk needs {_fmt(margin_full, 1)}% margin at {_fmt(lev)}x, above the {_fmt(mpp * 100)}% cap, "
            f"so real risk is ~{_fmt(r_eff, 1)}% per trade, not {_fmt(r)}%. Safe direction, just smaller than intended.", "mpp")

    left10 = (1 - r_eff / 100) ** 10
    if left10 < 0.65:
        add("critical", "Risk", "Ten losses in a row would cost more than a third of the account",
            f"At ~{_fmt(r_eff, 1)}% per trade, 10 straight losses leave {_fmt(left10 * 100, 1)}%. Getting back from -35% needs +54%.", "cap_risk")
    elif left10 < 0.75:
        add("warning", "Risk", "Ten losses in a row would cost more than 25%",
            f"At ~{_fmt(r_eff, 1)}% per trade, 10 straight losses leave {_fmt(left10 * 100, 1)}%. Streaks of 8-10 happen even to winning systems.", "cap_risk")

    liq = 100 / lev * 0.9
    widest = t_max * atr
    if widest >= liq:
        add("critical", "Risk", "A wide stop can sit beyond the liquidation price",
            f"At {_fmt(lev)}x, liquidation is roughly {_fmt(liq, 1)}% away, but a {_fmt(t_max)}x ATR stop on a coin swinging {_fmt(atr)}% is "
            f"{_fmt(widest, 1)}% away -- you'd be liquidated before the stop fires.", "lev")
    elif widest > 0.6 * liq:
        add("warning", "Risk", "Wide stops are close to the liquidation price",
            f"At {_fmt(lev)}x, liquidation is roughly {_fmt(liq, 1)}% away; the widest normal stop is {_fmt(widest, 1)}%. A gap or wick could liquidate instead of stopping out.", "lev")
    if r > 5:
        add("warning", "Risk", "Max risk per trade is very high", f"{_fmt(r)}% per trade is aggressive for automated trading.", "cap_risk")
    if lev > 10:
        add("warning", "Risk", "High leverage ceiling", f"{_fmt(lev)}x leaves little room for slippage and wicks.", "lev")
    if mpp > 0.3:
        add("warning", "Risk", "One position can tie up a big slice of the account",
            f"Up to {_fmt(mpp * 100)}% margin in a single trade.", "mpp")
    if V["cb"] > -2:
        add("info", "Risk", "Circuit breaker trips very easily", f"At {_fmt(V['cb'])}% trading pauses after almost any losing day.", "cb")
    if V["cb"] < -15:
        add("warning", "Risk", "Circuit breaker is very loose", f"Trading continues until the day is down {_fmt(-V['cb'])}%.", "cb")

    if V["rr_feas"] < 1.5:
        add("warning", "Trades", "Accepts thin reward:risk",
            f"1:{_fmt(V['rr_feas'])} means a win barely covers a loss once fees and funding are counted.", "rr_feas")
    if V["frenzy"] < 0.75:
        add("warning", "Trades", "Market-order chases become common",
            f"At {_fmt(V['frenzy'])} Ataria jumps into more parabolic moves at market -- the riskiest entry type.", "frenzy")
    if V["chop_grey"] >= V["chop_hard"]:
        add("warning", "Trades", "Choppiness grey zone is at or above the hard block",
            f"Grey {_fmt(V['chop_grey'])} >= hard {_fmt(V['chop_hard'])}: the 'needs fresh structure' middle zone never applies.", "chop_grey")
    if V["chop_rng"] <= V["chop_trd"]:
        add("critical", "Trades", "Trending and ranging thresholds overlap",
            f"Ranging at >= {_fmt(V['chop_rng'])} and trending at <= {_fmt(V['chop_trd'])} means a market can be both -- regime detection becomes unreliable.", "chop_rng")
    if t_sl > t_max:
        add("critical", "Stops", "Minimum trend stop is wider than the maximum",
            f"Minimum {_fmt(t_sl)}x ATR > maximum {_fmt(t_max)}x ATR -- no stop can satisfy both.", "t_sl")
    if V["rng_buf"] >= t_sl:
        add("warning", "Stops", "Range stops are as wide as trend stops",
            f"Range trades should be tight; {_fmt(V['rng_buf'])}x ATR reaches the trend minimum of {_fmt(t_sl)}x.", "rng_buf")
    if V["touches"] < 2:
        add("warning", "Stops", "Ranges are traded after a single touch", "A wall tested once isn't a range yet -- expect fake-outs.", "touches")

    for p in WIZARD_PARAMS:
        val = V[p["id"]]
        if p["id"] == "halt":
            p = dict(p, hi=_halt_hi(p["hi"], cb, r_day, seen))
        if val < p["lo"] - 1e-9 or val > p["hi"] + 1e-9:
            sev = "warning" if p["group"] in ("Risk per trade", "How much at once") else "info"
            add(sev, p["group"], f"{p['title']} is outside the suggested range",
                f"{_fmt(val)} vs suggested {_fmt(p['lo'])}-{_fmt(p['hi'])}. " + (("Higher: " + p["raise"]) if val > p["hi"] else ("Lower: " + p["lower"])), p["id"])

    if live.get("account_ok"):
        if live.get("unprotected"):
            add("critical", "Live account", "Open positions without a stop-loss",
                ", ".join(live["unprotected"]) + " have no reduce-only stop on Hyperliquid right now.")
        if live.get("slots_used", 0) > halt:
            add("warning", "Live account", "Already over the position limit",
                f"{live['slots_used']} positions/pending entries vs a limit of {halt}.")
        if live.get("open_risk_pct", 0) > cb:
            add("warning", "Live account", "Open risk right now exceeds the circuit breaker",
                f"If every current stop is hit you lose {_fmt(live['open_risk_pct'])}%.")

    f.sort(key=lambda x: SEV_ORDER[x["sev"]])
    crit, warn, score, grade = grade_findings(f)
    return {"findings": f, "crit": crit, "warn": warn, "score": score, "grade": grade, "values": V,
            "metrics": {"risk_per_trade_pct": r_eff, "risk_seen_pct": r_day,
                        "max_positions_suggested": _halt_hi(PARAM_BY_ID["halt"]["hi"], cb, r_day, seen), "max_risk_setting_pct": r, "positions_at_once": n_eff,
                        "positions_margin_fits": fit, "worst_day_loss_pct": cluster, "circuit_breaker_pct": -cb,
                        "loss_after_10_losses_pct": 100 - left10 * 100, "breakeven_win_rate_pct": 100 / (1 + V["rr_feas"]),
                        "typical_stop_pct": stop_typ, "position_size_pct": min(notional_full, mpp * 100 * lev),
                        "liquidation_distance_pct": liq, "widest_stop_pct": widest}}


def grade_findings(f: List[Dict[str, str]]) -> Tuple[int, int, int, str]:
    crit = sum(1 for x in f if x["sev"] == "critical")
    warn = sum(1 for x in f if x["sev"] == "warning")
    score = max(0, 100 - 15 * crit - 5 * warn)
    grade = "Too risky as set" if crit else ("Needs tuning" if warn > 2 else ("Solid, minor tweaks" if warn else "Coherent"))
    return crit, warn, score, grade


def _steps(v: float, step: float, down: bool = True) -> float:
    import math
    q = v / step
    return round((math.floor(q + 1e-9) if down else math.ceil(q - 1e-9)) * step, 6)


def recommend(V: Dict[str, float], live: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Smallest set of setting changes that clears the serious issues and risk warnings.
    MIRRORED in the lab card's JS recommend() -- change both."""
    live = live or {}
    eq = live.get("equity") if live.get("account_ok") else None
    W = dict(V)
    recs: List[Dict[str, Any]] = []
    m0 = analyze_wizard(V, live)["metrics"]

    def money(pct):
        return f" (${pct / 100 * eq:,.0f})" if eq else ""

    def push(pid, to, why, effect_fn):
        frm = W[pid]
        p = PARAM_BY_ID[pid]
        to = min(p["max"], max(p["min"], round(to, 6)))
        if abs(to - frm) < 1e-9:
            return
        before = analyze_wizard(W, live)["metrics"]
        W[pid] = to
        after = analyze_wizard(W, live)["metrics"]
        recs.append({"id": pid, "setting": p["title"], "where": p.get("where", ""), "key": p.get("key", pid),
                     "from": frm, "to": to, "why": why, "effect": effect_fn(frm, to, before, after)})

    # 1. contradictions
    if W["t_sl"] > W["t_max"]:
        push("t_max", W["t_sl"] + 1, "Minimum trend stop is wider than the maximum",
             lambda f, t, b, a: f"Gives trend stops a valid range again ({_fmt(W['t_sl'])}x to {_fmt(t)}x ATR), so setups aren't rejected for an impossible stop.")
    if W["chop_rng"] <= W["chop_trd"]:
        push("chop_trd", max(10, W["chop_rng"] - 12), "Trending and ranging thresholds overlap",
             lambda f, t, b, a: "A market can no longer count as trending and ranging at once, so Ataria picks the right playbook (follow the trend vs fade the range edges).")
    if W["chop_grey"] >= W["chop_hard"]:
        push("chop_grey", W["chop_hard"] - 10, "Choppiness grey zone is at or above the hard block",
             lambda f, t, b, a: f"Restores the middle zone: between {_fmt(t)} and {_fmt(W['chop_hard'])} choppiness a setup needs fresh structure before it's traded.")

    # 2. leverage vs liquidation
    widest = W["t_max"] * W["atr_pct"]
    lev_safe = max(1.0, _steps(54 / widest, 1)) if widest > 0 else W["lev"]
    lev_target = min(lev_safe, PARAM_BY_ID["lev"]["hi"]) if W["lev"] > PARAM_BY_ID["lev"]["hi"] else lev_safe
    if W["lev"] > lev_target:
        push("lev", lev_target, "Wide stops sit too close to (or beyond) the liquidation price",
             lambda f, t, b, a: f"Liquidation moves from ~{_fmt(b['liquidation_distance_pct'], 1)}% to ~{_fmt(a['liquidation_distance_pct'], 1)}% away, "
                                f"safely beyond your widest normal stop ({_fmt(a['widest_stop_pct'], 1)}%) -- stops fire before liquidation can. "
                                "Large positions need more margin, so a few may be trimmed by the margin cap.")

    # 3. risk per trade: 10 straight losses should cost no more than ~20%
    r_target = _steps((1 - 0.8 ** 0.1) * 100, 0.5)
    if analyze_wizard(W, live)["metrics"]["risk_per_trade_pct"] > 100 - 0.75 ** 0.1 * 100 - 1e-9 or W["cap_risk"] > PARAM_BY_ID["cap_risk"]["hi"]:
        to = min(W["cap_risk"], max(r_target, 0.5), PARAM_BY_ID["cap_risk"]["hi"])
        push("cap_risk", to, "Each losing trade costs too much for a long losing streak",
             lambda f, t, b, a: f"A stopped trade costs ~{_fmt(a['risk_per_trade_pct'], 1)}%{money(a['risk_per_trade_pct'])} instead of ~{_fmt(b['risk_per_trade_pct'], 1)}%{money(b['risk_per_trade_pct'])}. "
                                f"Winners shrink by the same proportion, so profits grow about {_fmt(a['risk_per_trade_pct'] / b['risk_per_trade_pct'] * 100, 0)}% as fast, "
                                f"but 10 losses in a row cost {_fmt(a['loss_after_10_losses_pct'], 0)}% instead of {_fmt(b['loss_after_10_losses_pct'], 0)}%.")

    # 4. positions at once: a bad day should stay within ~2x the circuit breaker
    cb = abs(W["cb"])
    mm = analyze_wizard(W, live)["metrics"]
    if mm["worst_day_loss_pct"] > 2 * cb + 1e-9:
        n = max(2, int((2 * cb) / max(mm["risk_seen_pct"], 1e-9) + 1e-9))
        if n < W["halt"]:
            push("halt", n, "One bad market day could hit too many positions at once",
                 lambda f, t, b, a: f"At most {_fmt(t)} trades open together instead of {_fmt(b['positions_at_once'])}. When they're all open, new setups wait until one closes, "
                                    f"so you'll catch fewer moves in strong markets -- but a market-wide drop costs ~{_fmt(a['worst_day_loss_pct'], 0)}%{money(a['worst_day_loss_pct'])} "
                                    f"instead of ~{_fmt(b['worst_day_loss_pct'], 0)}%{money(b['worst_day_loss_pct'])}.")

    # 5. smaller fixes
    simple = [
        ("rng_buf", W["rng_buf"] >= W["t_sl"], 0.25, "Range stops are as wide as trend stops"),
        ("touches", W["touches"] < 2, 2, "Ranges are traded after a single touch"),
        ("frenzy", W["frenzy"] < 0.75, 0.85, "Market-order chases become common"),
        ("rr_feas", W["rr_feas"] < 1.5, 1.8, "Accepts thin reward:risk"),
        ("mpp", W["mpp"] > 0.3, 0.15, "One position can tie up a big slice of the account"),
        ("cb", W["cb"] < -15, -8, "Circuit breaker is very loose"),
    ]
    for pid, cond, to, why in simple:
        if cond:
            push(pid, to, why, lambda f, t, b, a, pid=pid: PARAM_BY_ID[pid]["raise" if t > f else "lower"])
    for pid in ("cap_risk", "lev", "mpp", "halt", "cb"):
        p = PARAM_BY_ID[pid]
        if pid == "halt":
            p = dict(p, hi=analyze_wizard(W, live)["metrics"]["max_positions_suggested"])
        if W[pid] > p["hi"] + 1e-9 and not any(r["id"] == pid for r in recs):
            push(pid, p["hi"], f"{p['title']} is above the suggested range", lambda f, t, b, a, pid=pid: PARAM_BY_ID[pid]["lower"])
        elif W[pid] < p["lo"] - 1e-9 and not any(r["id"] == pid for r in recs):
            push(pid, p["lo"], f"{p['title']} is below the suggested range", lambda f, t, b, a, pid=pid: PARAM_BY_ID[pid]["raise"])

    A0, A1 = analyze_wizard(V, live), analyze_wizard(W, live)
    m1 = A1["metrics"]
    summary = ""
    if recs:
        summary = (f"Up to {_fmt(m1['positions_at_once'])} trades at ~{_fmt(m1['risk_per_trade_pct'], 1)}% each instead of "
                   f"{_fmt(m0['positions_at_once'])} at ~{_fmt(m0['risk_per_trade_pct'], 1)}%. Expect fewer and smaller bets, so slower growth in good "
                   f"periods; in a market-wide drop you'd lose ~{_fmt(m1['worst_day_loss_pct'], 0)}% instead of ~{_fmt(m0['worst_day_loss_pct'], 0)}%.")
    return {"recommendations": recs, "values_after": W, "summary": summary,
            "before": {"grade": A0["grade"], "score": A0["score"], **{k: m0[k] for k in ("risk_per_trade_pct", "positions_at_once", "worst_day_loss_pct", "loss_after_10_losses_pct")}},
            "after": {"grade": A1["grade"], "score": A1["score"], **{k: m1[k] for k in ("risk_per_trade_pct", "positions_at_once", "worst_day_loss_pct", "loss_after_10_losses_pct")}}}


def map_changes(changes: Dict[str, Any]) -> Tuple[Dict[str, float], List[str]]:
    """Accept lab ids (cap_risk), full paths or bare wizard keys (risk_limits.max_leverage)."""
    out, unknown = {}, []
    for k, v in changes.items():
        n = _num(v)
        pid = None
        for p in WIZARD_PARAMS + LAB_ONLY:
            key = p.get("key", "\0")
            if (k == p["id"] or k == key or (p.get("prefix") and k == f"{p['prefix']}.{key}")
                    or k.endswith("." + key) or k == key.split(".")[-1]):
                pid = p["id"]
                break
        if pid and n is not None:
            out[pid] = n
        else:
            unknown.append(k)
    return out, unknown


METRIC_LABELS = [
    ("risk_per_trade_pct", "Risk per trade (%)", True),
    ("positions_at_once", "Positions at once", True),
    ("worst_day_loss_pct", "Worst day, all stop out (%)", True),
    ("loss_after_10_losses_pct", "Drawdown after 10 losses (%)", True),
    ("breakeven_win_rate_pct", "Win rate needed to break even (%)", True),
    ("liquidation_distance_pct", "Liquidation distance (%)", False),
]


def what_if(base: Dict[str, float], changes: Dict[str, float], live: Dict[str, Any]) -> Dict[str, Any]:
    A = analyze_wizard(base, live)
    B = analyze_wizard({**base, **changes}, live)
    key = lambda x: (x["sev"], x["title"])  # noqa: E731
    ak, bk = {key(x) for x in A["findings"]}, {key(x) for x in B["findings"]}
    new_c = [x for x in B["findings"] if x["sev"] == "critical" and key(x) not in ak]
    new_w = [x for x in B["findings"] if x["sev"] == "warning" and key(x) not in ak]
    fix_c = [x for x in A["findings"] if x["sev"] == "critical" and key(x) not in bk]
    fix_w = [x for x in A["findings"] if x["sev"] == "warning" and key(x) not in bk
             and not (x["param"] and any(c["param"] == x["param"] for c in new_c))]
    ma, mb = A["metrics"], B["metrics"]
    risk_up = sum(1 for k, _, worse_up in METRIC_LABELS[:4] if (mb[k] > ma[k] + 1e-9))
    risk_dn = sum(1 for k, _, worse_up in METRIC_LABELS[:4] if (mb[k] < ma[k] - 1e-9))
    if new_c:
        verdict, reason = "Risky -- this breaks something", "It creates a problem your current settings don't have."
    elif fix_c:
        verdict, reason = "Good change -- it fixes a problem", "It removes a serious issue" + (" (a smaller warning remains)." if new_w else " without adding new ones.")
    elif len(new_w) > len(fix_w):
        verdict, reason = "Riskier -- think twice", "It's allowed, but adds new warnings."
    elif len(fix_w) > len(new_w):
        verdict, reason = "Good change -- fewer risks", "It clears warnings without adding new ones."
    elif risk_up > risk_dn:
        verdict, reason = "More aggressive, still within limits", "More money at risk, but nothing breaks."
    elif risk_dn > risk_up:
        verdict, reason = "More conservative", "Less money at risk per trade or per bad day."
    else:
        verdict, reason = "Neutral -- a style choice", "It changes which trades qualify more than how much is at risk."
    rows = [{"setting": PARAM_BY_ID[k]["title"], "where": PARAM_BY_ID[k].get("where", ""), "from": base[k], "to": v,
             "effect": PARAM_BY_ID[k]["raise"] if v > base[k] else PARAM_BY_ID[k]["lower"]} for k, v in changes.items()]
    return {"verdict": verdict, "reason": reason, "changes": rows,
            "metric_changes": {lbl: f"{_fmt(ma[k], 1)} -> {_fmt(mb[k], 1)}" for k, lbl, _ in METRIC_LABELS if abs(ma[k] - mb[k]) > 1e-9},
            "new_issues": [x["title"] for x in new_c + new_w], "resolved_issues": [x["title"] for x in fix_c + fix_w],
            "grade_after": B["grade"]}


def history_summary(h: Dict[str, Any], V: Dict[str, float]) -> Dict[str, Any]:
    if not h.get("ok"):
        return {"error": h.get("error")}
    s = h["stats"]
    out: Dict[str, Any] = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in s.items()}
    notes = []
    rr, cap = V.get("rr_feas"), V.get("cap_risk")
    if s["trades"] == 0:
        notes.append("No closed perp trades in this period.")
    else:
        if rr and s["win_rate_pct"] is not None:
            need = 100 / (1 + rr)
            notes.append(f"Win rate {s['win_rate_pct']:.0f}% vs {need:.0f}% needed to break even at your minimum reward:risk of 1:{_fmt(rr)}.")
        if s["payoff_ratio"] is not None and rr:
            notes.append(f"Average win is {s['payoff_ratio']:.2f}x the average loss vs the 1:{_fmt(rr)} your settings aim for"
                         + (" -- winners are being cut short or losers run past their stops." if s["payoff_ratio"] < rr * 0.75 else "."))
        if cap and s["worst_loss_pct_equity"] is not None and -s["worst_loss_pct_equity"] > cap * 1.25:
            notes.append(f"Worst single loss was {-s['worst_loss_pct_equity']:.1f}% of the account, above your {_fmt(cap)}% max risk -- a stop slipped or was missing.")
        if s.get("liquidated"):
            notes.append(f"{s['liquidated']} trade(s) were liquidated -- the stop didn't protect them.")
        if s["trades"] < 30:
            notes.append(f"Only {s['trades']} trades -- too few to judge; treat these as early signals.")
    if h.get("fill_cap_hit"):
        notes.append("Hyperliquid only returns your most recent 10,000 fills, so older history is missing.")
    out["notes"] = notes
    out["open_positions"] = len(h.get("open_positions", []))
    return out


def settings_timeline(limit: int = 25) -> List[Dict[str, Any]]:
    """Every settings change the lab has recorded, newest first: when, and what moved from what to what.
    The journal keeps a full snapshot per version; only the differences are returned here."""
    try:
        j = json.loads(_journal_path().read_text())
    except Exception:  # noqa: BLE001
        return []
    hist = j.get("settings_history") or []
    out: List[Dict[str, Any]] = []
    for h in hist:
        ch = [{"where": c.get("where"), "name": c.get("name"),
               "from": c.get("from"), "to": c.get("to")} for c in (h.get("changes") or [])]
        out.append({"at": h.get("at"), "changes": ch, "first": not ch and h is hist[0]})
    return list(reversed(out))[:limit]


def paper_r_by_scan(min_n: int = 20) -> Dict[str, Any]:
    """Finished pretend-position results in R, grouped by the scan they came from, for the Risk lab's replay.
    Grouping matters: coins from one scan tend to win or lose together, so resampling whole scans keeps that
    clustering instead of pretending each trade is independent."""
    try:
        items = list((_load_paper().get("items") or {}).values())
    except Exception:  # noqa: BLE001
        return {"scans": [], "n": 0}
    thr = PAPER_MIN_INTEREST   # the lab's own interest cutoff; NOT the plan's score_threshold (see below)

    def grab(floor: float) -> Dict[int, List[float]]:
        by: Dict[int, List[float]] = {}
        for it in items:
            if (it.get("interest") or 0) < floor:
                continue
            r = _paper_result_r(it)
            if r is not None:
                by.setdefault(int(it.get("t0") or 0), []).append(round(float(r), 3))
        return by
    by, basis = grab(thr), f"coins scoring {thr:g} or more"
    if sum(len(v) for v in by.values()) < min_n:          # too thin to describe a distribution: widen
        wider = grab(PAPER_TRACK_MIN)
        if sum(len(v) for v in wider.values()) > sum(len(v) for v in by.values()):
            by, basis = wider, "every coin the screener gave a direction"
    scans = [v for _, v in sorted(by.items())]
    return {"scans": scans, "n": sum(len(v) for v in scans), "basis": basis, "min_n": min_n}


def build_lab_data(include_live: bool, with_history: bool = False) -> Dict[str, Any]:
    resolver = AliasResolver()
    V, src = resolve_wizard(resolver)
    live: Dict[str, Any] = {}
    addr = _cfg_get("apis.cryptoexchanges.hyperliquid.wallet_address")
    if include_live:
        live = fetch_hyperliquid(addr)
    params = []
    for p in WIZARD_PARAMS + LAB_ONLY:
        d = {k: v for k, v in p.items() if k != "prefix"}
        d.update(value=V[p["id"]], source=src[p["id"]],
                 path=f"{p['prefix']}.{p['key']}" if p.get("prefix") else None)
        params.append(d)
    # every other Ataria wizard setting, read-only, for the Settings tab
    other = []
    # The settings the lab scores are shown in their own table above, but they are also the ones most worth
    # searching for, so they belong in this list too -- marked, not omitted.
    scored = {(p["prefix"], p["key"]) for p in WIZARD_PARAMS}
    for prefix, props in list(resolver.docs.items()) + [(k, {kk: None for kk in v}) for k, v in WIZARD_SHARED.items()]:
        for key in props:
            if any(o["path"] == f"{prefix}.{key}" for o in other):
                continue
            r = resolver.resolve(prefix, key)
            row = {"path": f"{prefix}.{key}", "section": prefix.rsplit(".", 1)[-1], "key": key,
                   "value": r["value"], "source": r["source"], "summary": r.get("summary", "")[:140],
                   "origin": "Ataria"}
            if (prefix, key) in scored:
                row["scored"] = True
            other.append(row)
    # The plan and the guardian hold settings too. They are shown in their own panels above, but a value
    # you half-remember is easier to find by searching than by knowing which of the three files it lives in,
    # so every one of them goes into the same list with a badge saying where it is written.
    try:
        plan = plan_settings(V)
    except Exception as e:  # noqa: BLE001  never break the lab over the plan view
        plan = {"found": False, "note": f"Could not read the trading plan: {e}"}
    if plan.get("found"):
        pname = plan.get("name") or "trading plan"
        where = plan.get("values_from") or f"{pname}.yaml"   # 0.4.6+ keeps your values in a companion .inc
        for v in plan.get("variables") or []:
            other.append({"path": f"plan.{v['name']}", "section": "trading plan", "key": v["name"],
                          "value": v.get("value"), "source": f"your plan ({where})",
                          "summary": (v.get("meaning") or "")[:140], "origin": "your plan"})
    other += _undocumented_lab_settings(other)
    _resolve_setting_refs(other)
    documented = {o["path"] for o in other} | {f"{p['prefix']}.{p['key']}" for p in WIZARD_PARAMS if p.get("prefix")}
    other += _config_extras(documented)
    other += _guardian_rows()
    lab = {"generated": datetime.now().strftime("%Y-%m-%d %H:%M"), "mode": "wizard", "params": params,
           "other_settings": sorted(other, key=lambda o: o["path"]), "live": live, "plan": plan}
    try:
        lab["r_scans"] = paper_r_by_scan()
    except Exception as e:  # noqa: BLE001
        logger.warning("trading lab: result history for the risk lab failed: %s", e)
    try:
        lab["settings_history"] = settings_timeline()
    except Exception as e:  # noqa: BLE001
        logger.warning("trading lab: settings history failed: %s", e)
    if with_history:
        lab["history"] = fetch_trade_history(addr, None)
    return lab


def lab_template_path() -> Optional[Path]:
    us = _cfg_get("user_skills.directory")
    candidates = []
    if us:
        candidates.append(Path(us).expanduser() / "_components" / "CryptoTradinglab" / "index.html")
    candidates.append(Path(__file__).resolve().parent.parent / "_components" / "CryptoTradinglab" / "index.html")
    return next((c for c in candidates if c.is_file()), None)


def write_lab(lab: Dict[str, Any], out_path: Optional[Path] = None, view: str = "lab") -> Optional[Path]:
    tpl = lab_template_path()
    if not tpl:
        return None
    lab = {**lab, "view": view}
    payload = json.dumps(lab, default=str).replace("</", "<\\/")
    page = tpl.read_text(encoding="utf-8").replace(
        '<script id="lab-data" type="application/json">null</script>',
        f'<script id="lab-data" type="application/json">{payload}</script>', 1)
    if out_path is None:
        d = get_data_dir() / OUTPUT_SUBDIR
        d.mkdir(parents=True, exist_ok=True)
        out_path = d / "trading_lab.html"
    out_path.write_text(page, encoding="utf-8")
    return out_path




# ---------------------------------------------------------------------------
# System status (scheduler service, guardian schedule, auto-trading plans)
# Read-only, local machine only: /proc, the Ainara config folder, Bureau on
# 127.0.0.1 and the Bureau forensic reports. Meant for the 24/7 mini PC.
# ---------------------------------------------------------------------------
SERVICE_UNIT = "ainara-scheduler.service"
IS_WIN = sys.platform.startswith("win")
WIN_TASK = "Ainara Scheduler"          # Task Scheduler name used by extras/windows/install-scheduler-task.ps1
WIN_NOTIFY_TASK = "Ainara Trade Notifier"


def _win_run(args: List[str], timeout: float = 8.0) -> Tuple[int, str]:
    import subprocess
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode, r.stdout
    except Exception as e:  # noqa: BLE001
        return 1, str(e)


def _proc_list_win() -> List[Dict[str, Any]]:
    """Python processes with their command lines, via PowerShell/CIM (Windows only)."""
    ps = ("Get-CimInstance Win32_Process -Filter \"Name LIKE 'python%' OR Name LIKE 'polaris%'\" | "
          "ForEach-Object { [pscustomobject]@{pid=$_.ProcessId; cmd=$_.CommandLine; "
          "started=[int64](($_.CreationDate.ToUniversalTime() - [datetime]'1970-01-01').TotalSeconds)} } | ConvertTo-Json -Compress")
    code, outp = _win_run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=12)
    if code != 0 or not outp.strip():
        return []
    try:
        data = json.loads(outp)
    except Exception:
        return []
    if isinstance(data, dict):
        data = [data]
    out = []
    import shlex
    for d in data:
        cmd = d.get("cmd") or ""
        if not cmd:
            continue
        try:
            argv = shlex.split(cmd, posix=False)
        except ValueError:
            argv = cmd.split()
        argv = [a.strip('"') for a in argv]
        out.append({"pid": d.get("pid"), "cmd": cmd, "argv": argv, "started": d.get("started")})
    return out


def _win_task(name: str) -> Dict[str, Any]:
    code, outp = _win_run(["schtasks", "/Query", "/TN", name, "/FO", "LIST"])
    if code != 0:
        return {"installed": False, "enabled": False}
    status = re.search(r"Status:\s*(.+)", outp)
    return {"installed": True, "enabled": "disabled" not in (status.group(1).lower() if status else "")}
GUARDIAN_SKILL = "user_crypto_mytradingaccount"
TRADING_HINTS = ("entry_analyst", "tradingorders", "screener", "place_order", "open_position")


def _is_config_dir(d: Path) -> bool:
    try:
        return (d / "ainara.yaml").is_file() or (d / "bureau").is_dir() or (d / "Bureau").is_dir()
    except Exception:  # noqa: BLE001
        return False


def _config_candidates() -> List[Path]:
    """Where Ainara might keep its configuration, most likely first.

    Windows keeps it under %USERPROFILE%\\Saved Games\\Ainara, with Config and Bureau side by side;
    Linux keeps it in ~/.config/ainara with bureau inside it. Guessing one layout is how the lab came to
    report autotrading as off on Windows, so it looks for a directory that actually holds a config."""
    home, out = Path.home(), []  # type: Tuple[Path, List[Path]]
    try:
        d = Path(get_data_dir())
        out += [d.parent / "Config", d / "Config"]
    except Exception:  # noqa: BLE001
        pass
    win, nix = home / "Saved Games" / "Ainara" / "Config", home / ".config" / "ainara"
    out += [win, nix] if os.name == "nt" else [nix, win]
    seen, uniq = set(), []
    for c in out:
        k = str(c)
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    return uniq


def _config_dir() -> Path:
    for attr in ("config_path", "config_file", "_config_path"):
        p = getattr(_cfg, attr, None) if _cfg is not None else None
        if p:
            try:
                return Path(p).expanduser().parent
            except Exception:
                pass
    env = os.environ.get("AINARA_CONFIG_DIR")
    if env:
        return Path(env).expanduser()
    cands = _config_candidates()
    for c in cands:
        if _is_config_dir(c):
            return c
    if os.name == "nt":
        return Path.home() / "Saved Games" / "Ainara" / "Config"
    return Path.home() / ".config" / "ainara"


def _bureau_dir() -> Path:
    """The plans folder: inside the config directory on Linux, beside it on Windows.

    A folder holding plan files wins over one that merely exists, because an empty `bureau` left behind by
    an older install would otherwise hide the real one."""
    cfg = _config_dir()
    cands = (cfg / "bureau", cfg.parent / "Bureau", cfg.parent / "bureau")
    here = []
    for c in cands:
        try:
            if c.is_dir():
                here.append(c)
                if any(c.glob("*.yaml")):
                    return c
        except Exception:  # noqa: BLE001
            continue
    return here[0] if here else cfg / "bureau"


def _reports_dir() -> Path:
    base = _cfg_get("logging.directory")
    if not base and _cfg is not None:
        try:
            base = _cfg.get_default_log_dir()
        except Exception:
            base = None
    if base:
        return Path(base).expanduser() / "bureau" / "reports"
    for c in (Path.home() / ".local" / "share" / "ainara" / "logs", _config_dir().parent / "Logs",
              _config_dir().parent / "logs"):
        if (c / "bureau" / "reports").is_dir():
            return c / "bureau" / "reports"
    return (Path.home() / ".local" / "share" / "ainara" / "logs") / "bureau" / "reports"

_LOG_TS = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)")


def _live_run(plan: str, steps_total: int, started_iso: Optional[str]) -> Dict[str, Any]:
    """Progress of a plan that Bureau says is running, from the tail of bureau.log (read-only)."""
    out: Dict[str, Any] = {"started": started_iso, "steps_total": steps_total, "done": [], "running": [],
                           "skipped": [], "run_id": None}
    try:
        if started_iso:
            out["elapsed_min"] = round((datetime.now(timezone.utc) - datetime.fromisoformat(started_iso)).total_seconds() / 60, 1)
    except Exception:
        pass
    log = _reports_dir().parent.parent / "bureau.log"
    try:
        with open(log, "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 400_000))
            lines = fh.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return out
    tag = f"[conductor:{plan}:"
    start = None
    for i in range(len(lines) - 1, -1, -1):
        if tag in lines[i] and "Plan execution started" in lines[i]:
            start = i
            break
    if start is None:
        return out
    m = re.search(re.escape(tag) + r"([0-9a-f]+)\]", lines[start])
    run_id = m.group(1) if m else None
    out["run_id"] = run_id
    prefix = f"{tag}{run_id}]"
    launched: Dict[str, Optional[str]] = {}
    for ln in lines[start:]:
        if prefix not in ln:
            continue
        ts = _LOG_TS.match(ln)
        m = re.search(r"Launched (\w+) step '([^']+)'", ln)
        if m:
            launched[m.group(2)] = ts.group(1) if ts else None
            continue
        m = re.search(r"Step '([^']+)' completed", ln)
        if m:
            out["done"].append(m.group(1))
            launched.pop(m.group(1), None)
            continue
        m = re.search(r"Step '([^']+)' skipped", ln)
        if m:
            out["skipped"].append(m.group(1))
    out["running"] = [{"step": k, "since": v} for k, v in launched.items()]
    if "screener" in launched:
        try:
            out["detail"] = _screener_detail(launched.get("screener"))
        except Exception:
            pass
    return out


def _screener_detail(since: Optional[str]) -> Optional[Dict[str, Any]]:
    """What the screener is doing right now, from the tail of orakle.log (read-only): universe size, coins dropped,
    how many passed the pre-filter, and which coin it is analysing (k of n)."""
    log = _reports_dir().parent.parent / "orakle.log"
    try:
        with open(log, "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 700_000))
            lines = fh.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    start = None
    for i in range(len(lines) - 1, -1, -1):
        if "ATARIA/SCREENER: Starting screening for top" in lines[i]:
            ts = _LOG_TS.match(lines[i])
            if since and ts and ts.group(1) < since[:19]:
                return None
            start = i
            break
    if start is None:
        return None
    d: Dict[str, Any] = {"phase": "loading", "universe": None, "excluded": None, "prefilter": None, "total": None,
                         "analysed": 0, "coin": None}
    seen: List[str] = []
    for ln in lines[start:]:
        m = re.search(r"Starting screening for top (\d+) coins", ln)
        if m:
            d["universe"] = int(m.group(1))
        m = re.search(r"(-?\d+) coins excluded", ln)
        if m:
            d["excluded"] = abs(int(m.group(1)))
        m = re.search(r"(\d+) coins passed pre-filter \(from (\d+)\)", ln)
        if m:
            d["prefilter"], d["universe"] = int(m.group(1)), int(m.group(2))
        m = re.search(r"Top (\d+) candidates selected", ln)
        if m:
            d["total"] = int(m.group(1))
        m = re.search(r"Running analysis for ([a-z0-9._-]+?)-(?:usdc|usdt|usd)\b", ln, re.I)
        if m and m.group(1).upper() not in seen:
            seen.append(m.group(1).upper())
    d["analysed"] = len(seen)
    d["coin"] = seen[-1] if seen else None
    if d["total"] is None and d["prefilter"] is not None:
        d["total"] = d["prefilter"]
    d["phase"] = "loading" if d["prefilter"] is None else ("analysing" if d["total"] and d["analysed"] < d["total"] else "finishing")
    return d



def _proc_list() -> List[Dict[str, Any]]:
    """[{pid, cmd, started (epoch)}] for this user's processes, from /proc."""
    if IS_WIN:
        return _proc_list_win()
    out: List[Dict[str, Any]] = []
    proc = Path("/proc")
    if not proc.is_dir():
        return out
    try:
        btime = next(float(l.split()[1]) for l in open("/proc/stat") if l.startswith("btime"))
        import os
        hz = os.sysconf("SC_CLK_TCK")
    except Exception:
        btime, hz = None, 100
    for d in proc.iterdir():
        if not d.name.isdigit():
            continue
        try:
            raw = (d / "cmdline").read_bytes()
            argv = [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
            if not argv:
                continue
            cmd = " ".join(argv)
            started = None
            if btime is not None:
                stat = (d / "stat").read_text()
                ticks = float(stat[stat.rfind(")") + 2:].split()[19])
                started = btime + ticks / hz
            out.append({"pid": int(d.name), "cmd": cmd, "argv": argv, "started": started})
        except Exception:
            continue
    return out


def _iso(ts: Optional[float]) -> Optional[str]:
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds") if ts else None


def _human_cron(expr: str) -> str:
    p = (expr or "").split()
    if len(p) != 5:
        return expr or "?"
    m, h, dom, mon, dow = p
    rest_any = dom == "*" and mon == "*" and dow == "*"
    if rest_any and h == "*" and m.startswith("*/"):
        return f"every {m[2:]} min"
    if rest_any and h == "*" and m == "*":
        return "every minute"
    if rest_any and h == "*" and m.isdigit():
        return f"hourly at :{int(m):02d}"
    if rest_any and h.startswith("*/") and m.isdigit():
        return f"every {h[2:]} h at :{int(m):02d}"
    if rest_any and m.isdigit() and "," in h:
        return f"{len(h.split(','))}x a day at :{int(m):02d}"
    if rest_any and m.isdigit() and h.isdigit():
        return f"daily at {int(h):02d}:{int(m):02d}"
    return expr


def _cron_field(spec: str, lo: int, hi: int) -> set:
    vals: set = set()
    for part in spec.split(","):
        step = 1
        if "/" in part:
            part, s = part.split("/", 1)
            step = int(s)
        if part in ("*", ""):
            a, b = lo, hi
        elif "-" in part:
            a, b = (int(x) for x in part.split("-", 1))
        else:
            a = int(part)
            b = hi if step > 1 else a
        vals.update(range(a, b + 1, step))
    return vals


def _next_fire(expr: str) -> Optional[datetime]:
    """Next run as scheduler.py would schedule it (APScheduler CronTrigger, local time)."""
    parts = (expr or "").split()
    if len(parts) != 5:
        return None
    try:
        from apscheduler.triggers.cron import CronTrigger

        trig = CronTrigger(minute=parts[0], hour=parts[1], day=parts[2], month=parts[3], day_of_week=parts[4])
        nxt = trig.get_next_fire_time(None, datetime.now(trig.timezone))
        return nxt.astimezone() if nxt else None
    except Exception:
        pass
    try:  # Fallback (numeric day_of_week uses APScheduler's mon=0, like scheduler.py)
        from datetime import timedelta

        mins, hrs = _cron_field(parts[0], 0, 59), _cron_field(parts[1], 0, 23)
        doms, mons = _cron_field(parts[2], 1, 31), _cron_field(parts[3], 1, 12)
        dows = _cron_field(parts[4], 0, 6)
        t = datetime.now().astimezone().replace(second=0, microsecond=0) + timedelta(minutes=1)
        for _ in range(60 * 24 * 40):
            if t.minute in mins and t.hour in hrs and t.day in doms and t.month in mons and t.weekday() in dows:
                return t
            t += timedelta(minutes=1)
    except Exception:
        return None
    return None


def _cron_interval_min(expr: str) -> Optional[float]:
    """Typical gap between runs, in minutes (for 'overdue' checks)."""
    p = (expr or "").split()
    if len(p) != 5:
        return None
    try:
        mins, hrs = sorted(_cron_field(p[0], 0, 59)), sorted(_cron_field(p[1], 0, 23))
        if len(hrs) == 24:
            return 60.0 / len(mins) if mins else None
        gaps = [((hrs[(i + 1) % len(hrs)] - hrs[i]) % 24 or 24) for i in range(len(hrs))]
        return max(gaps) * 60.0
    except Exception:
        return None


def _http_json(url: str, timeout: float = 2.5) -> Tuple[Optional[Any], Optional[str]]:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8")), None
    except Exception as e:  # noqa: BLE001
        return None, str(getattr(e, "reason", e))


def _http_post(url: str, body: Optional[Dict[str, Any]] = None, timeout: float = 8.0) -> Tuple[Optional[int], Any]:
    """POST JSON to a local service; returns (http_status, parsed_body_or_error_text)."""
    req = urllib.request.Request(url, data=json.dumps(body or {}).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8") or "{}")
        except Exception:  # noqa: BLE001
            return e.code, {"error": str(e)}
    except Exception as e:  # noqa: BLE001
        return None, {"error": str(getattr(e, "reason", e))}


BUREAU = "http://127.0.0.1:8010"


def panel_run_guardian() -> Dict[str, Any]:
    """Start the stop-loss guardian plan now (same call the scheduler makes). Skipped if a trading scan is running."""
    st = system_status()
    names = (st.get("guardian") or {}).get("plans") or []
    plan = next((p for p in st.get("plans") or [] if p.get("name") in names), None) \
        or next((p for p in st.get("plans") or [] if p.get("kind") == "guardian"), None)
    if not plan:
        return {"success": False, "error": "No guardian plan found in ~/.config/ainara/bureau."}
    if not (st.get("bureau") or {}).get("up"):
        return {"success": False, "error": "Bureau isn't answering, so nothing can be run. Is the scheduler service running?"}
    target = plan.get("plan") or plan["name"]
    avoid = plan.get("avoid_if") or [p.get("plan") or p["name"] for p in st.get("plans") or [] if p.get("kind") == "trading"]
    code, body = _http_post(f"{BUREAU}/v1/conductor/plans/{target}/run", {"avoid_if": avoid})
    if code == 202:
        return {"success": True, "result": {"message": f"Guardian started ({target}, run {body.get('run_id')}). "
                                                       "It usually finishes within a minute.", "run_id": body.get("run_id")}}
    if code == 409:
        return {"success": True, "result": {"message": body.get("error") or "Not started: already running or a scan is running.",
                                            "skipped": True}}
    return {"success": False, "error": (body or {}).get("error") or f"Bureau answered HTTP {code}"}


def panel_stop_ai() -> Dict[str, Any]:
    """Abort every Bureau step that is still running (emergency brake). Doesn't touch orders already on the exchange."""
    code, body = _http_post(f"{BUREAU}/v1/agents/abort-all")
    if code == 200:
        n = body.get("steps_aborted", 0)
        msg = (f"Stopped {n} running step(s). The plan run ends as failed and places no further orders. "
               "Orders already on Hyperliquid are not cancelled.") if n else "Nothing was running, so nothing was stopped."
        return {"success": True, "result": {"message": msg, "steps_aborted": n}}
    return {"success": False, "error": (body or {}).get("error") or f"Bureau answered HTTP {code}"}


# Ataria 0.4.6 split the Sentinel plans in two: the plan body, which Ataria updates, and a companion .inc
# holding the values you personalise, which it never overwrites. A plan can now also be a one-line wrapper
# that includes the body straight from the installed app, so template updates arrive with the app.
#
#   sentinel_trading.yaml           ->  !include @khromalabs.ataria/plans/sentinel_trading_template.yaml
#   sentinel_trading_template.inc   ->  your values
#
# The lab has to resolve both to keep showing the plan, so it reads them the way Ataria's loader does
# rather than assuming either file still holds everything.
_INC_RE = re.compile(r"^(?P<ind>[ \t]*)!include[ \t]+(?P<ref>\S+)[ \t]*$", re.M)


def _app_plans_dir(bundle: str) -> Path:
    return Path(get_data_dir()) / "nexus" / ".apps" / bundle / "plans"


def _resolve_include(ref: str, near: Path, root: Optional[Path] = None) -> Optional[Path]:
    """`@vendor.bundle/plans/x.yaml` points into the installed app. A plain path sits beside the plan --
    beside the original plan first, because with the app-linked wrapper the shipped template includes its
    own reference .inc by the same name and the user's copy has to win over it."""
    ref = ref.strip().strip('"\'')
    if ref.startswith("@"):
        bundle, _, rest = ref[1:].partition("/")
        if not bundle or not rest:
            return None
        f = _app_plans_dir(bundle).parent / rest
        return f if f.exists() else None
    for base in ([root.parent] if root else []) + [near.parent]:
        f = (base / ref).resolve()
        if f.exists():
            return f
    return None


def _splice_includes(text: str, near: Path, root: Path, out: List[Path], depth: int = 0) -> str:
    """Substitute every `!include <path>` line with that file's contents, the way Ataria's loader does
    before it parses the YAML. Without this the lab cannot read a 0.4.6 plan at all: the directive sits
    on its own line, which is not valid YAML."""
    if depth > 4:
        return text

    def sub(m: "re.Match[str]") -> str:
        target = _resolve_include(m.group("ref"), near, root)
        if target is None:
            return m.group(0)        # leave it in place so the parse error names the missing include
        try:
            inner = target.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            return m.group(0)
        out.append(target)
        inner = _splice_includes(inner, target, root, out, depth + 1)
        ind = m.group("ind")
        return "\n".join(ind + ln if ln.strip() else ln for ln in inner.splitlines()) if ind else inner

    return _INC_RE.sub(sub, text)


def _plan_body(plan_file: Path) -> Tuple[Dict[str, Any], Optional[Path], Optional[str], List[Path]]:
    """A plan's parsed body with every include spliced in. Returns (data, body_file, error, included)."""
    try:
        text = plan_file.read_text(encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        return {}, None, f"unreadable: {e}", []
    incs: List[Path] = []
    spliced = _splice_includes(text, plan_file, plan_file, incs)
    unresolved = _INC_RE.search(spliced)
    if unresolved:
        return {}, None, f"include not found: {unresolved.group('ref')}", incs
    # an app-linked wrapper is an include and nothing else, so the body is the file it pulled in
    rest = _INC_RE.sub("", _strip_comments(text)).strip()
    body = incs[0] if (incs and not rest) else plan_file
    try:
        return (yaml.safe_load(spliced) or {}), body, None, incs
    except Exception as e:  # noqa: BLE001
        return {}, body, f"{body.name if body else plan_file.name} is not valid YAML: {e}", incs


def _strip_comments(text: str) -> str:
    return "\n".join(ln.split("#", 1)[0] for ln in text.splitlines())


def _plan_variables(plan_file: Path, body_file: Optional[Path], data: Dict[str, Any],
                    included: Optional[List[Path]] = None) -> Tuple[Dict[str, Any], Optional[str]]:
    """Your values, and which file declared them. After splicing they are already in `data`; the name of
    the file matters because that is the one to edit, and from 0.4.6 it is no longer the plan."""
    inline = data.get("variables")
    if isinstance(inline, dict) and inline:
        for f in (included or []):                 # which include carried the variables block
            try:
                if re.search(r"^variables\s*:", f.read_text(encoding="utf-8"), re.M):
                    return inline, f.name
            except Exception:  # noqa: BLE001
                continue
        return inline, None
    names = []
    for stem in filter(None, (plan_file.stem, body_file.stem if body_file else None)):
        names += [f"{stem}.inc"]
    cands = [plan_file.parent / n for n in names]
    cands += sorted(plan_file.parent.glob("*.inc"))
    for f in cands:
        if not f.exists():
            continue
        try:
            got = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        except Exception:  # noqa: BLE001
            continue
        if isinstance(got.get("variables"), dict):
            got = got["variables"]
        if isinstance(got, dict) and got:
            # a template refers to its values as $name; the .inc may or may not spell the $
            return {str(k).lstrip("$"): v for k, v in got.items()}, f.name
    return {}, None


def _classify_plan(plan_file: Path) -> Dict[str, Any]:
    """guardian = only mytradingaccount skill steps; trading = can open trades (agents / entry skills)."""
    info: Dict[str, Any] = {"file": str(plan_file), "kind": "other", "steps": 0, "agent_steps": 0, "skills": []}
    data, body, err, _incs = _plan_body(plan_file)
    if err:
        info["error"] = err
        return info
    if body and body != plan_file:
        info["body"] = str(body)
    steps = data.get("steps") or {}
    if isinstance(steps, list):
        steps = {str(s.get("name", i)): s for i, s in enumerate(steps) if isinstance(s, dict)}
    skills, agents = set(), 0
    for s in steps.values():
        if not isinstance(s, dict):
            continue
        if (s.get("type") or "").lower() == "agent":
            agents += 1
        if s.get("skill"):
            skills.add(str(s["skill"]))
        for k in ("skills", "allowed_skills", "tools"):
            v = s.get(k)
            if isinstance(v, list):
                skills.update(str(x) for x in v)
    blob = plan_file.read_text(encoding="utf-8", errors="replace").lower()
    info.update(steps=len(steps), agent_steps=agents, skills=sorted(skills))
    if steps and skills == {GUARDIAN_SKILL} and agents == 0:
        info["kind"] = "guardian"
    elif agents:
        info["kind"] = "trading"
    elif any(h in blob for h in TRADING_HINTS):
        # A trading plan with no agent steps: deterministic, and deliberately
        # NOT counted as an AI scan. The scan tallies, the run log and the
        # paper pipeline all key off kind == "trading"; a second four-hourly
        # routine landing in those would change the population every figure
        # in the Watchlist rests on.
        info["kind"] = "deterministic"
    return info


# ---------------------------------------------------------------------------
# Trading plan settings (read-only view of the Sentinel plan's variables)
# ---------------------------------------------------------------------------
PLAN_VAR_INFO: List[Tuple[str, str, str]] = [
    # (variable, group, plain meaning)
    ("score_threshold", "Scoring", "Lowest score allowed to enter. The structure weight is a gate, so this chooses which "
                                   "kind of setup qualifies rather than how many."),
    ("score_max", "Scoring", "Highest possible score: must equal structure + maturity + catalyst."),
    ("w_structure", "Scoring", "Points for a clean, fresh chart setup with a valid stop (mandatory)."),
    ("w_cap", "Scoring", "Bonus for an established coin (market cap above the maturity floor)."),
    ("w_catalyst", "Scoring", "Bonus for verified medium/high news in the trade's direction."),
    ("w_minor", "Scoring", "Penalty per warning sign (stretched RSI, crowded leverage)."),
    ("maturity_mcap_usd", "Scoring", "Market cap (USD millions) that counts as an established coin."),
    ("risk_pct_outstanding", "Risk", "Account % at risk per OUTSTANDING trade (Ataria also caps it at the wizard max)."),
    ("risk_pct_good", "Risk", "Account % at risk per GOOD trade."),
    ("risk_pct_wide_stop_floor", "Risk", "Smallest risk % used when a stop has to be very wide."),
    ("min_rr_good", "Risk", "Minimum reward:risk for GOOD trades (OUTSTANDING uses the wizard's minimum)."),
    ("max_open_positions", "Limits", "Positions + pending limit orders the plan may hold at once."),
    ("workbook_capacity", "Limits", "Coins on the watch list (workbook) at most."),
    ("watch_stale_days", "Limits", "Days before a watched coin that never set up is dropped."),
    ("curator_max_adds", "Limits", "New coins the curator may add to the watch list per scan."),
    ("sl_range_buffer", "Geometry", "Ranging-market stop buffer in ATR (not used by the current template)."),
]


# A plan step can carry its own parameters, and they decide as much as the variables block does.
# These are the ones with a known meaning; anything else is listed with its step name.
STEP_PARAM_INFO: Dict[str, str] = {
    "top_n": "How many coins the screener pulls from the exchange each scan, ranked by 24-hour volume. "
             "Ataria's own default is 60, and this overrides it.",
    "force": "Runs the step even when its usual preconditions are not met.",
}


def _num_or(v: Any) -> Optional[float]:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def plan_settings(V: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    """The trading plan's variables, models and schedule, plus consistency checks against the wizard."""
    cfg_dir = _config_dir()
    bureau = _bureau_dir()
    try:
        sched = (yaml.safe_load((cfg_dir / "scheduler.yaml").read_text()) or {}).get("plans") or {}
    except Exception:
        sched = {}
    files = sorted(bureau.glob("*.yaml")) if bureau.is_dir() else []
    trading = [f for f in files if _classify_plan(f).get("kind") == "trading"]
    if not trading:
        return {"found": False, "note": f"No trading plan found in {bureau}"}
    enabled = [f for f in trading if isinstance(sched.get(f.stem), dict) and sched[f.stem].get("enabled")]
    f = (enabled or trading)[0]
    data, body, err, incs = _plan_body(f)
    if err:
        return {"found": False, "note": err}
    variables, inc = _plan_variables(f, body, data, incs)
    known = {k for k, _, _ in PLAN_VAR_INFO}
    rows = [{"name": k, "group": g, "meaning": m, "value": variables.get(k)} for k, g, m in PLAN_VAR_INFO if k in variables]
    rows += [{"name": k, "group": "Other", "meaning": "", "value": v} for k, v in variables.items() if k not in known]
    if inc:                      # Ataria 0.4.6+: the values live beside the plan, not inside it
        for r in rows:
            r["from"] = inc
    steps_raw = data.get("steps") or {}
    if isinstance(steps_raw, list):   # a plan may list its steps instead of naming them
        steps_raw = {str(st.get("name", i)): st for i, st in enumerate(steps_raw) if isinstance(st, dict)}
    for sname, st in steps_raw.items():
        if not isinstance(st, dict):
            continue
        for pk, pv in (st.get("params") or {}).items():
            if isinstance(pv, (dict, list)):
                continue
            rows.append({"name": f"{sname}.{pk}", "group": "Step parameters", "value": pv,
                         "meaning": STEP_PARAM_INFO.get(str(pk), f"Passed to the {sname} step when it runs.")})
    models = []
    for name, st in (data.get("steps") or {}).items():
        if isinstance(st, dict) and (st.get("type") or "").lower() == "agent":
            models.append({"step": name, "models": (st.get("blueprint") or {}).get("llm_providers") or []})
    sc = sched.get(f.stem) if isinstance(sched.get(f.stem), dict) else {}
    # Consistency with the wizard (V = resolved wizard values)
    checks = []
    n = {k: _num_or(variables.get(k)) for k in known}

    def chk(ok: bool, good: str, bad: str):
        checks.append({"ok": bool(ok), "text": good if ok else bad})

    # Ataria ships its .inc full of XXX placeholders. If any survive, the plan is running on the shipped
    # reference rather than your values -- which usually means your own .inc is missing or misnamed.
    placeholders = sorted(k for k, v in variables.items() if isinstance(v, str) and v.strip().upper() == "XXX")
    if placeholders:
        chk(False, "", f"{len(placeholders)} plan values are still the shipped XXX placeholder "
                       f"({', '.join(placeholders[:4])}{'…' if len(placeholders) > 4 else ''}). Your personalization is not "
                       f"being picked up: check that your .inc sits next to the plan and matches the !include name.")

    if None not in (n["score_max"], n["w_structure"], n["w_cap"], n["w_catalyst"]):
        s = n["w_structure"] + n["w_cap"] + n["w_catalyst"]
        parts = f"{n['w_structure']:g} + {n['w_cap']:g} + {n['w_catalyst']:g}"
        chk(abs(n["score_max"] - s) < 1e-9, f"score_max {n['score_max']:g} = {parts} (structure + maturity + catalyst)",
            f"score_max {n['score_max']:g} should be {parts} = {s:g} (structure + maturity + catalyst)")
    if None not in (n["score_threshold"], n["score_max"]):
        chk(n["score_threshold"] < n["score_max"], f"threshold {n['score_threshold']:g} leaves room for an outstanding tier",
            f"threshold {n['score_threshold']:g} must be below score_max {n['score_max']:g}")
    if None not in (n["score_threshold"], n["w_structure"], n["w_cap"], n["w_catalyst"]):
        thr, ws, wc, wk = n["score_threshold"], n["w_structure"], n["w_cap"], n["w_catalyst"]
        # The structure weight is a gate, awarded only when fresh aligned structure and a valid stop
        # both pass. Without it a setup can reach at most w_cap + w_catalyst, so the threshold picks
        # which category of setup may enter rather than how many of them do: there is no middle.
        extra = thr - ws
        if extra <= 0:
            demand = "a clean fresh setup on its own is enough to enter"
        elif extra <= min(wc, wk):
            demand = "entry needs a clean setup plus either an established coin or an aligned catalyst"
        elif extra <= max(wc, wk):
            demand = "entry needs a clean setup plus an aligned catalyst"
        else:
            demand = "entry needs a clean setup, an established coin and an aligned catalyst together"
        chk(thr > wc + wk, f"threshold {thr:g} against structure {ws:g}: {demand}",
            f"threshold {thr:g} is reachable from the maturity and catalyst bonuses alone ({wc + wk:g}), "
            f"so a coin with no clean setup could enter")
    if None not in (n["risk_pct_good"], n["risk_pct_outstanding"]):
        chk(n["risk_pct_good"] <= n["risk_pct_outstanding"], "good-tier risk is not above outstanding",
            "good-tier risk is above outstanding risk")
    if V:
        cap = V.get("cap_risk")
        if cap is not None and n["risk_pct_outstanding"] is not None:
            chk(n["risk_pct_outstanding"] <= cap + 1e-9, f"outstanding risk {n['risk_pct_outstanding']:g}% within the wizard cap of {cap:g}%",
                f"outstanding risk {n['risk_pct_outstanding']:g}% is above the wizard cap of {cap:g}% (Ataria will cut it to {cap:g}%)")
        halt = V.get("halt")
        if halt is not None and n["max_open_positions"] is None:
            chk(True, f"the plan uses the wizard's max positions ({halt:g}) as its limit (Ataria 0.4 template)", "")
        if halt is not None and n["max_open_positions"] is not None:
            chk(n["max_open_positions"] < halt, f"max open positions {n['max_open_positions']:g} below the wizard's {halt:g}",
                f"max open positions {n['max_open_positions']:g} should be below the wizard's {halt:g}")
        rr = V.get("rr_feas")
        if rr is not None and n["min_rr_good"] is not None:
            chk(n["min_rr_good"] >= rr - 1e-9, f"good-tier R:R 1:{n['min_rr_good']:g} at or above the wizard minimum 1:{rr:g}",
                f"good-tier R:R 1:{n['min_rr_good']:g} is below the wizard minimum 1:{rr:g}")
    return {"found": True, "name": f.stem, "file": str(f), "modified": _iso(f.stat().st_mtime),
            "schedule": {"cron": sc.get("cron"), "every": _human_cron(sc.get("cron")) if sc.get("cron") else None,
                         "enabled": bool(sc.get("enabled"))},
            "variables": rows, "models": models, "checks": checks,
            "body": str(body) if body and body != f else None, "values_from": inc}


_REPORT_RE = re.compile(r"^plan_(?P<plan>.+)-(?P<ts>\d{8}_\d{4})-(?P<run>[0-9A-Za-z]+)\.md$")


def _find_guardian_json(obj: Any) -> Optional[Dict[str, Any]]:
    if isinstance(obj, dict):
        if "actions_taken" in obj or "circuit_breaker" in obj:
            return obj
        for v in obj.values():
            r = _find_guardian_json(v)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find_guardian_json(v)
            if r:
                return r
    return None


def _parse_report(path: Path) -> Dict[str, Any]:
    out: Dict[str, Any] = {"file": path.name}
    try:
        txt = path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        out["error"] = str(e)
        return out
    m = re.search(r"\*\*Status:\*\*\s*(.+)", txt)
    if m:
        out["ok"] = "SUCCESS" in m.group(1).upper()
    for key, label in (("started", "Start Time"), ("ended", "End Time"), ("duration", "Duration")):
        m = re.search(r"\*\*" + label + r":\*\*\s*(.+)", txt)
        if m:
            out[key] = m.group(1).strip()
    m = re.search(r"\*\*Failure Reason:\*\*\s*(.+)", txt)
    if m:
        out["failure"] = m.group(1).strip()[:300]
    dec = json.JSONDecoder()
    for blk in re.finditer(r"```text\n(.*?)\n```", txt, re.S):
        body = blk.group(1)
        i = body.find("{")
        while i != -1:
            try:
                obj, _ = dec.raw_decode(body[i:])
                g = _find_guardian_json(obj)
                if g:
                    cb = g.get("circuit_breaker") or {}
                    acts = g.get("actions_taken") or []
                    out["guardian"] = {
                        "summary": g.get("summary"),
                        "positions": g.get("positions_evaluated"),
                        "orders": g.get("orders_evaluated"),
                        "actions": len(acts) if isinstance(acts, list) else None,
                        "action_kinds": sorted({str(a.get("action")) for a in acts if isinstance(a, dict) and a.get("action")})[:6] if isinstance(acts, list) else [],
                        "equity": cb.get("total_equity") if isinstance(cb, dict) else None,
                        "pnl_pct": cb.get("total_pnl_pct") if isinstance(cb, dict) else None,
                        "window_h": cb.get("window_hours") if isinstance(cb, dict) else None,
                        "breaker_tripped": bool(cb.get("is_tripped")) if isinstance(cb, dict) else None,
                        "breaker_reason": cb.get("reason") if isinstance(cb, dict) else None,
                        "macro_event": g.get("macro_event"),
                        "dry_run": g.get("dry_run"),
                    }
                break
            except Exception:
                i = body.find("{", i + 1)
        if "guardian" in out:
            break
    return out


_DIAG_CACHE: Dict[str, Dict[str, Any]] = {}


def _plan_reports(reports: Path, plan: str, since_ts: float) -> Dict[str, Any]:
    files = []
    try:
        for f in reports.iterdir():
            m = _REPORT_RE.match(f.name)
            if m and m.group("plan") == plan:
                files.append((f.stat().st_mtime, f))
    except Exception:
        return {"count_24h": 0, "fails_24h": 0, "latest": None}
    files.sort(reverse=True)
    recent = [f for t, f in files if t >= since_ts]
    fails = 0
    for f in recent[:200]:
        try:
            head = f.open(encoding="utf-8", errors="replace").read(600)
            if "FAILED" in head:
                fails += 1
        except Exception:
            pass
    latest = _parse_report(files[0][1]) if files else None
    if latest is not None:
        latest["mtime"] = _iso(files[0][0])
        latest["age_min"] = round((datetime.now().timestamp() - files[0][0]) / 60.0, 1)
        if latest.get("ok") is False:
            key = files[0][1].name
            if key not in _DIAG_CACHE:
                try:
                    _DIAG_CACHE[key] = diagnose_failure(files[0][1], {"started": latest.get("started"),
                                                                       "failure": latest.get("failure")})
                except Exception:  # noqa: BLE001
                    _DIAG_CACHE[key] = {}
            latest["why"] = _DIAG_CACHE[key].get("why")
    return {"count_24h": len(recent), "fails_24h": fails, "latest": latest, "total": len(files)}


# ---------------------------------------------------------------------------
# Trading-plan run log + watch history
# Each Bureau report of a trading plan is parsed ONCE into a small summary and
# kept in <data dir>/trading_lab/run_log.json, so the watch history survives
# report clean-ups. Read-only towards Bureau, Ataria and the exchange.
# ---------------------------------------------------------------------------
RUN_LOG_VERSION = 4  # v4: + macro mood (bias gauge, drive, BTC/ETH regime)
RUN_LOG_MAX = 3000  # ~16 months at 6 runs/day


def _run_log_path() -> Path:
    return Path(get_data_dir()) / OUTPUT_SUBDIR / "run_log.json"


def _step_block(txt: str, step: str) -> Optional[str]:
    m = re.search(r"### Step: `" + re.escape(step) + r"`\n(.*?)(?=\n### Step: `|\Z)", txt, re.S)
    return m.group(1) if m else None


def _step_answer(txt: str, step: str) -> Tuple[Optional[Any], Optional[str]]:
    """(parsed JSON or None, raw text or None) of a step's final answer."""
    blk = _step_block(txt, step)
    if not blk:
        return None, None
    m = re.search(r"```text\n(.*?)\n```", blk, re.S)
    if not m:
        return None, None
    body = m.group(1)
    i = body.find("{")
    if i != -1:
        try:
            obj, _ = json.JSONDecoder().raw_decode(body[i:])
            return obj, body
        except Exception:
            pass
    return None, body


def _res(obj: Any) -> Dict[str, Any]:
    """Skill answers come wrapped as {"result": {...}} by Orakle; unwrap."""
    if isinstance(obj, dict) and isinstance(obj.get("result"), dict):
        return obj["result"]
    return obj if isinstance(obj, dict) else {}


_DECISION_FIELDS = {
    "direction": r"Setup Direction:\s*([A-Za-z]+)",
    "timing": r"Entry Timing:\s*([A-Za-z _/]+?)\s*$",
    "score": r"Filter Score:\s*([\d.]+\s*/\s*[\d.]+)",
    "rr": r"R:R target:\s*(1:[\d.]+)",
    "regime": r"Signal Regime:\s*([A-Za-z]+)",
    "sl": r"SL rationale:\s*([^|\n]+)",
}


def _parse_decisions(text: str, threshold: Optional[float] = None) -> List[Dict[str, Any]]:
    out = []
    for blk in re.split(r"\n(?=\**\s*ASSET:)", "\n" + (text or "")):
        m = re.match(r"\**\s*ASSET:\s*\**\s*([A-Za-z0-9/._-]+)", blk.strip())
        if not m:
            continue
        d = {"coin": m.group(1).split("/")[0].lower()}
        for k, rx in _DECISION_FIELDS.items():
            mm = re.search(rx, blk, re.M)
            if mm:
                d[k] = mm.group(1).strip().strip("*").strip()
        t = (d.get("timing") or "").upper()
        d["entered"] = ("ENTER" in t or "PENDING" in t or "LIMIT" in t)
        try:
            if threshold is not None and d.get("score") and float(d["score"].split("/")[0]) < threshold:
                d["entered"] = False
                d["below_threshold"] = True
        except ValueError:
            pass
        out.append(d)
    return out


_COIN_HDR = re.compile(r"^\*\*([A-Z0-9]+)/[A-Z]+ - .*?Interest: ([0-9.]+)", re.M)


def _f(pat: str, txt: str, flags: int = 0) -> Optional[float]:
    m = re.search(pat, txt, flags)
    try:
        return float(m.group(1)) if m else None
    except (ValueError, IndexError):
        return None


def _coin_metrics(hdr: str, blk: str) -> Dict[str, Any]:
    """Every number and label the screener prints for one coin: the raw material for 'what did the winners have in common'."""
    m: Dict[str, Any] = {
        "chg24": _f(r"\(([+\-\u2212]?[0-9.]+)% 24h\)", hdr),
        "rsi": _f(r"RSI\(14\): ([0-9.]+)", blk),
        "atr_pct": _f(r"ATR\(14\): [0-9.]+ \(([0-9.]+)%\)", blk),
        "vol_x": _f(r"Vol: ([0-9.]+)x", blk),
        "bias_conf": _f(r"4H Market Bias: \w+ \(([0-9.]+)%", blk),
        "funding": _f(r"Funding: ([+\-]?[0-9.]+)%", blk),
        "oi_mcap": _f(r"OI/MCap: ([0-9.]+)%", blk),
        "adx": _f(r"Regime: .*?ADX: ([0-9.]+)", blk),
        "atr_pctile": _f(r"ATR: ([0-9]+)(?:st|nd|rd|th) pct", blk),
        "chop": _f(r"Regime: .*?CHOP: ([0-9.]+)", blk),
        "er": _f(r"Efficiency Ratio ([0-9.]+)", blk),
        "range_atr": _f(r"Range ATR Ratio ([0-9.]+)", blk),
        "aex_atr": _f(r"\(AEx\): ([0-9.]+) ATR", blk),
        "aex_pct": _f(r"\(AEx\): [0-9.]+ ATR \(~([0-9.]+)%\)", blk),
    }
    mm = re.search(r"MCap: \$([0-9.]+)([TBMK])", hdr)
    if mm:
        m["mcap_b"] = round(float(mm.group(1)) * {"T": 1000, "B": 1, "M": 0.001, "K": 0.000001}[mm.group(2)], 4)
    for key, pat in (("macd", r"MACD: (\w+)"), ("bias", r"4H Market Bias: (\w+)"), ("regime", r"Regime: (\w+)"), ("htf", r"HTF: (\w+)")):
        mm = re.search(pat, blk)
        if mm:
            m[key] = mm.group(1).lower()
    mm = re.search(r"BOS: [^|\[]+\[(.)\]", blk)
    if mm:
        m["bos_ok"] = mm.group(1) == "\u2713"
    hl = re.search(r"^Stop Hostility:.*$", blk, re.M)
    if hl:
        tags = re.findall(r"\[([^\]]*)\]", hl.group(0))
        # the label in the last brackets (Ataria 0.4 adds "(margin -N%)" after it), recorded as it is written
        m["hostility"] = re.sub(r"[^A-Za-z ]", "", tags[-1]).strip().lower() if tags else "none"
        m["hostility"] = m["hostility"] if "hostile" in m["hostility"] else "not hostile"
        mg = re.search(r"margin\s*([+\-\u2212]?\s*[0-9]+(?:\.[0-9]+)?)\s*%", hl.group(0), re.I)
        if mg:     # Ataria 0.4+: how deep into hostile territory (-5% = one lookback window from clearing, -38% = deep)
            m["host_margin"] = float(mg.group(1).replace("\u2212", "-").replace(" ", ""))
    # Ataria 0.4+ labels retest setups ("retest in progress"); a key level named "BOS Retest $x" is not one
    rest = "\n".join(ln for ln in blk.splitlines() if not ln.lstrip().startswith("Key Levels"))
    if re.search(r"retest\s+in\s+progress", rest, re.I) or re.search(r"\bRETEST\b(?!\s*\$)", rest):
        m["retest"] = True
    kl = re.search(r"^Key Levels: (.*)$", blk, re.M)
    if kl:
        sup, res = [], []
        for label, atr in re.findall(r"([A-Za-z][A-Za-z \[\]]*?): \$[0-9.,]+ \([+\-][0-9.]+%, ([+\-][0-9.]+) ATR\)", kl.group(1)):
            if "envelope" in label.lower():
                continue
            (sup if float(atr) < 0 else res).append(abs(float(atr)))
        if sup:
            m["sup_atr"] = min(sup)
        if res:
            m["res_atr"] = min(res)
    mm = re.search(r"Workbook Info:\s*\n\s*Direction: (\w+)", blk)
    if mm:
        m["wb_dir"] = mm.group(1).upper()
    return {k: v for k, v in m.items() if v is not None}


_NR_LINE = re.compile(r"^-\s+\*\*([A-Za-z0-9]+)/[A-Z]+\*\*:.*?\s[\u2014-]\s(.+?)(?:\s*\|\s*(?:LONG|SHORT))?\s*$", re.M)


def _needs_review_why(txt: str) -> Dict[str, str]:
    """The reason printed beside each coin in the screener's "Workbook / Needs Review" section.

    These never reach the structured signals list, so without this the whole section lands in one
    vague bucket even though the report says plainly why each coin was set aside."""
    i = txt.find("### Workbook / Needs Review")
    if i < 0:
        return {}
    body = txt[i:]
    for stop in ("\n### ", "\n---", "\n```"):
        j = body.find(stop, 4)
        if j > 0:
            body = body[:j]
    return {m.group(1).lower(): m.group(2).strip()[:200] for m in _NR_LINE.finditer(body)}


def _screener_gates(txt: str) -> Dict[str, Dict[str, Any]]:
    """Per-coin gate details from the screener's text report (Regime / Stop Hostility / Signal lines)."""
    i = txt.find("## Market Screening Report")
    if i < 0:
        return {}
    body = txt[i:]
    end = body.find("\n```")
    body = body[:end] if end > 0 else body
    out: Dict[str, Dict[str, Any]] = {}
    hdrs = list(_COIN_HDR.finditer(body))
    for k, h in enumerate(hdrs):
        blk = body[h.end(): hdrs[k + 1].start() if k + 1 < len(hdrs) else len(body)]
        g: Dict[str, Any] = {}
        m = re.search(r"Regime: (\w+) \((.*?)\)", blk)
        if m:
            g["regime_txt"] = m.group(1)
            inner = m.group(2)
            bm = re.search(r"BOS: ([^|\[]+)\[(.)\]", inner)
            if bm:
                g["bos"] = bm.group(1).strip()
                g["bos_ok"] = bm.group(2) == "\u2713"
            cm = re.search(r"CHOP: ([0-9.]+)", inner)
            if cm:
                g["chop"] = float(cm.group(1))
            am = re.search(r"ADX: ([0-9.]+)", inner)
            if am:
                g["adx"] = float(am.group(1))
        g["hostile"] = "HOSTILE" in (re.search(r"Stop Hostility:.*", blk) or [""])[0]
        try:
            g["m"] = _coin_metrics(h.group(0), blk)
        except Exception:  # noqa: BLE001
            g["m"] = {}
        sm = re.search(r"^Signal: (.+)$", blk, re.M)
        if sm:
            sig = sm.group(1).strip()
            g["signal"] = sig[:400]
            parts = sig.split(" \u2014 ", 1)
            g["why"] = parts[1][:300] if len(parts) > 1 else None
        out[h.group(1).lower()] = g
    mm = re.search(r"Overall: .*?Drive: ([0-9]+)%", body)
    if mm:
        out["_drive"] = {"pct": int(mm.group(1))}
    for coin in ("BTC", "ETH"):
        mm = re.search(rf"^{coin}: .*?CHOP: ([0-9.]+)", body, re.M)
        if mm:
            out.setdefault("_macro", {})[coin.lower()] = float(mm.group(1))
    return out


def _cand_metrics(c: Dict[str, Any], g: Dict[str, Any], item: Optional[Dict[str, Any]]) -> None:
    """Attach the screener's full metrics to a candidate; a watch-list coin with no direction takes the watch list's."""
    m = dict(g.get("m") or {})
    if isinstance(item, dict) and isinstance(item.get("overextended"), bool):
        m["overextended"] = item["overextended"]
    wb = m.pop("wb_dir", None)
    if not c.get("dir") and wb in ("LONG", "SHORT"):
        c["dir"] = wb
        c["dir_from"] = "watch list"
    if m:
        c["m"] = m


def _enrich_run(run: Dict[str, Any], path: Path) -> bool:
    """Add the full metrics to a run logged before they were kept, from its saved report. True if the report was read."""
    try:
        txt = path.read_text(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        return False
    gates = _screener_gates(txt)
    items: Dict[str, Any] = {}
    try:
        cv = _res(_step_answer(txt, "screener")[0]).get("curated_view") or {}
        for arr in (cv.get("sections") or {}).values():
            for it in arr or []:
                if isinstance(it, dict) and it.get("coin_id"):
                    items[str(it["coin_id"]).lower()] = it
    except Exception:  # noqa: BLE001
        pass
    for c in run.get("candidates") or []:
        g = gates.get(c.get("coin"))
        if g:
            _cand_metrics(c, g, items.get(c.get("coin")))
    return True


def parse_trading_report(path: Path) -> Dict[str, Any]:
    txt = path.read_text(encoding="utf-8", errors="replace")
    m = _REPORT_RE.match(path.name)
    run: Dict[str, Any] = {"file": path.name, "run_id": m.group("run") if m else None}
    mm = re.search(r"\*\*Status:\*\*\s*(.+)", txt)
    run["ok"] = bool(mm and "SUCCESS" in mm.group(1).upper())
    mm = re.search(r"\*\*Start Time:\*\*\s*(\S+)", txt)
    run["started"] = mm.group(1) if mm else None
    if not run["started"] and m:
        try:
            run["started"] = datetime.strptime(m.group("ts"), "%Y%m%d_%H%M").astimezone().isoformat()
        except Exception:
            pass
    mm = re.search(r"\*\*Failure Reason:\*\*\s*(.+)", txt)
    if mm:
        run["failure"] = mm.group(1).strip()[:200]
    steps = {}
    for s, st in re.findall(r"^\| `([a-z_]+)` \| \w+ \| ([^|]+)\|", txt, re.M):
        st = st.strip().lower()
        steps[s] = "ran" if "complet" in st else "skipped" if "skip" in st else "failed" if "fail" in st else st
    run["steps"] = steps

    scr = _res(_step_answer(txt, "screener")[0])
    cv = scr.get("curated_view") or {}
    env = cv.get("environment") or {}
    run["environment"] = env.get("classification")
    run["env_reason"] = env.get("reason")
    run["coverage"] = cv.get("coverage")
    run["nothing_to_trade"] = scr.get("nothing_to_trade")
    cands, watched = [], []
    sec_items: Dict[str, Any] = {}
    sig = {str(s.get("symbol", "")).lower(): s for s in (scr.get("signals") or []) if isinstance(s, dict)}
    for sec in ("actionable", "moderate", "exposure", "needs_review"):
        for it in (cv.get("sections") or {}).get(sec) or []:
            if not isinstance(it, dict) or not it.get("coin_id"):
                continue
            c = str(it["coin_id"]).lower()
            sec_items[c] = it
            s = sig.get(c) or {}
            signal = s.get("direction") or ""
            mm = re.search(r"\(([^)]*)\)\s*$", signal)
            cands.append({"coin": c, "tier": sec, "regime": it.get("regime"),
                          "signal": signal or None,
                          "reason": (mm.group(1) if mm else None)
                          or (f"near {it['near_boundary']}" if isinstance(it.get("near_boundary"), str) else None)
                          or (signal or None),
                          "dir": it.get("trade_direction") or it.get("watch_direction"),
                          "interest": _num_or(it.get("interest_score")), "watched": bool(it.get("is_workbook_entry")),
                          # Drive, kept so a frenzy threshold can be tested after the fact.
                          # The card carries it when the screener computed one; the signal
                          # is the fallback. drive_why is the gate's own refusal sentence.
                          "drive": _num_or(it.get("drive")) if it.get("drive") is not None else _num_or(s.get("drive")),
                          "drive_raw": _num_or(it.get("drive_raw")),
                          "drive_why": (str(it.get("drive_signal"))[:160] if it.get("drive_signal") else None),
                          "near_boundary": it.get("near_boundary"), "invalidated": it.get("invalidated")})
            if it.get("is_workbook_entry"):
                watched.append({"coin": c, "type": "WATCH", "direction": it.get("watch_direction")})
    gates = _screener_gates(txt)
    nrw = _needs_review_why(txt)
    for c in cands:
        if c.get("tier") == "needs_review" and nrw.get(c["coin"]):
            c["nr_why"] = nrw[c["coin"]]
        g = gates.get(c["coin"])
        if g:
            c.update({k: g.get(k) for k in ("bos", "bos_ok", "chop", "adx", "hostile", "why")})
            _cand_metrics(c, g, sec_items.get(c["coin"]))
    run["mx"] = 1
    run["candidates"] = cands
    run["macro_chop"] = gates.get("_macro")
    run["drive_pct"] = (gates.get("_drive") or {}).get("pct")
    mt = scr.get("macro_trend") or {}
    ov = mt.get("overall") or {}
    if ov:
        mm = re.search(r"Drive: [0-9]+% \(([^)]+)\)", txt)
        run["macro"] = {
            "direction": ov.get("direction"), "summary": ov.get("summary"),
            "score": _num_or(ov.get("weighted_score")), "chop": _num_or(ov.get("weighted_choppiness")),
            "drive": _num_or(ov.get("weighted_drive")), "drive_label": mm.group(1) if mm else None,
            "coins": {k: {"direction": v.get("direction"), "status": v.get("status"), "strength": v.get("strength"),
                          "adx": _num_or(v.get("adx_value")), "chop": _num_or(v.get("choppiness")),
                          "momentum_pct": _num_or(v.get("momentum_pct"))}
                      for k, v in (mt.get("coins") or mt.get("macro_coins") or {}).items() if isinstance(v, dict)},
        }

    cur = _res(_step_answer(txt, "workbook_curator")[0])
    if cur.get("final_workbook") is not None:
        watched = [{"coin": str(e.get("coin_id", "")).lower(), "type": e.get("type"), "direction": e.get("direction"),
                    "since": e.get("created_at"), "invalidation": (e.get("invalidation") or "")[:100]}
                   for e in cur.get("final_workbook") or [] if isinstance(e, dict)]
        run["workbook_source"] = "curator"
    else:
        run["workbook_source"] = "screener" if watched else None
    run["workbook"] = watched
    run["curator_actions"] = [{"action": a.get("action"), "coin": a.get("coin"), "reason": a.get("reason")}
                              for a in cur.get("actions_taken") or [] if isinstance(a, dict)]

    ea_obj, ea_txt = _step_answer(txt, "entry_analyst")
    if isinstance(ea_obj, dict) and not ea_txt:
        ea_txt = json.dumps(ea_obj)
    mm = re.search(r"\| `\$score_threshold` \| [^|]+\| ([\d.]+)", txt)
    run["score_threshold"] = float(mm.group(1)) if mm else None
    mm = re.search(r"\| `\$workbook_capacity` \| [^|]+\| ([\d.]+)", txt)
    run["workbook_capacity"] = int(float(mm.group(1))) if mm else None
    run["decisions"] = (_parse_decisions(ea_txt or "", run["score_threshold"])
                        if steps.get("entry_analyst") == "ran" else [])

    g = _find_guardian_json(_step_answer(txt, "guardian")[0]) or {}
    cb = g.get("circuit_breaker") or {}
    run["equity"] = cb.get("total_equity")
    run["breaker_tripped"] = cb.get("is_tripped")
    return run


# ---------------------------------------------------------------------------
# Why did a scan fail?  Read-only: looks at the report, then bureau.log and
# orakle.log around the run, and turns the error into one plain line.
_ERR_RE = re.compile(r"\b([A-Z][A-Za-z]*(?:Error|Exception|Timeout)):\s*(.+)")
_ERR_FILE_RE = re.compile(r'File "([^"]+)", line (\d+), in (\w+)')

_NOISE_RE = re.compile(r"clipboard|pyperclip|connector class|missing required configuration|mcp_clients|health_monitor", re.I)

_FAIL_HINTS = [  # (pattern on the raw error, plain one-liner)
    (r"No Orakle servers available",
     "Orakle (the skill server) wasn't answering because it was restarting, so the step couldn't reach it. "
     "On a busy machine this usually means the CPU or memory was overloaded; usually fine next run"),
    (r"must be str, bytes or bytearray, not NoneType|JSONDecodeError|Expecting value",
     "the step got an empty answer from the step before it (often the screener's output), so it had nothing to read"),
    (r"abs\(\).*NoneType|unsupported operand.*NoneType|NoneType.*(?:<|>|float|round)",
     "a coin in the market data is missing a value (data problem at the provider, not your settings)"),
    (r"NoneType", "a value the step expected was missing (empty data or an empty answer)"),
    (r"subscription|nexus app|not licen[cs]ed|licen[cs]e (?:expired|required|invalid)",
     "Ataria's subscription isn't active on this machine: stop the scheduler, open Polaris and renew or confirm it, then restart"),
    (r"429|rate.?limit|too many requests", "the market data provider rate-limited the scan; usually fine next scan"),
    (r"timed? ?out|timeout", "a step took too long (slow market API or AI model); usually fine next scan"),
    (r"connection|refused|unreachable|name resolution|network", "couldn't reach a service (internet, Orakle or the exchange)"),
    (r"401|403|unauthori[sz]ed|forbidden|licen[cs]e", "login/licence problem: check the Ataria licence and API keys"),
    (r"insufficient|margin", "not enough margin for the order"),
    (r"abort|cancell?ed by user|stopped", "stopped by hand (stop ai steps)"),
    (r"model|llm|provider|context length|overloaded", "the AI model failed (provider error or overloaded); usually fine next scan"),
    (r"json|decode|parse", "a step returned output that couldn't be read"),
]


def _log_lines_between(log: Path, t0: datetime, t1: datetime, max_bytes: int = 3_000_000) -> List[str]:
    try:
        with open(log, "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - max_bytes))
            lines = fh.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []
    out, inside = [], False
    for ln in lines:
        m = _LOG_TS.match(ln)
        if m:
            try:
                t = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
                inside = t0 <= t <= t1
            except ValueError:
                pass
        if inside:
            out.append(ln)
    return out


def _missing_change_coins(top: int = 80) -> List[str]:
    """Coins near the top of CoinGecko with no 24h change (what crashed the screener on 19 Oct 2026)."""
    data, _err = _http_json("https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd"
                            f"&order=market_cap_desc&per_page={top}&page=1", timeout=8)
    if not isinstance(data, list):
        return []
    return [f"{str(c.get('symbol') or c.get('id')).upper()} (#{c.get('market_cap_rank')})" for c in data
            if isinstance(c, dict) and c.get("price_change_percentage_24h") is None][:4]


def diagnose_failure(report: Path, run: Dict[str, Any]) -> Dict[str, Any]:
    """{why, step, error, where, coins} for a failed run. Never raises."""
    out: Dict[str, Any] = {"step": next((s for s, v in (run.get("steps") or {}).items() if v == "failed"), None)}
    raw: Optional[str] = None
    where: Optional[str] = None
    try:
        txt = report.read_text(encoding="utf-8", errors="replace")
        errs = _ERR_RE.findall(txt)
        if errs:
            raw = f"{errs[-1][0]}: {errs[-1][1].strip()}"
    except Exception:
        txt = ""
    try:
        t0 = datetime.fromisoformat(str(run.get("started"))).astimezone().replace(tzinfo=None) - timedelta(seconds=5)
    except Exception:
        t0 = datetime.fromtimestamp(report.stat().st_mtime) - timedelta(minutes=30)
    t1 = datetime.fromtimestamp(report.stat().st_mtime) + timedelta(seconds=30)
    logs = _reports_dir().parent.parent
    for name in ("orakle.log", "bureau.log"):
        lines = _log_lines_between(logs / name, t0, t1)
        for i in range(len(lines) - 1, -1, -1):
            m = _ERR_RE.search(lines[i])
            if not m or "Traceback" in lines[i] or _NOISE_RE.search(lines[i]):
                continue
            if raw is None or "500" in raw or "status" in raw.lower():
                raw = f"{m.group(1)}: {m.group(2).strip()}"
            for back in range(i, max(-1, i - 40), -1):
                fm = _ERR_FILE_RE.search(lines[back])
                if fm:
                    where = f"{Path(fm.group(1)).name.strip('<>')} line {fm.group(2)}, in {fm.group(3)}"
                    break
            break
        if raw and where:
            break
    # Orakle restarting mid-run is the commonest guardian/scan failure on a busy machine. Its startup writes unrelated
    # errors (clipboard, connectors) into the same minute, so detect it first and don't let that noise win.
    orakle_down = False
    restart_at = None
    try:
        blines = _log_lines_between(logs / "bureau.log", t0, t1)
        if any("No Orakle servers available" in ln for ln in blines) or "No Orakle servers available" in txt:
            orakle_down = True
            raw, where = "Error: No Orakle servers available", None
            for ln in _log_lines_between(logs / "orakle.log", t0, t1 + timedelta(seconds=120)):
                if "Starting Orakle development server" in ln:
                    restart_at = ln[11:19]
                    break
    except Exception:
        pass
    if raw is None:
        raw = run.get("failure")
    out["error"] = (raw or "")[:240] or None
    out["where"] = where
    hint = None
    for pat, plain in _FAIL_HINTS:
        if raw and re.search(pat, raw, re.I):
            hint = plain
            break
    if hint and hint.startswith("a coin") and run.get("steps") and out["step"] in (None, "screener"):
        age_h = (datetime.now() - t1).total_seconds() / 3600
        if age_h < 6:  # market data only means something while it is fresh
            coins = _missing_change_coins()
            if coins:
                out["coins"] = coins
                hint = f"{', '.join(coins)} has no 24h price change in the market data, so the screener crashed (provider data problem, not your settings)"
    step = (out["step"] or "").replace("_", " ")
    if orakle_down and hint:
        extra = f" (Orakle came back at {restart_at})" if restart_at else ""
        try:
            import os
            l1, cores = os.getloadavg()[0], (os.cpu_count() or 1)
            if l1 > 1.5 * cores:
                extra += f". The machine is overloaded right now: load {l1:.0f} on {cores} cores"
        except Exception:
            pass
        hint += extra
        out["restart"] = restart_at
    if hint:
        out["why"] = (f"{step}: " if step else "") + hint
    elif raw:
        out["why"] = (f"{step}: " if step else "") + raw[:160]
    else:
        out["why"] = (f"{step} step failed" if step else "failed") + " (no error text found in the report or logs)"
    return out


def update_run_log(reports: Path, plan: str) -> List[Dict[str, Any]]:
    path = _run_log_path()
    try:
        log = json.loads(path.read_text())
        if log.get("version") != RUN_LOG_VERSION:
            raise ValueError("old format")
    except Exception:
        log = {"version": RUN_LOG_VERSION, "runs": {}}
    runs: Dict[str, Any] = log.setdefault("runs", {})
    changed = False
    try:
        files = sorted(f for f in reports.iterdir() if (m := _REPORT_RE.match(f.name)) and m.group("plan") == plan)
    except Exception:
        files = []
    for f in files:
        if f.name in runs:
            continue
        try:
            runs[f.name] = parse_trading_report(f)
        except Exception as e:  # keep going; record the failure so it isn't retried every minute
            runs[f.name] = {"file": f.name, "parse_error": str(e)[:200]}
        changed = True
    for r in runs.values():      # which Ataria made each scan (set once, so later updates don't relabel old scans)
        if isinstance(r, dict) and r.get("started") and "ataria" not in r and not r.get("parse_error"):
            era = _ataria_era(_iso_ms(r.get("started")))
            if era:
                r["ataria"] = era
                ver, at = _ataria_install()
                started = _iso_ms(r.get("started"))
                # only claim the exact version for scans made after that version was installed
                if ver and at and started and started >= at:
                    r["ataria_v"] = str(ver)
                changed = True
    # runs logged before the full screener metrics were kept: read them back from the saved reports, a batch at a time
    old = [r for r in runs.values() if not r.get("mx") and not r.get("parse_error") and r.get("candidates")]
    for r in sorted(old, key=lambda r: r.get("started") or "", reverse=True)[:40]:
        try:
            _enrich_run(r, reports / r["file"])
        except Exception:  # noqa: BLE001
            pass
        r["mx"] = 1      # also when the report is gone: there is nothing more to learn about that run
        changed = True
    # scans logged before the Needs Review reasons were kept: read them back from the saved reports
    nr_old = [r for r in runs.values() if not r.get("nr") and not r.get("parse_error") and r.get("candidates")]
    for r in sorted(nr_old, key=lambda r: r.get("started") or "", reverse=True)[:40]:
        try:
            nrw = _needs_review_why((reports / r["file"]).read_text(encoding="utf-8", errors="replace"))
            for c in r.get("candidates") or []:
                if c.get("tier") == "needs_review" and nrw.get(c.get("coin")):
                    c["nr_why"] = nrw[c["coin"]]
        except Exception:  # noqa: BLE001  the report may be gone; nothing more to learn either way
            pass
        r["nr"] = 1
        changed = True
    # what price did after each block: a few coins per refresh, so it settles over a handful of runs
    try:
        if _gate_forward(list(runs.values())):
            changed = True
    except Exception as e:  # noqa: BLE001  never let a candle fetch break the run log
        logger.warning("trading lab: forward moves failed: %s", e)
    # the coins thrown out before the shortlist, which nothing else in the lab can see
    try:
        if deep_gate_check(log.setdefault("deep", {}), list(runs.values())):
            changed = True
    except Exception as e:  # noqa: BLE001
        logger.warning("trading lab: deep gate check failed: %s", e)
    # explain recent failed runs once (also ones logged before this feature existed)
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()
    todo = [r for r in runs.values() if r.get("ok") is False and "diag" not in r and not r.get("parse_error")
            and str(r.get("started") or "") >= cutoff[:10]]
    for r in sorted(todo, key=lambda r: r.get("started") or "")[-3:]:
        try:
            r["diag"] = diagnose_failure(reports / r["file"], r)
        except Exception as e:  # noqa: BLE001
            r["diag"] = {"why": None, "error": f"could not check: {str(e)[:120]}"}
        changed = True
    if len(runs) > RUN_LOG_MAX:
        for k in sorted(runs, key=lambda k: runs[k].get("started") or "")[:-RUN_LOG_MAX]:
            del runs[k]
        changed = True
    if changed:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(log, separators=(",", ":")))
            tmp.replace(path)
        except Exception as e:
            logger.warning("trading lab: could not save run log: %s", e)
    return sorted((r for r in runs.values() if not r.get("parse_error")), key=lambda r: r.get("started") or "")


def watch_history(runs: List[Dict[str, Any]]) -> Dict[str, Any]:
    coins: Dict[str, Dict[str, Any]] = {}

    def rec(c: str) -> Dict[str, Any]:
        return coins.setdefault(c, {"coin": c, "watched": 0, "shortlisted": 0, "traded": 0, "considered": 0,
                                    "max_interest": None, "_isum": 0.0, "_in": 0, "actionable": 0,
                                    "first_seen": None, "last_seen": None, "directions": {}, "longest_streak": 0,
                                    "_streak": 0})

    last_dir: Dict[str, str] = {}
    for r in runs:
        t = r.get("started")
        wb = {w["coin"]: w for w in r.get("workbook") or [] if w.get("coin")}
        for c, w in wb.items():  # screener-only lists carry no direction: reuse the last known one
            if w.get("direction"):
                last_dir[c] = w["direction"]
            elif c in last_dir:
                w = wb[c] = dict(w, direction=last_dir[c])
        cl = [c for c in r.get("candidates") or [] if c.get("coin")]
        sl = {c["coin"] for c in cl if c.get("tier") in ("actionable", "moderate")}
        for c in cl:
            e = rec(c["coin"])
            iv = c.get("interest")
            if isinstance(iv, (int, float)) and iv > 0:
                e["max_interest"] = iv if e["max_interest"] is None else max(e["max_interest"], iv)
                e["_isum"] += iv
                e["_in"] += 1
            if c.get("tier") == "actionable":
                e["actionable"] += 1
        for c in set(wb) | {x["coin"] for x in cl} | {d["coin"] for d in r.get("decisions") or []}:
            e = rec(c)
            e["first_seen"] = e["first_seen"] or t
            e["last_seen"] = t
        for c, w in wb.items():
            e = rec(c)
            e["watched"] += 1
            d = (w.get("direction") or "").upper()
            if d:
                e["directions"][d] = e["directions"].get(d, 0) + 1
        for c in sl:
            rec(c)["shortlisted"] += 1
        for d in r.get("decisions") or []:
            e = rec(d["coin"])
            e["considered"] += 1
            if d.get("entered"):
                e["traded"] += 1
            if d.get("direction"):
                k = d["direction"].upper()
                e["directions"][k] = e["directions"].get(k, 0) + 1
        for c, e in coins.items():
            e["_streak"] = e["_streak"] + 1 if c in wb else 0
            e["longest_streak"] = max(e["longest_streak"], e["_streak"])
    latest = runs[-1] if runs else {}
    now_watch = {w["coin"] for w in latest.get("workbook") or []}
    out = []
    for e in coins.values():
        e["watching_now"] = e["coin"] in now_watch
        e["current_streak"] = e.pop("_streak")
        n_i, s_i = e.pop("_in"), e.pop("_isum")
        e["avg_interest"] = round(s_i / n_i, 2) if n_i else None
        out.append(e)
    out.sort(key=lambda e: (-e["watched"], -e["shortlisted"], e["coin"]))
    envs: Dict[str, int] = {}
    for r in runs:
        if r.get("environment"):
            envs[r["environment"]] = envs.get(r["environment"], 0) + 1
    return {"coins": out, "runs": len(runs), "since": runs[0].get("started") if runs else None,
            "runs_with_ai": sum(1 for r in runs if (r.get("steps") or {}).get("entry_analyst") == "ran"),
            "decisions": sum(len(r.get("decisions") or []) for r in runs),
            "entries": sum(1 for r in runs for d in r.get("decisions") or [] if d.get("entered")),
            "environments": envs}


# ---------------------------------------------------------------------------
# Equity log (from the guardian's 15-minute checks) + coin heat map (from the run log)
# ---------------------------------------------------------------------------
EQUITY_LOG_VERSION = 1
EQUITY_LOG_MAX = 12000  # ~4 months at one check every 15 min


def _report_time(name: str) -> Optional[str]:
    m = _REPORT_RE.match(name)
    if not m:
        return None
    try:
        return datetime.strptime(m.group("ts"), "%Y%m%d_%H%M").astimezone().isoformat(timespec="minutes")
    except ValueError:
        return None


def update_equity_log(reports: Path, plans: List[str], max_new: int = 2000) -> List[Dict[str, Any]]:
    """Equity, 24h P&L and position count from every guardian report, parsed once and kept on disk."""
    path = Path(get_data_dir()) / OUTPUT_SUBDIR / "equity_log.json"
    try:
        log = json.loads(path.read_text())
        if log.get("version") != EQUITY_LOG_VERSION:
            raise ValueError("old format")
    except Exception:
        log = {"version": EQUITY_LOG_VERSION, "seen": {}, "points": []}
    seen: Dict[str, int] = log.setdefault("seen", {})
    pts: List[Dict[str, Any]] = log.setdefault("points", [])
    try:
        files = sorted((f for f in reports.iterdir()
                        if (m := _REPORT_RE.match(f.name)) and m.group("plan") in plans and f.name not in seen),
                       key=lambda f: f.name.rsplit("-", 2)[-2])
    except Exception:
        files = []
    for f in files[-max_new:] if len(files) > max_new and not pts else files[:max_new]:
        seen[f.name] = 1
        g = (_parse_report(f).get("guardian") or {})
        if g.get("equity") is None:
            continue
        pts.append({"t": _report_time(f.name), "eq": round(float(g["equity"]), 2),
                    "pnl": g.get("pnl_pct"), "pos": g.get("positions") or 0, "ord": g.get("orders") or 0,
                    "act": g.get("action_kinds") or [], "trip": bool(g.get("breaker_tripped"))})
    if files:
        pts.sort(key=lambda p: p.get("t") or "")
        if len(pts) > EQUITY_LOG_MAX:
            del pts[:-EQUITY_LOG_MAX]
        if len(seen) > EQUITY_LOG_MAX * 2:
            keep = sorted(seen, key=lambda n: n.rsplit("-", 2)[-2])[-EQUITY_LOG_MAX:]
            log["seen"] = {k: 1 for k in keep}
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(log, separators=(",", ":")))
            tmp.replace(path)
        except Exception as e:
            logger.warning("trading lab: could not save equity log: %s", e)
    return pts


def _latest_equity(items: Any) -> Optional[float]:
    """The account's balance now, for sizing the pretend positions: the guardian's latest check (every 15 minutes), else
    the balance saved with the newest followed coin of any interest score."""
    try:
        pts = json.loads((Path(get_data_dir()) / OUTPUT_SUBDIR / "equity_log.json").read_text()).get("points") or []
        for pt in reversed(pts[-50:]):
            at = datetime.fromisoformat(pt["t"]) if pt.get("t") else None
            if pt.get("eq") and at and datetime.now().astimezone() - at < timedelta(hours=48):
                return float(pt["eq"])
    except Exception:  # noqa: BLE001
        pass
    known = [i for i in items if i.get("equity")]
    return max(known, key=lambda i: i.get("t0") or 0)["equity"] if known else None


def equity_series(pts: List[Dict[str, Any]], days: int = 30, max_points: int = 600) -> Dict[str, Any]:
    """Thin the log for the chart; always keep points where positions/orders change or the guardian acted."""
    if not pts:
        return {"points": [], "days": days}
    cutoff = (datetime.now().astimezone() - timedelta(days=days)).isoformat(timespec="minutes")
    sel = [p for p in pts if (p.get("t") or "") >= cutoff] or pts[-max_points:]
    if len(sel) > max_points:
        step = len(sel) / max_points
        keep = {int(i * step) for i in range(max_points)} | {len(sel) - 1}
        prev = None
        for i, p in enumerate(sel):
            sig = (p.get("pos"), p.get("ord"))
            if prev is not None and (sig != prev or p.get("act") or p.get("trip")):
                keep.add(i)
            prev = sig
        sel = [sel[i] for i in sorted(keep)]
    return {"points": sel, "days": days, "first": pts[0].get("t"), "total_checks": len(pts)}


def heat_map(runs: List[Dict[str, Any]], scans: int = 30) -> Dict[str, Any]:
    """Coins x recent scans, each cell = screener interest (+ tier / watched), for the lab's heat map."""
    rs = runs[-scans:]
    cols = [{"t": r.get("started"), "env": r.get("environment"), "ai": (r.get("steps") or {}).get("entry_analyst") == "ran",
             "passed": (r.get("coverage") or {}).get("passed_filter")} for r in rs]
    rows: Dict[str, Dict[str, Any]] = {}
    for j, r in enumerate(rs):
        wb = {w.get("coin") for w in r.get("workbook") or []}
        dec = {d.get("coin"): d for d in r.get("decisions") or []}
        seen = set()
        for c in r.get("candidates") or []:
            coin = c.get("coin")
            if not coin:
                continue
            seen.add(coin)
            row = rows.setdefault(coin, {"coin": coin, "cells": [None] * len(rs)})
            d = dec.get(coin)
            row["cells"][j] = {"i": c.get("interest"), "tier": c.get("tier"), "w": coin in wb,
                               "dir": c.get("dir"), "why": c.get("reason"),
                               "trade": (d or {}).get("entered"), "score": (d or {}).get("score"),
                               "bos_ok": c.get("bos_ok"), "chop": c.get("chop"), "hostile": c.get("hostile")}
        for coin in wb - seen:
            row = rows.setdefault(coin, {"coin": coin, "cells": [None] * len(rs)})
            row["cells"][j] = {"i": None, "tier": None, "w": True}
    out = []
    for row in rows.values():
        vals = [c["i"] for c in row["cells"] if c and isinstance(c.get("i"), (int, float))]
        last = row["cells"][-1] if row["cells"] else None
        recent = [c["i"] for c in row["cells"][-3:] if c and isinstance(c.get("i"), (int, float))]
        older = [c["i"] for c in row["cells"][-6:-3] if c and isinstance(c.get("i"), (int, float))]
        row["now"] = last.get("i") if last else None
        row["max"] = max(vals) if vals else None
        row["trend"] = round(sum(recent) / len(recent) - sum(older) / len(older), 2) if recent and older else None
        row["watched_now"] = bool(last and last.get("w"))
        out.append(row)
    out.sort(key=lambda r: (r["now"] is None, -(r["now"] or 0), -(r["max"] or 0), r["coin"]))
    grey = _num_or(_cfg_get("skills.nexus.khromalabs.ataria.crypto.screener.choppiness_breaker.grey_zone_threshold")) or 50.0
    hard = _num_or(_cfg_get("skills.nexus.khromalabs.ataria.crypto.screener.choppiness_breaker.hard_block_threshold")) or 60.0
    return {"cols": cols, "rows": out[:24], "more": max(0, len(out) - 24), "chop_grey": grey, "chop_hard": hard}


# ---------------------------------------------------------------------------
# Trade journal (groundwork for a future "learning" tab)
# For every AI decision we keep the full context at decision time, so trade
# outcomes can later be linked to WHY the trade was taken, even after Bureau
# reports are cleaned up. Also records every change to the plan / wizard
# settings (the future change log). Read-only towards everything else.
# ---------------------------------------------------------------------------
JOURNAL_VERSION = 1
JOURNAL_MAX = 5000
_JOURNAL_SETTINGS_CHECK = {"t": 0.0}


def _journal_path() -> Path:
    return Path(get_data_dir()) / OUTPUT_SUBDIR / "trade_journal.json"


def _cap(t: Optional[str], n: int) -> Optional[str]:
    if not t:
        return t
    return t if len(t) <= n else t[:n] + "\n...[truncated]"


def _coin_block(txt: str, coin: str) -> Optional[str]:
    """The screener's full text block for one coin (key levels, regime, hostility, signal)."""
    i = txt.find("## Market Screening Report")
    if i < 0:
        return None
    body = txt[i:]
    hdrs = list(_COIN_HDR.finditer(body))
    for k, h in enumerate(hdrs):
        if h.group(1).lower() == coin:
            end = hdrs[k + 1].start() if k + 1 < len(hdrs) else body.find("\n_", h.end())
            return body[h.start(): end if end > 0 else h.end() + 3000].strip()
    return None


def _analyst_block(ea_txt: str, coin: str) -> Optional[str]:
    for blk in re.split(r"\n(?=\**\s*ASSET:)", "\n" + (ea_txt or "")):
        m = re.match(r"\**\s*ASSET:\s*\**\s*([A-Za-z0-9/._-]+)", blk.strip())
        if m and m.group(1).split("/")[0].lower() == coin:
            return blk.strip()
    return None


def journal_capture(path: Path, run: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Full decision context for every AI decision in one trading report."""
    try:
        txt = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return []
    _o, ea_txt = _step_answer(txt, "entry_analyst")
    ea_blk = _step_block(txt, "entry_analyst") or ""
    news = {}
    for st in ("news_researcher", "asset_news_researcher"):
        if (run.get("steps") or {}).get(st) == "ran":
            _n, nt = _step_answer(txt, st)
            news[st] = _cap(nt, 4000)
    cands = {c["coin"]: c for c in run.get("candidates") or []}
    out = []
    for d in run.get("decisions") or []:
        coin = d["coin"]
        a_txt = _analyst_block(ea_txt or "", coin) or ""
        num = lambda rx: (lambda m: _num_or(m.group(1).replace(",", "")) if m else None)(re.search(rx, a_txt, re.I))
        score = None
        try:
            score = float(str(d.get("score") or "").split("/")[0])
        except ValueError:
            pass
        thr = run.get("score_threshold")
        out.append({
            "key": f"{run.get('run_id') or path.stem}:{coin}", "report": path.name, "run_id": run.get("run_id"),
            "decided_at": run.get("started"), "coin": coin,
            "direction": (d.get("direction") or "").upper() or None, "timing": d.get("timing"),
            "entered": bool(d.get("entered")), "below_threshold": bool(d.get("below_threshold")),
            "score": score, "score_txt": d.get("score"), "threshold": thr,
            "tier": None if score is None or thr is None else ("OUTSTANDING" if score > thr else "GOOD" if score >= thr else "PASSED"),
            "planned": {"rr": d.get("rr"), "sl_text": _cap(d.get("sl"), 300),
                        "sl": num(r"SL rationale:\s*\$?([0-9.,]+)"),
                        "entry": num(r"(?:Entry(?: price| level| zone)?|Limit(?: price)?)\s*:\s*\$([0-9.,]+)"),
                        "target": num(r"(?<!R:R )(?:Take[- ]profit|TP\d?|Target(?: price)?)\s*:\s*\$([0-9.,]+)"),
                        "risk_pct": num(r"([0-9.]+)%\s*portfolio risk")},
            "signal_regime": d.get("regime"),
            "sentiment": (re.search(r"Sentiment Applied:\s*([^\n]+)", a_txt) or [None, None])[1],
            "screener": cands.get(coin),
            "screener_text": _cap(_coin_block(txt, coin), 3000),
            "market": {"environment": run.get("environment"), "env_reason": run.get("env_reason"),
                       "macro_chop": run.get("macro_chop"), "drive_pct": run.get("drive_pct"),
                       "coverage": run.get("coverage")},
            "account_equity": run.get("equity"),
            "analyst_text": _cap(a_txt, 4000),
            "analyst_step": _cap(ea_blk, 12000) if len(run.get("decisions") or []) and coin == run["decisions"][0]["coin"] else None,
            "news": news or None,
            "outcome": None,  # filled in later from Hyperliquid fills (learning tab)
        })
    return out


def _plan_vars_snapshot(plan: str) -> Optional[Dict[str, Any]]:
    f = _bureau_dir() / f"{plan}.yaml"
    if not f.exists():
        return None
    data, body, err, incs = _plan_body(f)
    if err:
        return None
    steps = data.get("steps") or {}
    if isinstance(steps, list):
        steps = {str(st.get("name", i)): st for i, st in enumerate(steps) if isinstance(st, dict)}
    models, params = {}, {}
    for name, st in steps.items():
        if not isinstance(st, dict):
            continue
        if (st.get("type") or "").lower() == "agent":
            models[name] = (st.get("blueprint") or {}).get("llm_providers")
        for pk, pv in (st.get("params") or {}).items():
            if not isinstance(pv, (dict, list)):
                params[f"{name}.{pk}"] = pv
    variables, _inc = _plan_variables(f, body, data, incs)
    return {"variables": variables, "models": models, "params": params}


def _config_snapshot() -> Dict[str, Any]:
    """The Ataria settings you have actually changed, flattened, for the change log. Only that subtree is
    read, and credential-shaped names are recorded as the fact that they changed, never as a value."""
    try:
        raw = yaml.safe_load((_config_dir() / "ainara.yaml").read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}
    node: Any = raw
    for part in ("skills", "nexus", "khromalabs", "ataria"):
        node = node.get(part) if isinstance(node, dict) else None
        if not isinstance(node, dict):
            return {}
    out: Dict[str, Any] = {}

    def walk(d: Dict[str, Any], trail: str) -> None:
        for k, v in d.items():
            path = f"{trail}.{k}" if trail else str(k)
            if isinstance(v, dict):
                walk(v, path)
            elif _SECRET_RE.search(str(k)):
                out[path] = "changed"
            else:
                out[path] = v

    walk(node, "")
    return out


def update_journal(reports: Path, plan: str, runs: List[Dict[str, Any]]) -> Dict[str, Any]:
    path = _journal_path()
    try:
        j = json.loads(path.read_text())
        if j.get("version") != JOURNAL_VERSION:
            raise ValueError("old format")
    except Exception:
        j = {"version": JOURNAL_VERSION, "entries": {}, "settings_history": []}
    ents: Dict[str, Any] = j.setdefault("entries", {})
    hist: List[Dict[str, Any]] = j.setdefault("settings_history", [])
    changed = False
    for r in runs:
        if not r.get("decisions"):
            continue
        keys = [f"{r.get('run_id') or Path(r.get('file', 'x')).stem}:{d['coin']}" for d in r["decisions"]]
        if all(k in ents for k in keys):
            continue
        f = reports / (r.get("file") or "")
        for e in journal_capture(f, r) if f.is_file() else []:
            if e["key"] not in ents:
                ents[e["key"]] = e
                changed = True
    # settings change log: check at most every 10 minutes
    now = datetime.now().timestamp()
    if now - _JOURNAL_SETTINGS_CHECK["t"] > 600 or not hist:
        _JOURNAL_SETTINGS_CHECK["t"] = now
        snap: Dict[str, Any] = {"plan": _plan_vars_snapshot(plan)}
        try:
            V, _src = resolve_wizard()
            snap["wizard"] = {k: v for k, v in V.items() if k != "atr_pct"}
        except Exception:
            pass
        snap["config"] = _config_snapshot()
        h = hashlib.sha1(json.dumps(snap, sort_keys=True, default=str).encode()).hexdigest()[:12]
        if not hist or hist[-1].get("hash") != h:
            prev = hist[-1].get("snapshot") if hist else None
            diff = []
            if prev:
                # four places a setting can move: the plan's variables, its step parameters, the wizard
                # values the lab scores, and any other Ataria setting you have changed in the wizard.
                sides = {
                    "plan": (lambda d: (d.get("plan") or {}).get("variables") or {}),
                    "plan step": (lambda d: (d.get("plan") or {}).get("params") or {}),
                    "wizard": (lambda d: d.get("wizard") or {}),
                    "your config": (lambda d: d.get("config") or {}),
                }
                for sect, pick in sides.items():
                    a, b = pick(prev), pick(snap)
                    for k in sorted(set(a) | set(b)):
                        if a.get(k) != b.get(k):
                            diff.append({"where": sect, "name": k, "from": a.get(k), "to": b.get(k)})
                if (prev.get("plan") or {}).get("models") != (snap.get("plan") or {}).get("models"):
                    diff.append({"where": "plan", "name": "models", "from": (prev.get("plan") or {}).get("models"),
                                 "to": (snap.get("plan") or {}).get("models")})
            hist.append({"at": datetime.now().astimezone().isoformat(timespec="seconds"), "hash": h,
                         "changes": diff, "snapshot": snap})
            changed = True
    if len(ents) > JOURNAL_MAX:
        for k in sorted(ents, key=lambda k: ents[k].get("decided_at") or "")[:-JOURNAL_MAX]:
            del ents[k]
    if changed:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(j, separators=(",", ":"), default=str))
            tmp.replace(path)
        except Exception as e:
            logger.warning("trading lab: could not save trade journal: %s", e)
    return {"decisions": len(ents), "entered": sum(1 for e in ents.values() if e.get("entered")),
            "settings_versions": len(hist), "since": min((e.get("decided_at") or "" for e in ents.values()), default=None) or None,
            "last_settings_change": hist[-1]["at"] if len(hist) > 1 else None}


# ---------------------------------------------------------------------------
# Shadow check: follow each AI decision's plan through the price that came after it. For a setup the AI passed on this
# answers "would it have worked?"; for one it took, "how far did it run for and against?". Public candles only (read-only).
# Results live in trade_shadow.json next to the journal, so the scheduler's journal writes are never touched.
# ---------------------------------------------------------------------------
SHADOW_FILL_H = 12.0      # a plan's entry has this long to be touched, otherwise "never filled"
SHADOW_HORIZON_H = 72.0   # then the plan has this long (from the decision) to reach its target or stop
_SHADOW_DONE = ("tp", "sl", "unfilled", "expired", "no_levels", "bad_levels")


def _shadow_path() -> Path:
    return Path(get_data_dir()) / OUTPUT_SUBDIR / "trade_shadow.json"


def _iso_ms(s: Optional[str]) -> Optional[int]:
    try:
        return int(datetime.fromisoformat(str(s)).timestamp() * 1000)
    except Exception:
        return None


def _candles(coin: str, start_ms: int, end_ms: int, interval: str = "15m") -> Optional[List[Dict[str, float]]]:
    try:
        raw = _hl_post({"type": "candleSnapshot", "req": {"coin": str(coin).upper(), "interval": interval,
                                                         "startTime": int(start_ms), "endTime": int(end_ms)}}, timeout=10.0)
    except Exception:  # noqa: BLE001
        return None
    out = []
    for c in raw or []:
        h, lo, cl = _num(c.get("h")), _num(c.get("l")), _num(c.get("c"))
        if h is not None and lo is not None and cl is not None:
            out.append({"t": int(c.get("t", 0)), "h": h, "l": lo, "c": cl, "o": _num(c.get("o")) if _num(c.get("o")) is not None else cl})
    out.sort(key=lambda c: c["t"])
    return out


def shadow_eval(e: Dict[str, Any], candles: List[Dict[str, float]], now_ms: int) -> Dict[str, Any]:
    """Did the decision's own plan (entry, stop, target) work out? Conservative: if a candle touches both the stop and
    the target, the stop counts first; the candle that fills the entry only counts against it."""
    pl = e.get("planned") or {}
    entry, sl, tp = _num(pl.get("entry")), _num(pl.get("sl")), _num(pl.get("target"))
    side = (e.get("direction") or "").upper()
    sign = 1 if side == "LONG" else -1 if side == "SHORT" else 0
    res: Dict[str, Any] = {"checked_at": now_ms}
    if not (entry and sl and tp and sign):
        return dict(res, status="no_levels")
    if not ((sl < entry < tp) if sign > 0 else (tp < entry < sl)):
        return dict(res, status="bad_levels")
    risk = abs(entry - sl)
    rr = abs(tp - entry) / risk
    t0 = _iso_ms(e.get("decided_at"))
    if not t0:
        return dict(res, status="no_levels")
    res["rr_planned"] = round(rr, 2)
    fill_t, mfe, mae, last_c, ambiguous = None, 0.0, 0.0, None, False
    for c in candles:
        if c["t"] <= t0:
            continue
        last_c = c["c"]
        fav = ((c["h"] - entry) if sign > 0 else (entry - c["l"])) / risk
        adv = ((entry - c["l"]) if sign > 0 else (c["h"] - entry)) / risk
        hit_sl = (c["l"] <= sl) if sign > 0 else (c["h"] >= sl)
        hit_tp = (c["h"] >= tp) if sign > 0 else (c["l"] <= tp)
        if fill_t is None:
            if not (c["l"] <= entry <= c["h"]):
                if c["t"] > t0 + SHADOW_FILL_H * 3_600_000:
                    return dict(res, status="unfilled")
                continue
            fill_t = c["t"]
            mae = max(mae, adv)
            if hit_sl:
                return dict(res, status="sl", fill_ms=fill_t, exit_ms=c["t"], r=-1.0, mfe_r=0.0, mae_r=round(max(mae, 1.0), 2), ambiguous=True)
            continue
        mfe, mae = max(mfe, fav), max(mae, adv)
        if hit_sl or hit_tp:
            if hit_sl and hit_tp:
                ambiguous = True
            st = "sl" if hit_sl else "tp"
            return dict(res, status=st, fill_ms=fill_t, exit_ms=c["t"], r=-1.0 if st == "sl" else round(rr, 2),
                        mfe_r=round(min(mfe, rr) if st == "tp" else mfe, 2), mae_r=round(max(mae, 1.0) if st == "sl" else mae, 2),
                        ambiguous=ambiguous)
    if fill_t is None:
        return dict(res, status="unfilled" if now_ms > t0 + SHADOW_FILL_H * 3_600_000 else "waiting")
    mtm = round(sign * (last_c - entry) / risk, 2) if last_c is not None else 0.0
    return dict(res, status="expired" if now_ms > t0 + SHADOW_HORIZON_H * 3_600_000 else "open", fill_ms=fill_t, r=mtm,
                mfe_r=round(mfe, 2), mae_r=round(mae, 2))


def _load_shadow() -> Dict[str, Any]:
    try:
        return json.loads(_shadow_path().read_text())
    except Exception:
        return {}


def update_shadow(max_calls: int = 10) -> Dict[str, Any]:
    """Run the shadow check for AI decisions that are not settled yet (newest first, a few exchange calls per run)."""
    try:
        ents = json.loads(_journal_path().read_text()).get("entries") or {}
    except Exception:
        return {"updated": 0, "note": "no journal on this machine"}
    sh = _load_shadow()
    now_ms = int(datetime.now().timestamp() * 1000)
    calls = changed = 0
    for key, e in sorted(ents.items(), key=lambda kv: kv[1].get("decided_at") or "", reverse=True):
        cur = sh.get(key)
        if cur and cur.get("status") in _SHADOW_DONE:
            continue
        if cur and now_ms - (cur.get("checked_at") or 0) < 9 * 60_000:
            continue
        res = shadow_eval(e, [], now_ms)
        if res["status"] not in ("no_levels", "bad_levels"):
            if calls >= max_calls:
                continue
            t0 = _iso_ms(e.get("decided_at")) or now_ms
            cs = _candles(e.get("coin") or "", t0 - 900_000, min(now_ms, t0 + int(SHADOW_HORIZON_H * 3_600_000)))
            calls += 1
            if cs is None:
                continue
            res = shadow_eval(e, cs, now_ms)
        sh[key] = res
        changed += 1
    if changed:
        try:
            path = _shadow_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(sh, separators=(",", ":")))
            tmp.replace(path)
        except Exception as ex:  # noqa: BLE001
            logger.warning("trading lab: could not save shadow results: %s", ex)
    return {"updated": changed, "exchange_calls": calls, "tracked": len(sh)}


# ---------------------------------------------------------------------------
# Watchlist: hypothetical positions for coins the screener rates highly (interest 8+) that the AI never planned.
# Nothing here places an order or touches an account: it follows public prices to see how a fixed, simple plan would have done.
# ---------------------------------------------------------------------------
PAPER_NEW_RESERVE = 4         # exchange calls held back from the position-update pass so that creating
                              # setups from new scans can never be starved by a large open book. Without this
                              # the update pass spends the whole budget, the candidate pass breaks before it
                              # advances `seen`, and the lab silently stops tracking anything new.
PAPER_MIN_INTEREST = 10.0    # the Watchlist's own lists and totals show coins from this interest up
PAPER_TRACK_MIN = 0.0        # followed from this interest up: every coin the screener analysed and gave a direction. That
                             # is what lets the cutoff above be judged, since a threshold can only be tested against
                             # observations on the other side of it, and it feeds the pattern search. It was briefly 10 to
                             # save replay work; that was a mistake, because the replay queue at line ~3972 already sorts
                             # interest >= PAPER_MIN_INTEREST ahead of everything else, so the coins that matter are never
                             # waiting behind the ones that do not. Raising this again buys nothing but a shorter tail.
PAPER_PATTERN_NEED = 100     # finished positions before a pattern is more than a lead
PAPER_ATR_MULT = 1.5         # stop = this many 4-hour ATRs from the entry
PAPER_RR = 2.0               # target = this many times the stop distance (2R)
PAPER_HORIZON_H = 336.0      # 14 days: a safety limit only. Real positions run until the stop or the target, so the lab does too;
                             # one that has hit neither after this long is "expired" (closed where it stood)
PAPER_RULES_V = 4            # 4 = shorts move their stop to entry at +1R (the routine's rule from 18 Dec)
PAPER_SHORT_BE_AT_R = 1.0    # a short's stop moves to entry (less the guardian's 0.1% buffer) once a 15-minute close is this many R in profit; None: off
PAPER_BE_BUFFER_PCT = 0.1    # the guardian's break-even buffer
#                              earlier: 3 = the 72 h close actually removed (2 set the horizon but shadow_eval still closed at 72 h)
PAPER_ALT_STARTS = (0.30, 0.40, 0.50)   # ladder variants tested side by side: break-even at this share of the way to the target
PAPER_REWIND_D = 3            # once, after the stale-position fix: scans this many days back are looked at again
PAPER_BACKFILL_D = 14        # on first run, also work through the scans of the last N days (flagged as from past scans)
PAPER_FEE_PCT = 0.045        # assumed cost of each side (entry and exit) as a percent of the position's value, a taker rate
PAPER_LATE_MIN = 60          # the "entered late" comparison: the same plan entered this many minutes after the scan
PAPER_LEVERAGE = 3           # shown on the order ticket (cross margin), the size comes from the risk, not the leverage
_PAPER_DONE = ("tp", "sl", "expired")
_LADDER_DONE = ("tp", "sl", "ladder", "expired")
_META_CACHE: Dict[str, Any] = {"t": 0.0, "d": {}}


# Ataria's trading log: what actually reached the exchange, as opposed to what the AI decided to do.
# Before the log was repaired it recorded only pre-trade-check rejections and silently dropped every
# execution, so a missing row proves nothing about anything older than the repair. A rejection row is
# trustworthy at any date; an absence is only meaningful after it.
#
# The repair date is read off the log rather than hardcoded, because it is the day this machine installed
# the fixed version, not a date in anyone's calendar: the broken writer could not store the environment
# marker, so the first row carrying one is the first row the repaired writer wrote.
TRADE_LOG_FIX_FALLBACK = "2026-12-01"
TRADE_LOG_WINDOW_MIN = 180   # a decision's order should reach the exchange within this long of the scan


def _trade_log_fix_day(log: List[Dict[str, Any]]) -> str:
    """The day this machine's trading log started recording properly, as YYYY-MM-DD."""
    marked = [r["at"][:10] for r in log if r.get("mode") and len(str(r.get("at") or "")) >= 10]
    return min(marked) if marked else TRADE_LOG_FIX_FALLBACK


def _order_outcome(e: Dict[str, Any], log: List[Dict[str, Any]]) -> Dict[str, Any]:
    """What became of one AI decision at the exchange.

    filled / rejected come from a matching row in Ataria's trading log. "unrecorded" means the decision
    predates the log repair, when executions were dropped silently -- absence proves nothing there. "none"
    means the log was recording by then and holds nothing for this coin, so no order was attempted."""
    if not e.get("entered"):
        return {"state": "not_asked"}
    if not _trade_log_path().exists():
        return {"state": "unrecorded"}   # a viewer machine has no trading log: say nothing rather than "no order"
    hit = _trade_log_match(e.get("decided_at"), e.get("coin") or "", log)
    if hit:
        return {"state": "filled" if hit["ok"] else "rejected", "why": hit["why"] or None,
                "at": hit["at"], "price": hit["price"], "mode": hit["mode"]}
    at = str(e.get("decided_at") or "")
    return {"state": "unrecorded" if at[:10] < _trade_log_fix_day(log) else "none"}


def _trade_log_path() -> Path:
    return Path(get_data_dir()) / "nexus" / ".data" / "khromalabs.ataria" / "trading_log.db"


def _trade_log(limit: int = 2000) -> List[Dict[str, Any]]:
    """Every recorded order attempt, newest last. Read-only: the lab never writes to Ataria's own store."""
    f = _trade_log_path()
    if not f.exists():
        return []
    rows: List[Dict[str, Any]] = []
    try:
        con = sqlite3.connect(f"file:{f}?mode=ro", uri=True, timeout=2.0)
        try:
            cur = con.execute(
                "select timestamp, trading_mode, action, coin_id, success, entry_json"
                " from trading_log order by id desc limit ?", (int(limit),))
            for ts, mode, action, coin, ok, ej in cur.fetchall():
                try:
                    e = json.loads(ej) if ej else {}
                except Exception:  # noqa: BLE001
                    e = {}
                par = e.get("params") if isinstance(e.get("params"), dict) else {}
                rows.append({
                    "at": str(ts or ""), "coin": str(coin or "").lower(),
                    "action": str(action or e.get("action") or ""),
                    "asked": str(e.get("requested_action") or ""),
                    "ok": bool(ok), "mode": mode or e.get("trading_mode"),
                    "why": str(e.get("error") or "")[:240],
                    "price": _num_or(par.get("price")), "sl": _num_or(par.get("stop_loss_price")),
                    "tp": _num_or(par.get("take_profit_price")),
                    "size_pct": _num_or(par.get("position_size_percentage"))})
        finally:
            con.close()
    except Exception as ex:  # noqa: BLE001
        logger.warning("trading lab: could not read the trading log: %s", ex)
        return []
    rows.reverse()
    return rows


def _trade_log_match(decided_at: Optional[str], coin: str, log: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The order attempt belonging to one AI decision: same coin, within a few hours after the scan.
    The log carries no scan id, so the coin and the clock are all there is to join on."""
    t0 = _iso_ms(decided_at)
    if not t0 or not coin:
        return None
    want, best = coin.lower(), None
    for r in log:
        if r["coin"] != want:
            continue
        t = _iso_ms(r["at"])
        if t is None or t < t0 - 60000 or t > t0 + TRADE_LOG_WINDOW_MIN * 60000:
            continue
        if best is None or t < (_iso_ms(best["at"]) or 0):
            best = r
    return best


def _paper_path() -> Path:
    return Path(get_data_dir()) / OUTPUT_SUBDIR / "paper_trades.json"


def _load_paper() -> Dict[str, Any]:
    try:
        d = json.loads(_paper_path().read_text())
        return d if isinstance(d, dict) and isinstance(d.get("items"), dict) else {"items": {}}
    except Exception:
        return {"items": {}}


def _save_paper(d: Dict[str, Any]) -> None:
    path = _paper_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, separators=(",", ":")))
    tmp.replace(path)
    _paper_daily_backup(path, d)


PAPER_BACKUP_KEEP = 14


def _paper_daily_backup(path: Path, d: Dict[str, Any]) -> None:
    """Keep one copy of the pretend-position history per day (the last PAPER_BACKUP_KEEP days) beside the live file.
    Never lets a backup problem stop the lab."""
    try:
        if not d.get("items"):
            return
        bdir = path.parent / "paper_backups"
        bdir.mkdir(parents=True, exist_ok=True)
        today = bdir / f"paper_trades_{datetime.now().strftime('%Y-%m-%d')}.json"
        if not today.exists():
            import shutil
            shutil.copy2(path, today)
            for old in sorted(bdir.glob("paper_trades_*.json"))[:-PAPER_BACKUP_KEEP]:
                old.unlink()
    except Exception:  # noqa: BLE001
        pass


def _hl_meta() -> Dict[str, Dict[str, Any]]:
    """name -> {sz: size decimals, maxlev} from Hyperliquid's public meta (cached for an hour)."""
    now = datetime.now().timestamp()
    if _META_CACHE["d"] and now - _META_CACHE["t"] < 3600:
        return _META_CACHE["d"]
    try:
        meta = _hl_post({"type": "meta"}, timeout=8.0)
        d = {str(u.get("name", "")).upper(): {"sz": int(u.get("szDecimals", 2)), "maxlev": u.get("maxLeverage")}
             for u in meta.get("universe", []) if not u.get("isDelisted")}
        if d:
            _META_CACHE.update(t=now, d=d)
    except Exception:  # noqa: BLE001
        pass
    return _META_CACHE["d"]


def _fmt_px(p: float, sz_dec: int = 2) -> str:
    """A price the exchange accepts: at most 5 significant figures and at most (6 - size decimals) decimals."""
    v = float(f"{p:.5g}")
    dec = max(0, 6 - sz_dec)
    v = round(v, dec)
    return f"{v:.{dec}f}".rstrip("0").rstrip(".") if dec else f"{v:.0f}"


def _atr4h(coin: str, t0_ms: int, n: int = 14) -> Optional[float]:
    cs = _candles(coin, t0_ms - (n + 3) * 4 * 3_600_000, t0_ms, "4h")
    if not cs:
        return None
    cs = [c for c in cs if c["t"] + 4 * 3_600_000 <= t0_ms]      # completed candles only
    if len(cs) < n // 2 + 1:
        return None
    trs = [max(c["h"] - c["l"], abs(c["h"] - p["c"]), abs(c["l"] - p["c"])) for p, c in zip(cs, cs[1:])]
    trs = trs[-n:]
    return sum(trs) / len(trs) if trs else None


def _paper_side(d: Any) -> Optional[str]:
    t = str(d or "").upper()
    if "SHORT" in t or "BEAR" in t:
        return "SHORT"
    if "LONG" in t or "BULL" in t:
        return "LONG"
    return None


def _paper_blockers(c: Dict[str, Any]) -> List[str]:
    out = []
    if c.get("bos_ok") is False:
        out.append("no fresh breakout")
    if c.get("hostile"):
        out.append("stop-hostile")
    ch = c.get("chop")
    if isinstance(ch, (int, float)) and ch >= 50:
        out.append(f"chop {ch:.0f}")
    if not out:
        out.append(str(c.get("tier") or "not ready").replace("_", " "))
    return out


def _ataria_install() -> Tuple[Optional[str], Optional[int]]:
    """The installed Ataria version and when it was installed (the manifest's modification time)."""
    f = Path.home() / ".local" / "state" / "ainara" / "nexus" / ".apps" / "khromalabs.ataria" / "nexus.json"
    try:
        v = (json.loads(f.read_text()).get("manifest") or {}).get("version")
        return (str(v) if v else None), int(f.stat().st_mtime * 1000)
    except Exception:  # noqa: BLE001
        return None, None


def _ataria_era(started_ms: Optional[int]) -> Optional[str]:
    """'0.4 or later' / 'before 0.4' for a scan, judged by when the installed version arrived. Kept on each run once set,
    so a later update does not relabel older scans."""
    v, at = _ataria_install()
    if not v or not at or not started_ms:
        return None
    try:
        major = tuple(int(x) for x in re.findall(r"\d+", v)[:2])
    except Exception:  # noqa: BLE001
        return None
    if major < (0, 4):
        return "before 0.4"
    return "0.4 or later" if started_ms >= at else "before 0.4"


def _paper_run_metrics(r: Dict[str, Any]) -> Dict[str, Any]:
    """The market's state at the scan a position came from, and the Ataria version behind the scan."""
    mc = r.get("macro") or {}
    out = {"bias": mc.get("score"), "drive": r.get("drive_pct"), "macro_dir": str(mc.get("direction") or "").lower() or None,
           "ataria": r.get("ataria"), "ataria_v": r.get("ataria_v")}
    return {k: v for k, v in out.items() if v is not None}


# what to look at when asking what the winners had in common: (key, plain name, kind, how to read it off a position)
def _pm(k: str):
    return lambda it: (it.get("m") or {}).get(k)


def _agrees(word_of) -> Any:
    def f(it: Dict[str, Any]) -> Optional[str]:
        w = str(word_of(it) or "").lower()
        up, dn = any(x in w for x in ("bull", "long", "up")), any(x in w for x in ("bear", "short", "down"))
        if not (up or dn):
            return "neutral" if w else None
        return "agrees with the trade" if (up and it.get("dir") == "LONG") or (dn and it.get("dir") == "SHORT") else "against the trade"
    return f


def _yn(get, yes: str, no: str) -> Any:
    return lambda it: None if get(it) is None else (yes if get(it) else no)


def _signed(get) -> Any:
    def f(it: Dict[str, Any]) -> Optional[float]:
        v = get(it)
        return None if v is None else (v if it.get("dir") == "LONG" else -v)
    return f


_PATTERN_METRICS: List[Tuple[str, str, str, Any]] = [
    ("interest", "Screener interest score", "num", lambda it: it.get("interest")),
    ("bos", "Fresh breakout", "cat", _yn(lambda it: (it.get("m") or {}).get("bos_ok"), "fresh breakout", "no fresh breakout")),
    ("hostility", "Stop hostility", "cat", _pm("hostility")),
    ("aex_atr", "Expected adverse move (ATR)", "num", _pm("aex_atr")),
    ("er", "Efficiency ratio (how straight price moves)", "num", _pm("er")),
    ("range_atr", "Range to ATR ratio", "num", _pm("range_atr")),
    ("chop", "Choppiness", "num", _pm("chop")),
    ("adx", "Trend strength (ADX)", "num", _pm("adx")),
    ("regime", "Regime", "cat", _pm("regime")),
    ("htf", "Higher-timeframe regime", "cat", _pm("htf")),
    ("bias", "4-hour market bias", "cat", _agrees(_pm("bias"))),
    ("bias_conf", "4-hour bias confidence (%)", "num", _pm("bias_conf")),
    ("macd", "MACD on the 4-hour", "cat", _agrees(_pm("macd"))),
    ("rsi", "RSI (14)", "num", _pm("rsi")),
    ("vol_x", "Last candle's volume against average", "num", _pm("vol_x")),
    ("atr_pct", "ATR as a share of price (%)", "num", _pm("atr_pct")),
    ("atr_pctile", "ATR percentile", "num", _pm("atr_pctile")),
    ("chg_dir", "24-hour move in the trade's direction (%)", "num", _signed(_pm("chg24"))),
    ("funding_dir", "Funding this side pays (%)", "num", _signed(_pm("funding"))),
    ("oi_mcap", "Open interest to market cap (%)", "num", _pm("oi_mcap")),
    ("mcap_b", "Market cap ($ billion)", "num", _pm("mcap_b")),
    ("room_atr", "Room to the next level ahead (ATR)", "num", lambda it: (it.get("m") or {}).get("res_atr" if it.get("dir") == "LONG" else "sup_atr")),
    ("back_atr", "Distance to the level behind (ATR)", "num", lambda it: (it.get("m") or {}).get("sup_atr" if it.get("dir") == "LONG" else "res_atr")),
    ("overextended", "Overextended", "cat", _yn(_pm("overextended"), "overextended", "not overextended")),
    ("side", "Direction", "cat", lambda it: str(it.get("dir") or "").lower() or None),
    ("tier", "Screener tier", "cat", lambda it: str(it.get("tier") or "").replace("_", " ") or None),
    ("macro", "Market trend", "cat", _agrees(lambda it: (it.get("mr") or {}).get("macro_dir"))),
    ("drive", "Market drive (%)", "num", lambda it: (it.get("mr") or {}).get("drive")),
    ("env", "Market environment", "cat", lambda it: str(it.get("env") or "").replace("_", " ").lower() or None),
    ("host_margin", "Stop hostility margin (%)", "num", _pm("host_margin")),
    ("retest", "Retest entry", "cat", lambda it: "retest" if (it.get("m") or {}).get("retest") else
        ("not a retest" if (it.get("mr") or {}).get("ataria") == "0.4 or later" else None)),
    ("ataria", "Ataria version at the scan", "cat", lambda it: (it.get("mr") or {}).get("ataria")),
    ("ataria_v", "Exact Ataria version at the scan", "cat", lambda it: (it.get("mr") or {}).get("ataria_v")),
]


def _paper_result_r(it: Dict[str, Any]) -> Optional[float]:
    """A finished position's result in R, as the guardian ladder would have closed it (the fixed rule for old ones without it)."""
    res = it.get("res") or {}
    lad = res.get("ladder") or {}
    if lad.get("status") in _LADDER_DONE and isinstance(lad.get("r"), (int, float)):
        return float(lad["r"])
    if not lad and it.get("status") in _PAPER_DONE and isinstance(res.get("r"), (int, float)):
        return float(res["r"])
    return None


PAPER_CHECK_MIN_OLD = 12      # older positions needed to pick a leading group
PAPER_CHECK_MIN_NEW = 8       # newer positions needed to test it


def _holdback(vals: List[Tuple[Any, float, int]], kind: str) -> Optional[Dict[str, Any]]:
    """Pick the better side using only the older 60% of the finished positions (by scan time), then test that same side,
    with the same cut, on the newer 40% the pick never saw. vals = (value, result in R, scan time)."""
    vals = sorted(vals, key=lambda x: x[2])
    k = int(len(vals) * 0.6)
    old, new = vals[:k], vals[k:]
    if len(old) < PAPER_CHECK_MIN_OLD or len(new) < PAPER_CHECK_MIN_NEW:
        return None

    def avg(rs: List[float]) -> Optional[float]:
        return sum(rs) / len(rs) if rs else None

    if kind == "num":
        nums = sorted(float(v) for v, _, _ in old)
        med = nums[len(nums) // 2]
        side = lambda v: float(v) >= med  # noqa: E731
        o_hi, o_lo = [r for v, r, _ in old if side(v)], [r for v, r, _ in old if not side(v)]
        if len(o_hi) < 3 or len(o_lo) < 3:
            return None
        best_hi = avg(o_hi) >= avg(o_lo)
        pick = lambda v: side(v) == best_hi  # noqa: E731
        cut = f"{med:.0f}" if abs(med) >= 20 else f"{med:.1f}" if abs(med) >= 2 else f"{med:.2f}" if abs(med) >= 0.1 else f"{med:.4f}"
        label = f"{cut} or more" if best_hi else f"under {cut}"
        o_best, o_rest = (o_hi, o_lo) if best_hi else (o_lo, o_hi)
    else:
        by: Dict[str, List[float]] = {}
        for v, r, _ in old:
            by.setdefault(str(v), []).append(r)
        cands = [(kk, rs) for kk, rs in by.items() if len(rs) >= 3]
        if len(cands) < 1 or len(by) < 2:
            return None
        label, o_best = max(cands, key=lambda kv: sum(kv[1]) / len(kv[1]))
        o_rest = [r for kk, rs in by.items() if kk != label for r in rs]
        if not o_rest:
            return None
        pick = lambda v: str(v) == label  # noqa: E731
    n_best, n_rest = [r for v, r, _ in new if pick(v)], [r for v, r, _ in new if not pick(v)]
    out = {"label": label, "n_old": len(old), "n_new": len(new), "old_best": round(avg(o_best), 2), "old_rest": round(avg(o_rest), 2),
           "new_n_best": len(n_best), "new_n_rest": len(n_rest)}
    if len(n_best) < 3 or len(n_rest) < 3:
        out["state"] = "untested"
        return out
    ab, ar = avg(n_best), avg(n_rest)
    out.update({"new_best": round(ab, 2), "new_rest": round(ar, 2)})
    out["state"] = "holds" if (ab > ar and ab > 0) else "fades"
    return out


def _paper_patterns(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """For each thing the screener measured: split the finished positions in two (or by label) and compare how they did.
    It describes the past and is honest about how little a small sample says; it never claims a rule."""
    fin = [(it, r) for it in items for r in [_paper_result_r(it)] if r is not None]
    n_all = len(fin)

    def stat(rs: List[float]) -> Dict[str, Any]:
        n = len(rs)
        avg = sum(rs) / n
        var = sum((x - avg) ** 2 for x in rs) / (n - 1) if n > 1 else 0.0
        return {"n": n, "wins": sum(1 for x in rs if x > 0), "avg_r": round(avg, 2), "sum_r": round(sum(rs), 2), "_var": var, "_avg": avg}

    out = []
    for key, name, kind, get in _PATTERN_METRICS:
        vals = []
        for it, r in fin:
            try:
                v = get(it)
            except Exception:  # noqa: BLE001
                v = None
            if v is not None and v != "":
                vals.append((v, r, int(it.get("t0") or 0)))
        if len(vals) < 4:
            continue
        groups: List[Dict[str, Any]] = []
        cut_num: Optional[float] = None
        if kind == "num":
            nums = sorted(float(v) for v, _, _ in vals)
            med = nums[len(nums) // 2]
            lo = [r for v, r, _ in vals if float(v) < med]
            hi = [r for v, r, _ in vals if float(v) >= med]
            if not lo or not hi:
                continue
            cut = f"{med:.0f}" if abs(med) >= 20 else f"{med:.1f}" if abs(med) >= 2 else f"{med:.2f}" if abs(med) >= 0.1 else f"{med:.4f}"
            cut_num = med
            groups = [{"label": f"under {cut}", **stat(lo)}, {"label": f"{cut} or more", **stat(hi)}]
        else:
            by: Dict[str, List[float]] = {}
            for v, r, _ in vals:
                by.setdefault(str(v), []).append(r)
            if len(by) < 2:
                continue
            groups = [{"label": k, **stat(rs)} for k, rs in sorted(by.items(), key=lambda kv: -len(kv[1]))[:4]]
        big = [g for g in groups if g["n"] >= 5]
        t = None
        state = "few"
        if len(big) >= 2:
            a, b = max(big, key=lambda g: g["_avg"]), min(big, key=lambda g: g["_avg"])
            se = math.sqrt(max(a["_var"], 0.05) / a["n"] + max(b["_var"], 0.05) / b["n"])
            t = round((a["_avg"] - b["_avg"]) / se, 2) if se else None
            small = min(a["n"], b["n"])
            state = "strong" if (t is not None and t >= 3.0 and small >= 12) else "lead" if (t is not None and t >= 2.0 and small >= 8) else "flat"
        for g in groups:
            g.pop("_var", None)
            g.pop("_avg", None)
        try:
            chk = _holdback(vals, kind)
        except Exception:  # noqa: BLE001
            chk = None
        out.append({"key": key, "name": name, "kind": kind, "n": len(vals), "groups": groups, "t": t, "state": state, "check": chk, "cut": cut_num})
    order = {"strong": 0, "lead": 1, "flat": 2, "few": 3}
    out.sort(key=lambda m: (order[m["state"]], -(m["t"] or 0)))
    tested = [m["check"] for m in out if m.get("check") and m["check"]["state"] in ("holds", "fades")]
    held = {"tested": len(tested), "holds": sum(1 for c in tested if c["state"] == "holds"),
            "min_old": PAPER_CHECK_MIN_OLD, "min_new": PAPER_CHECK_MIN_NEW}
    return {"n": n_all, "need": PAPER_PATTERN_NEED, "held": held, "with_metrics": sum(1 for it, _ in fin if it.get("m")),
            "tracked": len(items), "open": sum(1 for it in items if _paper_result_r(it) is None), "metrics": out}


PAPER_PATH_POINTS = 100       # points kept per position on the trade graph after its first 12 hours
PAPER_PATH_FULL = 48          # the first 12 hours (48 x 15 minutes) are kept at full detail


def _fmt_sig(x: float) -> str:
    return f"{x:.0f}" if abs(x) >= 20 else f"{x:.1f}" if abs(x) >= 2 else f"{x:.2f}" if abs(x) >= 0.1 else f"{x:.4f}"


def _paper_trace(it: Dict[str, Any], cs: List[Dict[str, float]], tr: Optional[List[float]]) -> Optional[Dict[str, Any]]:
    """The position's price path in R (price moved in the trade's direction, 1R = the distance to the stop), thinned to about
    PAPER_PATH_POINTS points, with each point's high and low and the ladder's stop. Feeds the Watchlist's trade graph."""
    sign = 1 if it["dir"] == "LONG" else -1
    entry, risk = it["entry"], abs(it["entry"] - it["stop"])
    if not risk:
        return None
    res = it.get("res") or {}
    lad = res.get("ladder") or {}
    end = max(int(res.get("exit_ms") or 0), int(lad.get("exit_ms") or 0))
    rows: List[Dict[str, float]] = []
    for c in cs:
        if c["t"] <= it["t0"]:
            continue
        rows.append(c)
        if end and c["t"] >= end + 2 * 900_000:
            break
    if not rows:
        return None
    rr = lambda px: round(sign * (px - entry) / risk, 2)  # noqa: E731
    # the first 12 hours at full 15-minute detail (for the graph's 12 h view), the rest thinned to about PAPER_PATH_POINTS points
    head = min(len(rows), PAPER_PATH_FULL)
    k = max(1, math.ceil((len(rows) - head) / PAPER_PATH_POINTS)) if len(rows) > head else 1
    groups = [(i, i + 1) for i in range(head)] + [(i, min(i + k, len(rows))) for i in range(head, len(rows), k)]
    out: Dict[str, Any] = {"t": rows[0]["t"], "dt": 900_000, "ts": [], "r": [], "hi": [], "lo": []}
    ls = list(tr or [])
    if ls:
        out["ls"] = []
    for a, b in groups:
        g = rows[a:b]
        out["ts"].append(int((g[-1]["t"] + 900_000 - rows[0]["t"]) // 60_000))     # minutes from the first candle to this point's close
        out["r"].append(rr(g[-1]["c"]))
        out["hi"].append(max(max(rr(c["h"]), rr(c["l"])) for c in g))
        out["lo"].append(min(min(rr(c["h"]), rr(c["l"])) for c in g))
        if ls:
            out["ls"].append(ls[min(b - 1, len(ls) - 1)])
    return out


def _paper_set_path(it: Dict[str, Any], cs: List[Dict[str, float]], tr: Optional[List[float]]) -> None:
    if (it.get("interest") or 0) < PAPER_MIN_INTEREST:
        return
    try:
        p = _paper_trace(it, cs, tr)
        if p:
            it["path"] = p
    except Exception:  # noqa: BLE001
        pass


def _paper_inds(it: Dict[str, Any], runs: List[Tuple[int, Dict[str, Any]]], times: List[int]) -> List[Dict[str, Any]]:
    """What the screener said about this coin at each later scan while the position was running (score and every number it
    measured), so the trade graph can show an indicator moving along the trade."""
    t0 = int(it.get("t0") or 0)
    end = t0 + int(PAPER_HORIZON_H * 3_600_000)
    res = it.get("res") or {}
    ex = [x for x in (res.get("exit_ms"), (res.get("ladder") or {}).get("exit_ms")) if x]
    if len(ex) == 2:
        end = min(end, max(ex))
    out: List[Dict[str, Any]] = []
    for t, r in runs[bisect.bisect_left(times, t0):]:
        if t > end:
            break
        c = next((x for x in r.get("candidates") or [] if str(x.get("coin") or "").upper() == it.get("coin")), None)
        if not c:
            continue
        pt: Dict[str, Any] = {"t": t}
        if isinstance(c.get("interest"), (int, float)):
            pt["iv"] = round(float(c["interest"]), 2)
        for k, v in (c.get("m") or {}).items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                pt[k] = round(float(v), 3)
        if len(pt) > 1:
            out.append(pt)
    return out


_PM_GET = {k: g for k, _, _, g in _PATTERN_METRICS}


def _paper_group(it: Dict[str, Any], m: Dict[str, Any]) -> Optional[str]:
    """Which group of one pattern-search split a position falls in (its label), or None."""
    get = _PM_GET.get(m.get("key"))
    if not get:
        return None
    try:
        v = get(it)
    except Exception:  # noqa: BLE001
        return None
    if v is None or v == "":
        return None
    gs = m.get("groups") or []
    if m.get("kind") == "num":
        cut = m.get("cut")
        if cut is None or len(gs) < 2:
            return None
        return gs[1 if float(v) >= cut else 0]["label"]
    return str(v) if any(g["label"] == str(v) for g in gs) else None


PAPER_BATCH_MIN = 2           # coins from one scan that make a batch
PAPER_BATCH_SHARE = 0.75      # share of a batch on the same side of a split for the reading to count as shared


def _paper_together(its: List[Dict[str, Any]]) -> Dict[str, Any]:
    """From the stored price paths of one batch: the most positions in profit at the same moment, when, and which."""
    series = []
    for it in its:
        p = it.get("path")
        if not p or not p.get("r"):
            continue
        res = it.get("res") or {}
        lad = res.get("ladder") or {}
        last = p["t"] + (p["ts"][-1] * 60_000 if p.get("ts") else len(p["r"]) * p["dt"])
        end = lad.get("exit_ms") or res.get("exit_ms") or last
        series.append((it["coin"], p, min(end, last)))
    if len(series) < 2:
        return {"peak": None, "with_path": len(series)}
    t0 = min(p["t"] for _, p, _ in series)
    t1 = max(e for _, _, e in series)
    best, best_t, best_coins = 0, None, []
    t = t0
    while t <= t1:
        up = []
        for coin, p, end in series:
            if t < p["t"] or t > end:
                continue
            if p.get("ts"):
                i = bisect.bisect_right(p["ts"], (t - p["t"]) / 60_000) - 1
            else:
                i = int((t - p["t"]) // p["dt"]) - 1
            if i >= 0 and p["r"][min(i, len(p["r"]) - 1)] > 0:
                up.append(coin)
        if len(up) > best:
            best, best_t, best_coins = len(up), t, up
        t += 1_800_000
    base = int(its[0].get("t0") or t0)
    return {"peak": best, "peak_h": round((best_t - base) / 3_600_000, 1) if best_t else None, "peak_coins": best_coins, "with_path": len(series)}


def _paper_batches(items: List[Dict[str, Any]], pat: Optional[Dict[str, Any]], limit: int = 40) -> Dict[str, Any]:
    """Positions opened from the same scan, as a batch: how they did together, the most in profit at once, the screener
    readings most of them shared, and across finished batches which shared readings came with winning batches."""
    by: Dict[int, List[Dict[str, Any]]] = {}
    for it in items:
        if (it.get("interest") or 0) >= PAPER_MIN_INTEREST:
            by.setdefault(int(it.get("t0") or 0), []).append(it)
    mets = (pat or {}).get("metrics") or []
    out: List[Dict[str, Any]] = []
    idx: Dict[str, Dict[str, Any]] = {}
    for t0, its in by.items():
        if len(its) < PAPER_BATCH_MIN:
            continue
        its = sorted(its, key=lambda i: str(i.get("coin")))
        pos = []
        for it in its:
            r = _paper_result_r(it)
            lad = (it.get("res") or {}).get("ladder") or {}
            pos.append({"coin": it["coin"], "dir": it["dir"], "iv": round(float(it.get("interest") or 0), 2), "r": r,
                        "now": None if r is not None else lad.get("r"), "st": lad.get("status") or it.get("status"),
                        "key": f"{it['coin']}|{it['dir']}|{it['t0']}"})
        fin = [x["r"] for x in pos if x["r"] is not None]
        shared = []
        for m in mets:
            labs = [lb for lb in (_paper_group(it, m) for it in its) if lb]
            if len(labs) < PAPER_BATCH_MIN:
                continue
            top = max(set(labs), key=labs.count)
            c = labs.count(top)
            if c >= PAPER_BATCH_MIN and c / len(its) >= PAPER_BATCH_SHARE:
                g = next((x for x in m.get("groups") or [] if x["label"] == top), {})
                shared.append({"k": m["key"], "n": m["name"], "g": top, "c": c, "of": len(its), "a": g.get("avg_r"), "s": m.get("state")})
        tog = _paper_together(its)
        b = {"t0": t0, "at": its[0].get("at"), "n": len(its), "done": len(fin), "wins": sum(1 for r in fin if r > 0),
             "sum_r": round(sum(fin), 2) if fin else None, "avg_r": round(sum(fin) / len(fin), 2) if fin else None,
             "env": its[0].get("env"), "mr": its[0].get("mr") or {}, "pos": pos, "shared": shared, **tog}
        out.append(b)
        for x in pos:
            idx[x["key"]] = {"bn": b["n"], "bdone": b["done"], "bwin": b["wins"], "bpk": b.get("peak"), "bpkh": b.get("peak_h")}
    out.sort(key=lambda b: -b["t0"])
    fb = [b for b in out if b["done"] == b["n"]]
    agg: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for b in fb:
        for sh in b["shared"]:
            e = agg.setdefault((sh["k"], sh["g"]), {"k": sh["k"], "n": sh["n"], "g": sh["g"], "s": sh["s"], "win": 0, "lose": 0, "_rs": []})
            e["win" if b["avg_r"] > 0 else "lose"] += 1
            e["_rs"].append(b["avg_r"])
    rows = []
    for e in agg.values():
        rs = e.pop("_rs")
        e["batches"] = len(rs)
        e["avg_r"] = round(sum(rs) / len(rs), 2)
        rows.append(e)
    rows.sort(key=lambda e: (-(e["win"] - e["lose"]), -e["avg_r"]))
    return {"batches": out[:limit], "n": len(out), "finished": len(fb), "win": sum(1 for b in fb if b["avg_r"] > 0),
            "lose": sum(1 for b in fb if b["avg_r"] <= 0), "base_avg": round(sum(b["avg_r"] for b in fb) / len(fb), 2) if fb else None,
            "shared": rows[:24], "share_pct": int(PAPER_BATCH_SHARE * 100), "_idx": idx}


def _paper_reads(it: Dict[str, Any], pat: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """For one position: each screener reading at entry, the side of the split it fell on, and how that side has done across
    all finished positions against the other side(s). Describes the past; one position proves nothing."""
    out: List[Dict[str, Any]] = []
    for m in (pat or {}).get("metrics") or []:
        get = _PM_GET.get(m["key"])
        if not get:
            continue
        try:
            v = get(it)
        except Exception:  # noqa: BLE001
            v = None
        if v is None or v == "":
            continue
        gs = m.get("groups") or []
        if m["kind"] == "num":
            cut = m.get("cut")
            if cut is None or len(gs) < 2:
                continue
            hi = float(v) >= cut
            g, others, vtxt = gs[1 if hi else 0], [gs[0 if hi else 1]], _fmt_sig(float(v))
        else:
            g = next((x for x in gs if x["label"] == str(v)), None)
            if not g:
                continue
            others, vtxt = [x for x in gs if x is not g], str(v)
        nn = sum(o["n"] for o in others)
        if not nn:
            continue
        out.append({"k": m["key"], "n": m["name"], "v": vtxt, "g": g["label"], "a": g["avg_r"], "gn": g["n"],
                    "o": round(sum(o["avg_r"] * o["n"] for o in others) / nn, 2), "s": m["state"]})
    return out


def _paper_paths(rows: List[Dict[str, Any]], out: List[Dict[str, Any]], pat: Optional[Dict[str, Any]], limit: int = 80) -> Dict[str, Any]:
    """The newest positions' paths for the trade graph, keyed coin|direction|scan time."""
    res: Dict[str, Any] = {}
    for it, d in zip(rows, out):
        if len(res) >= limit:
            break
        p = it.get("path")
        if not p:
            continue
        e = dict(p)
        e["ind"] = it.get("ind") or []
        e["usd"] = (d.get("ticket") or {}).get("risk_usd")
        try:
            e["reads"] = _paper_reads(it, pat)
        except Exception:  # noqa: BLE001
            e["reads"] = []
        res[f"{it['coin']}|{it['dir']}|{it['t0']}"] = e
    return res


R20_CALLS = 6                 # exchange calls per update spent on your 20-past routine's section
R20_DAYS = 30                 # its reports from this many days back are worked through
R20_SECTIONS = ("moderate", "exposure", "needs_review")   # the screener sections the routine reads
R20_SKIP_KEEP = 400           # "looked at, not followed" entries kept for the section's summary
# skip reasons that mean the coin passed the rules but wasn't placed (the account, not the rule, stopped it)
_R20_QUALIFIED = ("already open", "no free slot", "no atr", "notional", "no equity", "stop or target", "planned")


def _chg24_at(cs: List[Dict[str, float]], t0: int) -> Optional[float]:
    """The coin's 24-hour change when the routine ran, from 15-minute candles: the last closed candle before t0 against
    the one 24 hours earlier. The routine's short rule skips coins up more than 20% on this measure."""
    now = next((x["c"] for x in reversed(cs) if x["t"] <= t0 - 900_000), None)
    then = next((x["c"] for x in reversed(cs) if x["t"] <= t0 - 86_400_000 - 900_000), None)
    return round((now / then - 1) * 100, 1) if now and then else None


def _r20_side(why: str, card_dir: Optional[str], wb_dir: Optional[str]) -> Optional[str]:
    """Which side the routine had for a coin it skipped. Its reason often says (a long-only interest line, a short rule,
    'already open'); otherwise the coin card's direction, then the watch list's, as the routine itself takes them."""
    w = (why or "").lower()
    if w.startswith("no direction"):      # the routine had none: following it as a long or short would invent a trade
        return None
    m = re.match(r"already open (long|short)( \(one position per coin\))?", w)
    if m:
        side = m.group(1).upper()
        return ("LONG" if side == "SHORT" else "SHORT") if m.group(2) else side
    if w.startswith("short "):
        return "SHORT"
    m = re.match(r"interest [-0-9.]+ < ([0-9.]+)", w)
    if m and float(m.group(1)) > 0:      # only longs have an interest line above zero
        return "LONG"
    for d in (card_dir, wb_dir):
        sd = _paper_side(d)
        if sd:
            return sd
    return None


def _r20_report(path: Path, wb_before: Dict[str, str]) -> Optional[Dict[str, Any]]:
    """One run of your 20-past routine: every coin it looked at, with what it did and why, the scan it made, and the
    orders it placed (with their own stop and target)."""
    at = _report_dt(path.name)
    if at is None:
        return None
    txt = path.read_text(errors="replace")
    try:
        run = parse_trading_report(path)
    except Exception:  # noqa: BLE001
        run = {}
    cands = {str(c.get("coin") or "").lower(): c for c in run.get("candidates") or [] if c.get("tier") in R20_SECTIONS}
    rows: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for n in range(1, 10):
        i = txt.find('"order_%d": {' % n)
        if i < 0:
            continue
        seg = txt[i: i + 2500]

        def g(rx: str) -> Optional[str]:
            m = re.search(rx, seg)
            return m.group(1) if m else None
        coin, act = g(r'"coin_id":\s*"([^"]+)"'), g(r'"action":\s*"(buy|sell)"')
        if not (coin and act) or coin.lower() in seen:
            continue
        j = txt.find("Step: `place_order_%d`" % n)
        body = txt[j: j + 3000] if j >= 0 else ""
        k = body.find("Step: `", 8)
        body = body[:k] if k > 0 else body
        placed = j >= 0 and '"amount"' in body and '"error"' not in body[:800]
        num = lambda key: _num_or(g(r'"%s":\s*([-0-9.eE]+)' % key))  # noqa: E731
        seen.add(coin.lower())
        rows.append({"coin": coin.upper(), "dir": "LONG" if act == "buy" else "SHORT", "interest": num("interest"),
                     "section": g(r'"section":\s*"([^"]+)"'), "qual": "traded" if placed else "qualified",
                     "why": "placed live" if placed else "planned, not placed" if j >= 0
                     else "planned (dry run, nothing placed)", "px": num("price_at_plan"),
                     "stop": num("stop_loss_price"), "target": num("take_profit_price")})
    i = txt.find('"skipped": [')
    sk = txt[i: txt.find("]", i) + 1] if i >= 0 else ""
    for coin, why in re.findall(r'"coin":\s*"([^"]+)",\s*"why":\s*"([^"]*)"', sk):
        c = coin.lower()
        if c in seen:
            continue
        seen.add(c)
        card = cands.get(c) or {}
        q = "qualified" if any(why.lower().startswith(x) for x in _R20_QUALIFIED) else "no"
        rows.append({"coin": c.upper(), "dir": _r20_side(why, card.get("dir"), wb_before.get(c)),
                     "interest": card.get("interest"), "section": card.get("tier"), "qual": q, "why": why})
    return {"at": at.isoformat(), "t0": int(at.timestamp() * 1000), "env": run.get("environment"),
            "mr": _paper_run_metrics(run) if run else {}, "cands": cands, "rows": rows}


def _r20_follow(st: Dict[str, Any], runs_t: List[Tuple[int, Dict[str, Any]]], now_ms: int, budget: int) -> Tuple[int, int]:
    """Your 20-past routine, followed like the 5-past test: every coin each run looked at that had a side and an interest
    score becomes a pretend position from the next 15-minute open (one per coin and side at a time, as the test does),
    whether the routine traded it or not. Orders it placed always get their own row, with its own stop and target;
    the rest use the lab's rule (1.5 x 4-hour ATR, 2R). Shorts are judged on the fixed rule and longs on the ladder, as
    live. Kept in st["r20"], apart from the 5-past test, so none of the test's figures change. Returns (calls, changes)."""
    r20: Dict[str, Any] = st.setdefault("r20", {})
    skips: List[Dict[str, Any]] = st.setdefault("r20_skip", [])
    done_reports: Dict[str, int] = st.setdefault("r20_seen", {})
    calls = changed = 0
    for k, v in (st.pop("routine", None) or {}).items():     # orders followed by the first version of this view
        r20.setdefault(k, dict(v, src="r20", qual="traded", why="placed live"))
        changed += 1
    skip_keys = {(s.get("coin"), s.get("at"), s.get("why")) for s in skips}
    for k in [k for k, v in r20.items() if v.get("qual") != "traded" and str(v.get("why") or "").lower().startswith("no direction")]:
        v = r20.pop(k)      # followed before the fix above: the routine had no direction for these
        sk = (v.get("coin"), v.get("at"), v.get("why"))
        if sk not in skip_keys:
            skips.append({"coin": v.get("coin"), "dir": None, "at": v.get("at"), "t0": v.get("t0"), "why": v.get("why"),
                          "qual": "no", "not_followed": "no direction"})
            skip_keys.add(sk)
        changed += 1

    def busy(coin: str, side: str, t0: int) -> bool:
        for i in r20.values():
            if i.get("coin") != coin or i.get("dir") != side or (i.get("t0") or 0) >= t0:
                continue
            if i.get("status") not in _PAPER_DONE:
                return True
            if ((i.get("res") or {}).get("exit_ms") or 0) > t0:
                return True
        return False

    cutoff = datetime.now().astimezone() - timedelta(days=R20_DAYS)
    try:
        files = sorted((f for f in _reports_dir().iterdir() if "deterministic" in f.name and f.name.endswith(".md")),
                       key=lambda f: f.name.rsplit("-", 2)[-2])
    except Exception:  # noqa: BLE001
        files = []
    out_of_budget = False
    for f in files:
        if f.name in done_reports:
            continue
        at = _report_dt(f.name)
        if at is None or at < cutoff:
            continue
        try:
            if datetime.now().timestamp() - f.stat().st_mtime < 600:      # still being written
                break
            r0 = next((r for t, r in reversed(runs_t) if t <= int(at.timestamp() * 1000)), None) or {}
            wb = {str(w.get("coin") or "").lower(): str(w.get("direction") or "") for w in r0.get("workbook") or []}
            rep = _r20_report(f, wb)
        except Exception as ex:  # noqa: BLE001
            logger.warning("trading lab: could not read %s: %s", f.name, ex)
            done_reports[f.name] = 1
            continue
        if not rep:
            done_reports[f.name] = 1
            continue
        t0 = rep["t0"]
        for row in sorted(rep["rows"], key=lambda r: r["qual"] != "traded"):      # placed orders first
            side, coin = row.get("dir"), row["coin"]
            key = f"{coin}|{side}|{t0}"
            if key in r20:
                continue
            traded = row["qual"] == "traded"
            why_not = (None if traded else "no direction" if not side
                       else "no interest score" if not isinstance(row.get("interest"), (int, float))
                       else "already followed" if busy(coin, side, t0) else None)
            if why_not:
                sk = (coin, rep["at"], row["why"])
                if sk not in skip_keys:
                    skips.append({"coin": coin, "dir": side, "at": rep["at"], "t0": t0, "why": row["why"],
                                  "qual": row["qual"], "not_followed": why_not})
                    skip_keys.add(sk)
                    changed += 1
                continue
            if calls + 2 > budget:
                out_of_budget = True
                break
            cs_all = _candles(coin, t0 - 86_400_000 - 1_800_000, min(now_ms, t0 + int(PAPER_HORIZON_H * 3_600_000)))
            calls += 1
            cs = [x for x in cs_all or [] if x["t"] >= t0 - 900_000]
            first = next((x for x in cs if x["t"] > t0), None)
            if not first:
                continue
            px = row.get("px")
            d_sl = abs(px - row["stop"]) if traded and px and row.get("stop") else None
            d_tp = abs(row["target"] - px) if traded and px and row.get("target") else None
            if not d_sl:
                atr = _atr4h(coin, t0)
                calls += 1
                if not atr:
                    continue
                d_sl = atr * PAPER_ATR_MULT
            d_tp = d_tp or d_sl * PAPER_RR
            sign = 1 if side == "LONG" else -1
            card = rep["cands"].get(coin.lower()) or {}
            entry = first["o"]
            it = {"coin": coin, "dir": side, "interest": row.get("interest"), "at": rep["at"], "t0": t0, "entry": entry,
                  "stop": entry - sign * d_sl, "target": entry + sign * d_tp, "atr": d_sl / PAPER_ATR_MULT,
                  "blocked_by": [row["why"]], "tier": row.get("section"), "env": rep.get("env"), "past": False,
                  "m": dict(card.get("m") or {}), "mr": rep.get("mr") or {}, "dir_from": card.get("dir_from") or "your routine",
                  "src": "r20", "qual": row["qual"], "why": row["why"], "fixed": side == "SHORT"}
            chg = _chg24_at(cs_all or [], t0)
            if chg is not None:      # what the routine's own pump check measures, not the 5-past scan's figure
                it["m"]["chg24"] = chg
                it["chg24_at_run"] = chg
            res = _paper_eval(it, cs, now_ms, True)
            tr = res.pop("_tr", None)
            it.update(status=res["status"], res=res, checked_at=now_ms, rv=PAPER_RULES_V)
            _paper_set_path(it, cs, tr)
            r20[key] = it
            changed += 1
        if out_of_budget:
            break
        done_reports[f.name] = 1
        changed += 1
    if len(skips) > R20_SKIP_KEEP:
        del skips[:-R20_SKIP_KEEP]
    for it in r20.values():     # positions picked up before the 24-hour check existed
        if "chg24_at_run" in it or calls >= budget:
            continue
        pre = _candles(it["coin"], it["t0"] - 86_400_000 - 1_800_000, it["t0"])
        calls += 1
        v = _chg24_at(pre or [], it["t0"])
        it["chg24_at_run"] = v
        if v is not None:
            it["m"] = dict(it.get("m") or {}, chg24=v)
        changed += 1
    for it in sorted(r20.values(), key=lambda i: i.get("checked_at") or 0):     # bring the open ones up to date
        if calls >= budget:
            break
        lad_done = ((it.get("res") or {}).get("ladder") or {}).get("status") in _LADDER_DONE
        if it.get("status") in _PAPER_DONE and (lad_done or it.get("fixed")):
            continue
        if now_ms - (it.get("checked_at") or 0) < 9 * 60_000:
            continue
        cs = _candles(it["coin"], it["t0"] - 900_000, min(now_ms, it["t0"] + int(PAPER_HORIZON_H * 3_600_000)))
        calls += 1
        if cs is None:
            continue
        try:
            res = _paper_eval(it, cs, now_ms, True)
        except Exception:  # noqa: BLE001  one odd position must not stop the rest
            it["checked_at"] = now_ms
            continue
        tr = res.pop("_tr", None)
        it.update(status=res["status"], res=res, checked_at=now_ms, rv=PAPER_RULES_V)
        _paper_set_path(it, cs, tr)
        changed += 1
    return calls, changed


def paper_update(max_calls: int = 12) -> Dict[str, Any]:
    """Open hypothetical positions for coins scoring PAPER_MIN_INTEREST+ in a scan (side from the screener, stop and target
    from a fixed ATR rule, entry at the next 15-minute open after the scan) and follow open ones through later candles."""
    try:
        runs_all = (json.loads(_run_log_path().read_text()).get("runs") or {}).values()
    except Exception:
        return {"updated": 0, "note": "no run log on this machine"}
    st = _load_paper()
    items: Dict[str, Any] = st["items"]
    now_ms = int(datetime.now().timestamp() * 1000)
    calls = changed = added = 0
    upd_cap = max(1, max_calls - PAPER_NEW_RESERVE)   # leave room for the new-scan pass below
    try:
        _GUARD_CACHE["rules"] = guardian_rules()
    except Exception:  # noqa: BLE001
        _GUARD_CACHE["rules"] = {}
    # The ladder lives in your guardian file, not in this skill, so it can change without the lab's own
    # rules version moving -- as it did when Ataria 0.4.7 shipped new rungs. Without this, finished
    # positions would keep their old-ladder results while new ones used the new rungs, and the totals
    # would quietly become a blend of two ladders with nothing on the page saying so.
    lad_v = _ladder_signature()
    ladder_moved = st.get("ladder_v") != lad_v
    if st.get("rules_v") != PAPER_RULES_V or ladder_moved:
        why = "rules_v" if st.get("rules_v") != PAPER_RULES_V else "ladder"
        try:
            src = _paper_path()
            tag = f"rules_v{PAPER_RULES_V}" if why == "rules_v" else f"ladder_{st.get('ladder_v') or 'unknown'}"
            bak = src.parent / f"paper_trades.before_{tag}.json"
            if src.exists() and not bak.exists():
                import shutil
                shutil.copy2(src, bak)
        except Exception:  # noqa: BLE001
            pass
        if ladder_moved:
            # Every stored ladder result was computed under the old rungs, so they all have to be
            # replayed. Dropping `rv` puts each finished position back in the recalculation queue;
            # they are re-judged a batch at a time over the next few runs, oldest results first.
            # The first run after this check existed cannot prove the ladder is unchanged, so it
            # replays too rather than trusting results of unknown provenance.
            logger.info("trading lab: guardian ladder is %s (was %s), replaying every position",
                        lad_v, st.get("ladder_v") or "unrecorded")
            st["ladder_changed_at"] = _iso(datetime.now(timezone.utc).timestamp())
            st["ladder_was"] = st.get("ladder_v") or "unrecorded"
            for _it in items.values():
                if _it.get("status") in _PAPER_DONE:
                    _it.pop("rv", None)
        st["rules_v"] = PAPER_RULES_V
        st["ladder_v"] = lad_v
        changed += 1
    # 1. follow open positions
    by_run = {str(r.get("started")): r for r in runs_all if isinstance(r, dict) and r.get("started")}
    runs_t = sorted(((_iso_ms(r.get("started")) or 0, r) for r in by_run.values()), key=lambda x: x[0])
    runs_t = [x for x in runs_t if x[0]]
    times_t = [x[0] for x in runs_t]
    order = sorted(items.items(), key=lambda kv: (kv[1].get("rv") == PAPER_RULES_V, (kv[1].get("interest") or 0) < PAPER_MIN_INTEREST, -(kv[1].get("t0") or 0)))
    for key, it in order:
        if "m" not in it:        # positions opened before the metrics were kept: take them from the scan they came from
            r0 = by_run.get(str(it.get("at")))
            if r0 and r0.get("mx"):
                c0 = next((c for c in r0.get("candidates") or [] if str(c.get("coin") or "").upper() == it.get("coin")), None) or {}
                it["m"] = c0.get("m") or {}
                it["mr"] = _paper_run_metrics(r0)
                changed += 1
        if "ataria" not in (it.get("mr") or {}):
            r0 = by_run.get(str(it.get("at")))
            if r0 and r0.get("ataria"):
                it.setdefault("mr", {})["ataria"] = r0["ataria"]
                changed += 1
        if (it.get("interest") or 0) < PAPER_TRACK_MIN:
            continue
        if (it.get("interest") or 0) >= PAPER_MIN_INTEREST:     # what the screener said about the coin at the scans during the trade
            try:
                ind = _paper_inds(it, runs_t, times_t)
                if ind != (it.get("ind") or []):
                    it["ind"] = ind
                    changed += 1
            except Exception:  # noqa: BLE001
                pass
        if it.get("status") in _PAPER_DONE and it.get("rv") != PAPER_RULES_V:
            if calls >= upd_cap:
                continue
            cs = _candles(it["coin"], it["t0"] - 900_000, min(now_ms, it["t0"] + int(PAPER_HORIZON_H * 3_600_000)))
            calls += 1
            if cs is not None:     # judged again from the start under the current rules (no 72 h close, guardian rules, variants)
                try:
                    res = _paper_eval(it, cs, now_ms, True)
                    tr = res.pop("_tr", None)
                    it.update(status=res["status"], res=res, checked_at=now_ms, rv=PAPER_RULES_V)
                    _paper_set_path(it, cs, tr)
                    changed += 1
                except Exception:  # noqa: BLE001
                    pass
            continue
        if it.get("status") in _PAPER_DONE:
            need_path = (it.get("interest") or 0) >= PAPER_MIN_INTEREST and not it.get("path")
            if (((it.get("res") or {}).get("ladder") or {}).get("status") in _LADDER_DONE and not need_path) or calls >= upd_cap:
                continue
            cs = _candles(it["coin"], it["t0"] - 900_000, min(now_ms, it["t0"] + int(PAPER_HORIZON_H * 3_600_000)))
            calls += 1
            if cs is not None:
                try:
                    lad = _paper_ladder(it, cs, now_ms, True)
                    tr = lad.pop("tr", None)
                    it.setdefault("res", {})["ladder"] = lad
                    _paper_set_path(it, cs, tr)
                    changed += 1
                except Exception:  # noqa: BLE001
                    pass
            continue
        if now_ms - (it.get("checked_at") or 0) < 9 * 60_000 or calls >= upd_cap:
            continue
        cs = _candles(it["coin"], it["t0"] - 900_000, min(now_ms, it["t0"] + int(PAPER_HORIZON_H * 3_600_000)))
        calls += 1
        if cs is None:
            continue
        res = _paper_eval(it, cs, now_ms, True)
        tr = res.pop("_tr", None)
        it.update(status=res["status"], res=res, checked_at=now_ms, rv=PAPER_RULES_V)
        _paper_set_path(it, cs, tr)
        changed += 1
    # 2. new scans
    if not st.get("track_all"):      # once: walk the recent scans again for the coins under the old score cut-off
        st["track_all"] = 1
        st["seen"] = 0
        changed += 1
    if st.get("busy_v") != 1:     # once: look again at the last few days, now that a stale open position can't block a scan
        st["busy_v"] = 1
        st["seen"] = min(int(st.get("seen") or 0), now_ms - PAPER_REWIND_D * 86_400_000)
        changed += 1
    seen = int(st.get("seen") or 0)
    floor = now_ms - PAPER_BACKFILL_D * 86_400_000

    def busy(coin: str, side: str, t0: int) -> bool:
        """One position per coin and direction at a time, judged at the time of the scan (it matters when working back through old scans).
        An open position that hasn't been checked against prices since the scan is brought up to date first: low-interest
        positions are refreshed last and can lag by hours, and a stale 'open' would wrongly block the new one (HYPE, 17 Dec)."""
        nonlocal calls, changed
        for i in items.values():
            if i.get("coin") != coin or i.get("dir") != side or (i.get("t0") or 0) > t0:
                continue
            if i.get("status") not in _PAPER_DONE and (i.get("checked_at") or 0) < t0 + 15 * 60_000 and calls < max_calls:
                cs = _candles(i["coin"], i["t0"] - 900_000, min(now_ms, i["t0"] + int(PAPER_HORIZON_H * 3_600_000)))
                calls += 1
                if cs is not None:
                    try:
                        res = _paper_eval(i, cs, now_ms, True)
                        tr = res.pop("_tr", None)
                        i.update(status=res["status"], res=res, checked_at=now_ms, rv=PAPER_RULES_V)
                        _paper_set_path(i, cs, tr)
                        changed += 1
                    except Exception:  # noqa: BLE001
                        pass
            if i.get("status") not in _PAPER_DONE:
                return True
            end = (i.get("res") or {}).get("exit_ms") or ((i.get("t0") or 0) + int(PAPER_HORIZON_H * 3_600_000))
            if end > t0:
                return True
        return False

    runs = sorted((r for r in runs_all if isinstance(r, dict) and r.get("candidates") and r.get("started")),
                  key=lambda r: str(r.get("started")))
    open_keys = {(i["coin"], i["dir"]) for i in items.values() if i.get("status") not in _PAPER_DONE}
    for r in runs:
        t0 = _iso_ms(r.get("started"))
        if not t0 or t0 <= seen or t0 < floor:
            continue
        if now_ms - t0 < 20 * 60_000:     # the entry candle has not formed yet: look again next time
            break
        decided = {str(d.get("coin") or "").upper() for d in r.get("decisions") or []}
        todo = []
        for c in r["candidates"]:
            coin = str(c.get("coin") or "").upper()
            side = _paper_side(c.get("dir"))
            iv = c.get("interest")
            if not coin or not side or not isinstance(iv, (int, float)) or iv < PAPER_TRACK_MIN:
                continue
            if coin in decided or f"{coin}|{side}|{t0}" in items or busy(coin, side, t0):     # the AI planned it (the Learning tab follows those), or one is already open
                continue
            todo.append((coin, side, c))
        drained = True
        for coin, side, c in todo:
            if calls + 2 > max_calls and calls:     # out of budget: finish this scan on a later tick
                drained = False                     # (`and calls` keeps one setup per tick, so this can never stall)
                break
            atr = _atr4h(coin, t0)
            cs = _candles(coin, t0 - 900_000, min(now_ms, t0 + int(PAPER_HORIZON_H * 3_600_000)))
            calls += 2
            first = next((x for x in cs or [] if x["t"] > t0), None)
            if not atr or not first:
                continue
            sign = 1 if side == "LONG" else -1
            entry = first["o"]
            dist = atr * PAPER_ATR_MULT
            it = {"coin": coin, "dir": side, "interest": c.get("interest"), "at": r.get("started"), "t0": t0,
                  "entry": entry, "stop": entry - sign * dist, "target": entry + sign * dist * PAPER_RR, "atr": atr,
                  "blocked_by": _paper_blockers(c), "tier": c.get("tier"), "env": r.get("environment"),
                  "equity": r.get("equity"), "past": (now_ms - t0) > 2 * 3_600_000,
                  "m": c.get("m") or {}, "mr": _paper_run_metrics(r), "dir_from": c.get("dir_from"),
                  "drive": c.get("drive"), "drive_raw": c.get("drive_raw")}
            res = _paper_eval(it, cs, now_ms, True)
            tr = res.pop("_tr", None)
            it.update(status=res["status"], res=res, checked_at=now_ms, rv=PAPER_RULES_V)
            _paper_set_path(it, cs, tr)
            items[f"{coin}|{side}|{t0}"] = it
            added += 1
            if res["status"] not in _PAPER_DONE:
                open_keys.add((coin, side))
        if not drained:      # setups still owed for this scan: leave the watermark where it is
            break
        seen = t0
        if calls >= max_calls:
            break
    st["seen"] = seen
    # 3. your 20-past routine: every coin it looked at, followed apart from the 5-past test. After the new scans, so it can
    # never use up the calls held back for them (before 17 Dec afternoon it ran first and the test stopped adding scans);
    # it always gets a couple of calls of its own so it keeps moving too.
    try:
        rc, rch = _r20_follow(st, runs_t, now_ms, min(R20_CALLS, max(2, max_calls - calls)))
        calls += rc
        changed += rch
    except Exception as ex:  # noqa: BLE001
        logger.warning("trading lab: following the 20-past routine failed: %s", ex)
    if changed or added or seen != int(st.get("seen_prev") or 0):
        st["seen_prev"] = seen
        try:
            _save_paper(st)
        except Exception as ex:  # noqa: BLE001
            logger.warning("trading lab: could not save watchlist results: %s", ex)
    return {"added": added, "updated": changed, "exchange_calls": calls, "tracked": len(items)}


def _short_be_eval(it: Dict[str, Any], cs: List[Dict[str, float]], now_ms: int, at: float) -> Dict[str, Any]:
    """A short on the fixed rule with the routine's one protection step (18 Dec): once a 15-minute close is `at` R in
    profit, the stop moves to entry less the guardian's buffer; the 2R target stays. Otherwise exactly shadow_eval's
    conventions: a candle's high touching the stop counts before its low touching the target, and the entry candle
    only counts against the trade."""
    entry, sl0, tp = _num(it.get("entry")), _num(it.get("stop")), _num(it.get("target"))
    res: Dict[str, Any] = {"checked_at": now_ms}
    t0 = _iso_ms(it.get("at"))
    if not (entry and sl0 and tp and t0):
        return dict(res, status="no_levels")
    if not (tp < entry < sl0):
        return dict(res, status="bad_levels")
    risk = sl0 - entry
    rr = (entry - tp) / risk
    be = entry * (1 - PAPER_BE_BUFFER_PCT / 100.0)
    res["rr_planned"] = round(rr, 2)
    stop, fill_t, mfe, mae, last_c, moved = sl0, None, 0.0, 0.0, None, None
    for c in cs:
        if c["t"] <= t0:
            continue
        last_c = c["c"]
        fav, adv = (entry - c["l"]) / risk, (c["h"] - entry) / risk
        hit_sl, hit_tp = c["h"] >= stop, c["l"] <= tp
        if fill_t is None:
            if not (c["l"] <= entry <= c["h"]):
                if c["t"] > t0 + SHADOW_FILL_H * 3_600_000:
                    return dict(res, status="unfilled")
                continue
            fill_t = c["t"]
            mae = max(mae, adv)
            if hit_sl:
                return dict(res, status="sl", fill_ms=fill_t, exit_ms=c["t"], r=-1.0, mfe_r=0.0, mae_r=round(max(mae, 1.0), 2), ambiguous=True)
        else:
            mfe, mae = max(mfe, fav), max(mae, adv)
            if hit_sl or hit_tp:
                st = "sl" if hit_sl else "tp"
                r = round((entry - stop) / risk, 2) if st == "sl" else round(rr, 2)
                out = dict(res, status=st, fill_ms=fill_t, exit_ms=c["t"], r=r,
                           mfe_r=round(min(mfe, rr) if st == "tp" else mfe, 2),
                           mae_r=round(max(mae, 1.0) if st == "sl" and not moved else mae, 2), ambiguous=hit_sl and hit_tp)
                if moved:
                    out["be_ms"] = moved
                    if st == "sl":
                        out["be"] = 1
                return out
        if not moved and (entry - c["c"]) / risk >= at:      # the guardian's check at this close: stop to entry
            stop, moved = be, c["t"] + 900_000
    if fill_t is None:
        return dict(res, status="unfilled" if now_ms > t0 + SHADOW_FILL_H * 3_600_000 else "waiting")
    out = dict(res, status="expired" if now_ms > t0 + SHADOW_HORIZON_H * 3_600_000 else "open", fill_ms=fill_t,
               r=round((entry - last_c) / risk, 2) if last_c is not None else 0.0, mfe_r=round(mfe, 2), mae_r=round(mae, 2))
    if moved:
        out["be_ms"] = moved
    return out


def _paper_eval_core(it: Dict[str, Any], cs: List[Dict[str, float]], now_ms: int) -> Dict[str, Any]:
    e = {"planned": {"entry": it["entry"], "sl": it["stop"], "target": it["target"]}, "direction": it["dir"],
         "decided_at": it["at"]}
    if it.get("dir") == "SHORT" and PAPER_SHORT_BE_AT_R:
        res = _short_be_eval(it, cs, now_ms, PAPER_SHORT_BE_AT_R)
    else:
        res = shadow_eval(e, cs, now_ms)
    if res.get("status") in ("no_levels", "bad_levels"):
        res["status"] = "expired"
    if res.get("status") in ("unfilled", "waiting"):     # entry is the candle's own open, so it always fills; treat odd data as open
        res["status"] = "open"
    if res.get("status") == "open" and now_ms > it["t0"] + PAPER_HORIZON_H * 3_600_000:
        res["status"] = "expired"
    # shadow_eval closes a plan at SHADOW_HORIZON_H (72 h), which is the shadow plan's own rule, not
    # this one's. Without putting that back the position is finalised at 72 h at whatever mark it had
    # and never followed again -- so PAPER_HORIZON_H never took effect and rules v2 never removed the
    # 72-hour close. Only the paper horizon may end a paper position.
    if res.get("status") == "expired" and now_ms <= it["t0"] + PAPER_HORIZON_H * 3_600_000:
        res["status"] = "open"
    return res


_GUARD_CACHE: Dict[str, Any] = {}


def _alt_levels(start: float) -> List[Dict[str, float]]:
    """A variant of the guardian ladder: break-even (stop just past entry) only once price is `start` of the way to the target,
    then the guardian's own levels above that."""
    return [{"trigger": start, "sl": 0.01}] + [l for l in guardian_ladder() if l["trigger"] > start + 1e-9]


def _paper_ladder(it: Dict[str, Any], cs: List[Dict[str, float]], now_ms: int, trace: bool = False,
                  levels: Optional[List[Dict[str, float]]] = None) -> Dict[str, Any]:
    """The same position with the guardian's profit ladder switched on: at each 15-minute close it moves the stop up to the
    highest rung price has reached (as the guardian does at its checks) and never loosens it. Stop and target are touched
    by the candle's high and low; if one candle touches both, the stop counts."""
    lad = levels if levels is not None else guardian_ladder()
    sign = 1 if it["dir"] == "LONG" else -1
    entry, stop0, target = it["entry"], it["stop"], it["target"]
    risk, dist = abs(entry - stop0), abs(target - entry)
    if not risk or not dist:
        return {"status": "expired", "r": 0.0}
    stop, top, filled, last = stop0, None, False, None
    tr: List[float] = []          # the stop's place in R after each candle (for the trade graph)
    gd = _GUARD_CACHE.get("rules") or {}
    be_h, be_buf, prox = gd.get("be_hours"), float(gd.get("be_buffer_pct") or 0.1), gd.get("proximity")
    t_fill = None

    def fin(d: Dict[str, Any]) -> Dict[str, Any]:
        if trace:
            d["tr"] = tr
        return d
    for c in cs:
        if c["t"] <= it["t0"]:
            continue
        hit_sl = (c["l"] <= stop) if sign > 0 else (c["h"] >= stop)
        hit_tp = (c["h"] >= target) if sign > 0 else (c["l"] <= target)
        if hit_sl:       # on the entry candle this counts against the plan too
            r = sign * (stop - entry) / risk
            tr.append(round(r, 2))
            return fin({"status": "sl" if stop == stop0 else "ladder", "r": round(r, 2), "exit_ms": c["t"], "stop": stop, "level": top})
        if filled and hit_tp:
            tr.append(round(sign * (stop - entry) / risk, 2))
            return fin({"status": "tp", "r": round(dist / risk, 2), "exit_ms": c["t"], "stop": stop, "level": top})
        filled = True
        last = c["c"]
        if t_fill is None:
            t_fill = c["t"]
        # the guardian's early close: price has covered `prox` of the way from entry to a stop still on the loss side
        if prox and sign * (stop - entry) < 0 and sign * (entry - c["c"]) / abs(entry - stop) >= prox:
            r = sign * (c["c"] - entry) / risk
            tr.append(round(sign * (stop - entry) / risk, 2))
            return fin({"status": "sl", "early": 1, "r": round(r, 2), "exit_ms": c["t"], "stop": stop, "level": top})
        # the guardian's break-even after be_h hours open and in profit (stop just past entry by its buffer)
        if be_h and (c["t"] + 900_000 - t_fill) / 3_600_000 >= be_h and sign * (c["c"] - entry) > 0:
            be = entry * (1 + sign * be_buf / 100.0)
            if (be > stop) if sign > 0 else (be < stop):
                stop = be
        prog = sign * (c["c"] - entry) / dist          # how far to the target, as at a guardian check
        best = None
        for L in lad:
            if prog >= L["trigger"]:
                best = L
        if best:
            new = entry + sign * best["sl"] * dist
            if (new > stop) if sign > 0 else (new < stop):
                stop, top = new, best["trigger"]
        tr.append(round(sign * (stop - entry) / risk, 2))
    r = round(sign * (last - entry) / risk, 2) if last is not None else 0.0
    st = "expired" if now_ms > it["t0"] + PAPER_HORIZON_H * 3_600_000 else "open"
    return fin({"status": st, "r": r, "stop": stop, "level": top})


def _paper_eval(it: Dict[str, Any], cs: List[Dict[str, float]], now_ms: int, trace: bool = False) -> Dict[str, Any]:
    res = _paper_eval_core(it, cs, now_ms)
    try:
        lad = _paper_ladder(it, cs, now_ms, trace)
        tr = lad.pop("tr", None)
        res["ladder"] = lad
        if tr is not None:
            res["_tr"] = tr
        alt = {}
        for x in PAPER_ALT_STARTS:
            a = _paper_ladder(it, cs, now_ms, False, _alt_levels(x))
            alt[str(int(round(x * 100)))] = {k: a.get(k) for k in ("status", "r", "exit_ms")}
        res["alt"] = alt
    except Exception:  # noqa: BLE001
        pass
    # the same plan, entered PAPER_LATE_MIN minutes after the scan (same distances to stop and target, from the later price)
    try:
        c0 = next((c for c in cs if c["t"] >= it["t0"] + PAPER_LATE_MIN * 60_000), None)
        if c0:
            shift = c0["o"] - it["entry"]
            it2 = dict(it, entry=c0["o"], stop=it["stop"] + shift, target=it["target"] + shift, t0=c0["t"] - 1,
                       at=datetime.fromtimestamp((c0["t"] - 1) / 1000).astimezone().isoformat())
            r2 = _paper_eval_core(it2, cs, now_ms)
            res["late"] = {"status": r2.get("status"), "r": r2.get("r")}
    except Exception:  # noqa: BLE001
        pass
    return res


def _paper_ticket(it: Dict[str, Any], equity: Optional[float], risk_pct: float, meta: Dict[str, Any],
                  risk_pct_alt: Optional[float] = None) -> Dict[str, Any]:
    """The fields of Hyperliquid's order panel, in order, for entering this position by hand.

    risk_pct sizes the ticket and is the plan's GOOD band, because a skipped coin has no AI score
    to put it in the outstanding band. When risk_pct_alt is given (the outstanding band), a second
    size is worked out alongside it, floored rather than rounded so it cannot creep over the
    order-risk cap the way a rounded-up size did on ZEC and HYPE.
    """
    m = meta.get(it["coin"]) or {}
    szd = int(m.get("sz", 2))
    entry, stop, target = it["entry"], it["stop"], it["target"]
    risk_px = abs(entry - stop)
    lev = min(PAPER_LEVERAGE, int(m.get("maxlev") or PAPER_LEVERAGE))
    warn: List[str] = []
    size = None
    if equity and risk_px > 0:
        size = (equity * risk_pct / 100.0) / risk_px
        cap = equity * lev * 0.9 / entry                  # keep margin within the account
        if size > cap:
            size = cap
            warn.append("Size capped so the margin fits your account, so it risks less than planned.")
        size = float(f"{size:.{szd}f}") if szd else float(round(size))
    notional = size * entry if size else None
    if notional is not None and notional < 10:
        warn.append("Order value is under $10, the exchange minimum.")
    # The same position sized at the outstanding band, for anyone who wants to take a skipped coin
    # at the larger size. Floored to the coin's decimals, never rounded up.
    alt: Dict[str, Any] = {}
    if size and equity and risk_px > 0 and risk_pct_alt and risk_pct_alt > risk_pct:
        a = (equity * risk_pct_alt / 100.0) / risk_px
        a = min(a, equity * lev * 0.9 / entry)
        step = 10 ** szd
        a = (int(a * step) / step) if szd else float(int(a))
        if a > 0:
            alt = {"pct": round(risk_pct_alt, 2), "size": (f"{a:.{szd}f}" if szd else f"{a:.0f}"),
                   "risk_usd": round(a * risk_px, 2), "reward_usd": round(a * abs(target - entry), 2),
                   "notional": round(a * entry, 2)}
    sign = 1 if it["dir"] == "LONG" else -1
    return {"margin": "Cross", "leverage": lev, "order": "Limit", "side": "Buy / Long" if sign > 0 else "Sell / Short",
            "price": _fmt_px(entry, szd), "size": (f"{size:.{szd}f}" if szd else f"{size:.0f}") if size else None,
            "coin": it["coin"], "notional": round(notional, 2) if notional else None, "reduce_only": False, "tif": "GTC",
            "tp": _fmt_px(target, szd), "sl": _fmt_px(stop, szd),
            "risk_usd": round(size * risk_px, 2) if size else None,
            "reward_usd": round(size * abs(target - entry), 2) if size else None, "warn": warn,
            "pct": round(risk_pct, 2), "alt": alt or None}


def _paper_dash(rows: List[Dict[str, Any]], equity: Optional[float], risk_pct: float, now_ms: int) -> Dict[str, Any]:
    """Headline numbers for the Watchlist dashboard, for the plain plan (fixed stop and target) and with the guardian's
    ladder: result in R before and after estimated fees, the curve, splits, how many were open at once, entered an hour late."""
    def fee_r(it: Dict[str, Any]) -> float:
        rp = abs(it["entry"] - it["stop"])
        return 2 * PAPER_FEE_PCT / 100 * it["entry"] / rp if rp else 0.0

    def plain_end(it: Dict[str, Any]) -> int:
        r = it.get("res") or {}
        if it.get("status") in ("tp", "sl") and r.get("exit_ms"):
            return int(r["exit_ms"])
        return int(it["t0"] + PAPER_HORIZON_H * 3_600_000) if it.get("status") == "expired" else now_ms

    def lad_of(it: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        x = (it.get("res") or {}).get("ladder")
        return x if x and x.get("status") in _LADDER_DONE else None

    def lad_end(it: Dict[str, Any]) -> int:
        x = lad_of(it) or {}
        if x.get("exit_ms"):
            return int(x["exit_ms"])
        return int(it["t0"] + PAPER_HORIZON_H * 3_600_000) if x.get("status") == "expired" else now_ms

    def summarize(items: List[Dict[str, Any]], rget, end, wins_of) -> Dict[str, Any]:
        items = sorted(items, key=end)
        gross = net = peak = dd = 0.0
        curve, run_w, run_l, best_w, worst_l, w, n = [], 0, 0, 0, 0, 0, 0
        for it in items:
            r = rget(it) or 0.0
            gross += r
            net += r - fee_r(it)
            peak = max(peak, net)
            dd = max(dd, peak - net)
            curve.append({"t": end(it), "g": round(gross, 2), "n": round(net, 2)})
            win = wins_of(it)
            if win is True:
                run_w, run_l, w, n = run_w + 1, 0, w + 1, n + 1
            elif win is False:
                run_l, run_w, n = run_l + 1, 0, n + 1
            best_w, worst_l = max(best_w, run_w), max(worst_l, run_l)
        return {"n": len(items), "decided": n, "wins": w, "gross_r": round(gross, 2), "net_r": round(net, 2), "max_dd_r": round(dd, 2),
                "best_win_run": best_w, "worst_loss_run": worst_l, "curve": curve[-200:]}

    fin = [i for i in rows if i.get("status") in ("tp", "sl", "expired")]
    finL = [i for i in rows if lad_of(i)]
    plain = summarize(fin, lambda i: (i.get("res") or {}).get("r"), plain_end,
                      lambda i: True if i["status"] == "tp" else False if i["status"] == "sl" else None)
    lad = summarize(finL, lambda i: lad_of(i).get("r"), lad_end,
                    lambda i: None if lad_of(i)["status"] == "expired" else (lad_of(i).get("r") or 0) > 0)
    lad["stopped_in_profit"] = sum(1 for i in finL if lad_of(i)["status"] == "ladder" and (lad_of(i).get("r") or 0) > 0)
    lad["stopped_at_start"] = sum(1 for i in finL if lad_of(i)["status"] == "sl")
    risk_usd = (equity or 0) * risk_pct / 100.0
    for d in (plain, lad):
        d["net_usd"] = round(d["net_r"] * risk_usd, 2) if risk_usd else None
        d["fees_r"] = round(d["gross_r"] - d["net_r"], 2)

    def split(pred) -> Dict[str, Any]:
        a = [i for i in fin if pred(i) and i["status"] in ("tp", "sl")]
        b = [i for i in finL if pred(i) and lad_of(i)["status"] != "expired"]
        return {"n": len(a), "wins": sum(1 for i in a if i["status"] == "tp"),
                "r": round(sum((i["res"].get("r") or 0) - fee_r(i) for i in a), 2),
                "n_l": len(b), "wins_l": sum(1 for i in b if (lad_of(i).get("r") or 0) > 0),
                "r_l": round(sum((lad_of(i).get("r") or 0) - fee_r(i) for i in b), 2)}

    ev = []
    for it in rows:
        ev += [(it["t0"], 1), (plain_end(it), -1)]
    cur = mx = 0
    mx_t = None
    for t, d in sorted(ev, key=lambda x: (x[0], x[1])):
        cur += d
        if cur > mx:
            mx, mx_t = cur, t
    late = [i for i in rows if ((i.get("res") or {}).get("late") or {}).get("status") in ("tp", "sl")]
    lw = sum(1 for i in late if i["res"]["late"]["status"] == "tp")
    return {"plain": plain, "ladder": lad,
            "by_side": {s_: split(lambda i, s_=s_: i["dir"] == s_) for s_ in ("LONG", "SHORT")},
            
            "max_open": mx, "max_open_at": mx_t, "max_open_risk_pct": round(mx * risk_pct, 1),
            "late": {"n": len(late), "wins": lw, "r": round(sum(i["res"]["late"].get("r") or 0 for i in late), 2),
                     "same_plans_r": round(sum((i["res"].get("r") or 0) for i in late), 2)}}


def _paper_usd(it: Dict[str, Any], t: Dict[str, Any]) -> Dict[str, Any]:
    """The pretend position in dollars: sized from the account (ticket), so a result in R becomes money, less estimated fees."""
    risk, notional = t.get("risk_usd"), t.get("notional")
    if not risk or not notional:
        return {}
    res = it.get("res") or {}
    fee = notional * 2 * PAPER_FEE_PCT / 100.0
    lad = res.get("ladder") or {}
    plain_r = res.get("r") if res.get("r") is not None else 0.0
    out = {"fees": round(fee, 2), "margin": round(notional / max(t.get("leverage") or 1, 1), 2), "risk": risk, "reward": t.get("reward_usd"),
           "plain": round(plain_r * risk - fee, 2), "plain_gross": round(plain_r * risk, 2)}
    if lad:
        out["ladder"] = round((lad.get("r") or 0.0) * risk - fee, 2)
        out["ladder_gross"] = round((lad.get("r") or 0.0) * risk, 2)
    return out


def _paper_usd_dash(out: List[Dict[str, Any]], equity: Optional[float], now_ms: int) -> Dict[str, Any]:
    def end_plain(d: Dict[str, Any]) -> int:
        r = d.get("res") or {}
        if d.get("status") in ("tp", "sl") and r.get("exit_ms"):
            return int(r["exit_ms"])
        return int((d.get("t0") or now_ms) + PAPER_HORIZON_H * 3_600_000)

    def end_lad(d: Dict[str, Any]) -> int:
        x = (d.get("res") or {}).get("ladder") or {}
        return int(x["exit_ms"]) if x.get("exit_ms") else int((d.get("t0") or now_ms) + PAPER_HORIZON_H * 3_600_000)

    def block(fin: List[Dict[str, Any]], key: str, endf, run: List[Dict[str, Any]]) -> Dict[str, Any]:
        fin = sorted(fin, key=endf)
        net = fees = 0.0
        curve, vals = [], []
        for d in fin:
            u = d["usd"]
            net += u[key]
            fees += u["fees"]
            vals.append(u[key])
            curve.append({"t": endf(d), "n": round(net, 2)})
        return {"n": len(fin), "net": round(net, 2), "fees": round(fees, 2), "best": round(max(vals), 2) if vals else None,
                "worst": round(min(vals), 2) if vals else None, "curve": curve[-200:],
                "pct": round(100 * net / equity, 2) if equity else None,
                "running": round(sum(d["usd"][key] for d in run), 2), "n_running": len(run)}

    have = [d for d in out if d.get("usd") and d["usd"].get("plain") is not None]
    finP = [d for d in have if d["status"] in ("tp", "sl", "expired")]
    finL = [d for d in have if d["usd"].get("ladder") is not None and ((d.get("res") or {}).get("ladder") or {}).get("status") in _LADDER_DONE]
    runP = [d for d in have if d["status"] == "open"]
    runL = [d for d in have if d["usd"].get("ladder") is not None and ((d.get("res") or {}).get("ladder") or {}).get("status") == "open"]
    plain_done = {id(d) for d in finP}
    ladder_done = {id(d) for d in finL}

    def group(keyf) -> Dict[str, Dict[str, Any]]:
        # each rule counts the positions it has closed: the ladder often closes one the fixed rule is still holding
        g: Dict[str, Dict[str, Any]] = {}
        for d in have:
            inP, inL = id(d) in plain_done, id(d) in ladder_done
            if not (inP or inL):
                continue
            for k in keyf(d):
                e = g.setdefault(k, {"n": 0, "plain": 0.0, "wins": 0, "ladder": 0.0, "n_ladder": 0, "wins_ladder": 0})
                if inP:
                    e["n"] += 1
                    e["plain"] += d["usd"]["plain"]
                    e["wins"] += 1 if d["usd"]["plain"] > 0 else 0
                if inL:
                    e["n_ladder"] += 1
                    e["ladder"] += d["usd"]["ladder"]
                    e["wins_ladder"] += 1 if d["usd"]["ladder"] > 0 else 0
        for e in g.values():
            e["plain"] = round(e["plain"], 2)
            e["ladder"] = round(e["ladder"], 2)
        return g

    def blockers(d: Dict[str, Any]) -> List[str]:
        bl = [("chop" if str(b).startswith("chop") else str(b)) for b in (d.get("blocked_by") or [])]
        return bl or ["nothing recorded"]

    def band(d: Dict[str, Any]) -> List[str]:
        v = d.get("interest") or 0
        return ["10 to 11" if v < 11 else "11 to 12" if v < 12 else "12 and above"]

    return {"equity": equity, "plain": block(finP, "plain", end_plain, runP), "ladder": block(finL, "ladder", end_lad, runL),
            "by_blocker": group(blockers), "by_band": group(band)}


PAPER_HISTORY_MAX = 1000     # rows sent to the page's full table (newest first)


def _paper_history(items: List[Dict[str, Any]], equity: Optional[float], risk_pct: float, meta: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Every followed position as one flat row: what it was, how it ended under each rule, and what the screener measured.
    This is the table on the page and the file people download."""
    rows = []
    for it in sorted(items, key=lambda i: i.get("t0") or 0, reverse=True)[:PAPER_HISTORY_MAX]:
        res = it.get("res") or {}
        lad = res.get("ladder") or {}
        row: Dict[str, Any] = {k: it.get(k) for k in ("coin", "dir", "at", "t0", "interest", "tier", "env", "entry", "stop", "target", "status", "past", "dir_from")}
        row.update(r=res.get("r"), be=res.get("be"), be_ms=res.get("be_ms"), mfe=res.get("mfe_r"), mae=res.get("mae_r"), fill=res.get("fill_ms"), exit=res.get("exit_ms"),
                   ls=lad.get("status"), lr=lad.get("r"), lexit=lad.get("exit_ms"), lstop=lad.get("stop"), llevel=lad.get("level"), learly=lad.get("early"),
                   blocked=", ".join(it.get("blocked_by") or []), m=it.get("m") or {}, mr=it.get("mr") or {})
        try:
            u = _paper_usd(it, _paper_ticket(it, equity, risk_pct, meta))
            row.update(usd=u.get("plain"), lusd=u.get("ladder") if lad.get("status") else None)
        except Exception:  # noqa: BLE001
            pass
        rows.append({k: v for k, v in row.items() if v is not None and v != "" and v != {}})
    return rows


def fmt_n(v: float) -> str:
    return f"{v:g}"


TUNE_MIN = 30        # finished positions before the lab suggests any setting change
TUNE_SPLIT_MIN = 10  # finished positions on each side before the alone/sharing split says anything
TUNE_SPLIT_SCANS = 8 # scans on each side before that split is more than a few days of market


def _sr(v: float, dp: int = 1) -> str:
    """A signed R value with a typographic minus, to match the rest of the page."""
    return f"{v:+.{dp}f}R".replace("-", "\u2212")


def _tune_stats(rows: List[Tuple[int, float]], cut: int) -> Dict[str, Any]:
    """Total and average R for a set of (time, R), and the totals before and after `cut` (the held-back split)."""
    rs = [r for _, r in rows]
    old = [r for t, r in rows if t < cut]
    new = [r for t, r in rows if t >= cut]
    return {"n": len(rs), "sum": round(sum(rs), 2), "avg": round(sum(rs) / len(rs), 2) if rs else None,
            "old": round(sum(old), 2), "new": round(sum(new), 2), "n_new": len(new)}


PAPER_TARGET_R = 2.0                              # the target the lab's pretend positions are given
TARGET_TRIES = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0)   # alternatives replayed against it


def _fee_r(it: Dict[str, Any]) -> float:
    """Round-trip cost of one position, in R -- the same calculation the results panels use."""
    try:
        rp = abs(float(it["entry"]) - float(it["stop"]))
        return 2 * PAPER_FEE_PCT / 100 * float(it["entry"]) / rp if rp else 0.0
    except Exception:  # noqa: BLE001
        return 0.0


def _tune_target(fin: List[Tuple[int, Dict[str, Any], float]], cut: int) -> Optional[Dict[str, Any]]:
    """Every finished position replayed at a different target distance.

    res.mfe_r is the furthest a position ever ran in the called direction. A position's life ends at
    its stop, so mfe_r >= T means it really did trade through T before being stopped, and a target
    sitting at T would have filled. That makes this exact rather than a simulation, and it needs no
    re-judge: entry, stop and direction are untouched and only the target moves.
    """
    use = [(t, it) for t, it, _ in fin
           if isinstance((it.get("res") or {}).get("mfe_r"), (int, float))
           and isinstance((it.get("res") or {}).get("r"), (int, float))]
    if len(use) < 10:
        return None
    cands: List[Dict[str, Any]] = []
    csrc: Dict[Any, List[Tuple[int, float]]] = {}
    for T in TARGET_TRIES:
        # Reached the target -> it filled there, minus fees. Never reached it -> the position ended
        # however it actually ended, which is its recorded fixed-rule result.
        rows_T = [(t, round(T - _fee_r(it), 4) if it["res"]["mfe_r"] >= T else float(it["res"]["r"]))
                  for t, it in use]
        hit = sum(1 for _, it in use if it["res"]["mfe_r"] >= T)
        cands.append({"v": T, "lab": f"{T:g}R", "hit": round(100 * hit / len(use)), **_tune_stats(rows_T, cut)})
        csrc[T] = rows_T
    pick = _tune_pick(cands, PAPER_TARGET_R, len(use), "the target distance")
    # Every target can lose money at once, and then "worth testing" would be recommending the
    # least-bad loss as though it were a gain. Say that plainly instead.
    if pick.get("state") == "test":
        best = next((c for c in cands if c["v"] == pick.get("best")), None)
        now = next((c["sum"] for c in cands if c["v"] == PAPER_TARGET_R), None)
        if best and best["sum"] <= 0 and now is not None:
            pick = {"state": "mixed", "best": best["v"], "have": len(use), "need": TUNE_MIN,
                    "say": f"A {best['v']:g}R target would have lost {abs(best['sum']):.1f}R where the current one lost "
                           f"{abs(now):.1f}R, so it is less bad rather than good. No target made money across every "
                           "position, which points at which coins get followed rather than at where the target sits."}
    h1 = next((c["hit"] for c in cands if c["v"] == 1.0), None)
    h2 = next((c["hit"] for c in cands if c["v"] == PAPER_TARGET_R), None)
    reach = (f" Of these positions {h2}% ever reached {PAPER_TARGET_R:g}R and {h1}% reached 1R."
             if None not in (h1, h2) else "")
    return {"key": "target_r", "name": "Target distance", "current": PAPER_TARGET_R, "unit": "R",
            "where": "Setup Wizard: Ataria, Crypto/Screener, scoring.min_rr_feasibility (and min_rr_good in your trading plan)",
            "label": "Target at", "rows": cands, "curve": _tune_curve(csrc), **pick,
            "newest": max((t for t, _ in use), default=None), "waiting": "finished positions",
            "note": "Each position replayed at a different target, using the furthest it actually ran. A position stops "
                    "being followed when it hits its stop, so if it ran past a nearer target it would have filled there. "
                    "Entry, stop and direction never change -- only the target. This is the fixed rule without the "
                    "guardian ladder, so it does not line up with the ladder row above it." + reach}


PAPER_CURVE_MAX = 90          # points drawn per line on a Suggested settings chart
PAPER_CURVE_MIN = 6           # below this, the numbers are shown instead: a line through 5 points misleads


def _jskey(v: Any) -> str:
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _tune_curve(src: Dict[str, List[Tuple[int, float]]]) -> Optional[Dict[str, Any]]:
    """The running total in R for each candidate value, all on one time axis, so the lines can be compared directly.
    A value that took no position at a given moment simply carries its line flat."""
    ts = sorted({t for rows in src.values() for t, _ in rows})
    if len(ts) < PAPER_CURVE_MIN or not src:     # too few moments to draw a line anyone can read
        return None
    if len(ts) > PAPER_CURVE_MAX:          # thin the axis, keeping the first and last
        step = (len(ts) - 1) / (PAPER_CURVE_MAX - 1)
        ts = [ts[min(len(ts) - 1, int(round(i * step)))] for i in range(PAPER_CURVE_MAX)]
        ts = sorted(set(ts))
    out: Dict[str, List[float]] = {}
    for lab, rows in src.items():
        rows = sorted(rows)
        run, j, line = 0.0, 0, []
        for t in ts:
            while j < len(rows) and rows[j][0] <= t:
                run += rows[j][1]
                j += 1
            line.append(round(run, 2))
        out[_jskey(lab)] = line
    return {"t": ts, "v": out}


def _tune_pick(cands: List[Dict[str, Any]], cur: Any, n_base: int, what: str) -> Dict[str, Any]:
    """The candidate value the data favours over the current one: more total R on the older 60% of positions AND on the
    newer 40% (the held-back part), by at least 1R each. Otherwise keep, or too early."""
    if n_base < TUNE_MIN:
        return {"state": "early", "have": n_base, "need": TUNE_MIN,
                "say": f"{n_base} of {TUNE_MIN} finished positions so far. Too early to suggest a change to {what}."}
    base = next((c for c in cands if c["v"] == cur), None)
    if not base:
        return {"state": "early", "have": 0, "need": TUNE_MIN, "say": f"No finished positions at the current {what} yet."}
    better = [c for c in cands if c["v"] != cur and c["n"] >= 10 and c["new"] - base["new"] >= 1 and c["old"] - base["old"] >= 1]
    if not better:
        newer = [c for c in cands if c["v"] != cur and c["n"] >= 10 and c["new"] - base["new"] >= 1]
        tail = (f" {newer[0]['v']} did better on the newer positions only ({newer[0]['new'] - base['new']:+.1f}R), so it's one to watch."
                if newer else "")
        return {"state": "keep", "best": cur, "have": n_base, "need": TUNE_MIN, "say": f"Keep it. No other value did better on both the older and the newer positions.{tail}"}
    b = max(better, key=lambda c: c["sum"])
    return {"state": "test", "best": b["v"], "have": n_base, "need": TUNE_MIN, "say": f"Worth testing {b['v']}: it made {b['sum'] - base['sum']:+.1f}R more in total, and the gain held on "
            f"the newer positions ({b['new'] - base['new']:+.1f}R) as well as the older ones."}


# screener readings that map onto an Ataria setting: pattern key -> (setting, where it lives)
TUNE_IND = {
    "chop": ("the choppiness level where Ataria calls a coin ranging", "Setup Wizard: Ataria, Crypto/Screener, regime_detection.chop_ranging_threshold"),
    "er": ("the stop-hostility efficiency-ratio threshold", "Setup Wizard: Ataria, market analysis, stop hostility"),
    "range_atr": ("the stop-hostility range-to-ATR threshold", "Setup Wizard: Ataria, market analysis, stop hostility"),
    "overextended": ("the overextension (extreme drive) threshold", "Setup Wizard: Ataria, Crypto/Screener, overextension_drive.extreme_drive_threshold"),
    "vol_x": ("the volume needed for a trend to resume", "Setup Wizard: Ataria, market analysis, trend_continuation.min_resumption_volume_ratio"),
    "room_atr": ("the minimum reward-to-risk a setup needs", "Setup Wizard: Ataria, Crypto/Screener, scoring.min_rr_feasibility"),
    "macro": ("a rule in your plan about trading against the market's direction", "your trading plan (a rule for the entry analyst)"),
}
TUNE_IND_SIDE = 30   # positions needed on each side of a reading's split before it can suggest a change


def _tune_indicators(fin: List[Tuple[int, Dict[str, Any], float]], pat: Optional[Dict[str, Any]], cut: int) -> Dict[str, Any]:
    """One quiet row for the screener readings: names the closest candidate while none qualifies, and only suggests a change
    when a reading is strong in the pattern search, held on the newer positions, and has TUNE_IND_SIDE+ positions per side."""
    mets = [m for m in (pat or {}).get("metrics") or [] if m.get("key") in TUNE_IND and len(m.get("groups") or []) >= 2]
    row: Dict[str, Any] = {"key": "indicators", "name": "Indicator filters", "where": "", "current": None, "unit": "", "rows": []}
    if not mets:
        row.update(state="early", have=0, need=TUNE_IND_SIDE,
                   say=f"Watching {len(TUNE_IND)} screener readings. None has enough finished positions to compare yet.",
                   note="A reading is only suggested once it is strong, holds on the newer positions, and has "
                        f"{TUNE_IND_SIDE}+ positions on each side.")
        return row

    def side_n(m: Dict[str, Any]) -> int:
        return min(g["n"] for g in m["groups"])
    ready = [m for m in mets if m.get("state") == "strong" and (m.get("check") or {}).get("state") == "holds" and side_n(m) >= TUNE_IND_SIDE]
    if not ready:
        close = max(mets, key=lambda m: m.get("t") or 0)
        gs = sorted(close["groups"], key=lambda g: -g["avg_r"])
        row.update(state="early", have=side_n(close), need=TUNE_IND_SIDE,
                   say=(f"Watching {len(TUNE_IND)} screener readings; nothing is ready. Closest so far: {close['name'].lower()}, "
                        f"\"{gs[0]['label']}\" averaging {gs[0]['avg_r']:+.2f}R against {gs[-1]['avg_r']:+.2f}R "
                        f"(smaller side {side_n(close)} of the {TUNE_IND_SIDE} needed)."),
                   note="Each reading maps onto an Ataria setting. A change is only suggested once the reading is strong, holds on the "
                        f"newer positions, and has {TUNE_IND_SIDE}+ positions on each side, because with this many readings some look good by luck.")
        return row
    m = max(ready, key=lambda m: m.get("t") or 0)
    gs = m["groups"]
    best = max(gs, key=lambda g: g["avg_r"])
    get = _PM_GET.get(m["key"])
    allr = [(t, r) for t, it, r in fin]
    keep = []
    for t, it, r in fin:
        if _paper_group(it, m) == best["label"]:
            keep.append((t, r))
    a, k = _tune_stats(allr, cut), _tune_stats(keep, cut)
    setting, where = TUNE_IND[m["key"]]
    row.update(state="test", where=where, current="all", have=side_n(m), need=TUNE_IND_SIDE,
               rows=[{"v": "all", "lab": "every coin", **a}, {"v": "best", "lab": f"only {best['label']}", **k}],
               curve=_tune_curve({"all": allr, "best": keep}),
               say=(f"Worth testing: {m['name'].lower()}. Coins with \"{best['label']}\" averaged {best['avg_r']:+.2f}R, and the "
                    f"difference held on the newer positions. That points at {setting}."),
               note="The replay keeps only that side of the split. Ataria's settings decide which coins get scored, so check what the "
                    "setting does before changing it, and change one thing at a time.")
    return row


def _version_split(fin: List[Tuple[int, Dict[str, Any], float]], cut: int,
                   min_stamped: float = 0.6, min_gap: float = 0.4) -> Optional[Dict[str, Any]]:
    """Whether an Ataria version change sits inside the window these rows are judged on, and how it lines
    up with the older/newer split every row uses.

    This matters because a row only suggests a change when the alternative also won on the newer positions.
    That test assumes both halves were screened the same way. When a new Ataria version arrives mid-window
    they were not: 0.4.3, for one, fixed the Coinbase and Gemini 4-hour candles and put about thirty coins a
    scan back into the pool. If nearly all the newer positions come from the new version, "it held on the
    newer positions" may be describing the upgrade rather than the setting.

    Returns None when there is nothing to warn about: one version only, too few stamped scans to tell, or a
    version change spread evenly across both halves (which confounds nothing)."""
    if not fin:
        return None
    stamped = [(t, str(((it.get("mr") or {}).get("ataria_v"))))
               for t, it, _r in fin if ((it.get("mr") or {}).get("ataria_v"))]
    first_seen: Dict[str, int] = {}
    if len(stamped) >= max(4, int(len(fin) * min_stamped)):
        for t, v in stamped:
            first_seen[v] = min(first_seen.get(v, t), t)
    pairs, boundary = stamped, None
    if len(first_seen) < 2:
        # Per-scan version stamps only started recently, so the upgrade that matters most is usually
        # older than them. Ataria's manifest records when the installed version arrived: a scan that
        # started before that ran on an earlier version, whatever it was called.
        v_now, at = _ataria_install()
        if not v_now or not at:
            return None
        pairs = [(t, str(v_now) if t >= at else "earlier") for t, _it, _r in fin]
        kinds = {v for _t, v in pairs}
        n_after = sum(1 for _t, v in pairs if v == str(v_now))
        if n_after < max(5, int(len(fin) * 0.10)):
            # Effectively everything predates the installed version: too few positions have finished on it
            # to compare against. There is no boundary to straddle, but the rows describe an Ataria you are
            # no longer running, which is worth saying more loudly than a mid-window change. A single
            # position on the new version would otherwise slip through the share test below and say nothing.
            return {"version": str(v_now), "at": _iso(at / 1000.0), "all_before": True, "inferred": True,
                    "versions": ["earlier", str(v_now)], "n_old": len(fin) - n_after, "n_new": n_after,
                    "share_old": 0, "share_new": 0}
        if len(kinds) < 2:
            return None
        newest, boundary = str(v_now), int(at)
    else:
        newest = max(first_seen, key=lambda v: first_seen[v])
        boundary = first_seen[newest]
    n_old = sum(1 for t, _v in pairs if t < cut) or 0
    n_new = sum(1 for t, _v in pairs if t >= cut) or 0
    if not n_old or not n_new:
        return None
    share_old = sum(1 for t, v in pairs if t < cut and v == newest) / n_old
    share_new = sum(1 for t, v in pairs if t >= cut and v == newest) / n_new
    if share_new - share_old < min_gap:
        return None      # the change falls across both halves, so it is not what the split is measuring
    return {"version": newest, "at": _iso(boundary / 1000.0),
            "share_new": round(share_new * 100), "share_old": round(share_old * 100),
            "versions": sorted(first_seen, key=lambda v: first_seen[v]) or ["earlier", newest],
            "inferred": not first_seen,
            "n_old": n_old, "n_new": n_new}


def _paper_tuning(items: List[Dict[str, Any]], cur: Dict[str, Any], pat: Optional[Dict[str, Any]] = None,
                  meta: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Watchlist findings turned into the Ataria settings they would tune, each replayed over the finished pretend positions
    at a few values. Only suggests a change when it held on the newer positions too. Pretend positions are the coins the AI
    skipped, so this says what taking them by the rule would have done, not what the AI itself would do."""
    fin = [(int(it.get("t0") or 0), it, _paper_result_r(it)) for it in items]
    fin = [(t, it, r) for t, it, r in fin if r is not None]
    fin.sort(key=lambda x: x[0])
    out: List[Dict[str, Any]] = []
    if not fin:
        return out
    cut = fin[int(len(fin) * 0.6)][0] if len(fin) > 1 else fin[0][0] + 1
    if meta is not None:
        try:
            meta["versions"] = _version_split(fin, cut)
        except Exception:  # noqa: BLE001  a warning must never cost the rows themselves
            meta["versions"] = None

    # 1. the interest cutoff the lab follows coins from.
    # This is NOT the plan's score_threshold, though both sit near 10 and the two were once wired
    # together by mistake. The plan's threshold is the entry analyst's conviction score out of 13
    # (structure + maturity + catalyst). "Interest" is the screener's pre-filter: 70% log-volume,
    # 30% 24-hour move -- a liquidity-and-activity rank, so majors score high whatever the setup.
    thr = PAPER_MIN_INTEREST
    vals = sorted({8.0, 9.0, 10.0, 10.5, 11.0, 11.5, 12.0} | ({float(thr)} if isinstance(thr, (int, float)) else set()))
    cands, csrc = [], {}
    for v in vals:
        rows_v = [(t, r) for t, it, r in fin if (it.get("interest") or 0) >= v]
        st = _tune_stats(rows_v, cut)
        if st["n"]:
            cands.append({"v": v, **st})
            csrc[v] = rows_v
    nb = len(fin)        # every finished position, whatever its score, takes part in this comparison
    out.append({"key": "score_threshold", "name": "Screener interest cutoff",
                "where": "the lab's own cutoff, not an Ataria setting", "current": thr, "unit": "+",
                "label": "Coins scoring", "rows": cands, "curve": _tune_curve(csrc), **_tune_pick(cands, thr, nb, "the interest cutoff"),
                "newest": max((t for t, _, _ in fin), default=None), "waiting": "finished positions",
                "note": "Interest is the screener's pre-filter: 70% trading volume, 30% 24-hour move. It ranks how liquid and "
                        "busy a coin is, not how good the setup is, so this row compares quiet coins against active ones. It is "
                        "not your plan's score_threshold, which is the AI's conviction score out of 13."})

    # 2. max positions: the best N coins (by score) from each scan, scan by scan
    halt = cur.get("max_positions")
    by: Dict[int, List[Tuple[int, Dict[str, Any], float]]] = {}
    for t, it, r in fin:
        if (it.get("interest") or 0) >= thr:
            by.setdefault(t, []).append((t, it, r))
    if by:
        top = max(len(v) for v in by.values())
        cands, csrc = [], {}
        for nmax in range(1, top + 1):
            rows = [(t, r) for v in by.values() for t, it, r in sorted(v, key=lambda x: -(x[1].get("interest") or 0))[:nmax]]
            cands.append({"v": nmax, **_tune_stats(rows, cut)})
            csrc[nmax] = rows
        hv = min(int(halt), top) if isinstance(halt, (int, float)) else None     # above the busiest scan, all coins are taken
        nb = sum(len(v) for v in by.values())
        pick = _tune_pick(cands, hv, nb, "max positions")
        # did coins that arrived alone in a scan do better or worse than coins that arrived with others?
        alone_s = [v for v in by.values() if len(v) == 1]
        shared_s = [v for v in by.values() if len(v) > 1]
        al = _tune_stats([(t, r) for v in alone_s for t, it, r in v], cut)
        sh = _tune_stats([(t, r) for v in shared_s for t, it, r in v], cut)
        split = {"alone": {**al, "scans": len(alone_s)}, "sharing": {**sh, "scans": len(shared_s)}}
        if al["n"] < TUNE_SPLIT_MIN or sh["n"] < TUNE_SPLIT_MIN:
            thin = "alone" if al["n"] < sh["n"] else "sharing"
            split["say"] = (f"Alone in a scan: {al['n']} finished, {_sr(al['sum'])}. Sharing a scan: {sh['n']} finished, {_sr(sh['sum'])}. "
                            f"Too few on the {thin} side ({min(al['n'], sh['n'])} of {TUNE_SPLIT_MIN}) to read anything into it yet.")
        else:
            lead = "sharing" if sh["avg"] > al["avg"] else "alone"
            few = min(len(alone_s), len(shared_s))
            split["say"] = (f"Coins that arrived {'with others' if lead == 'sharing' else 'alone'} have done better: "
                            f"alone {al['n']} finished, {_sr(al['sum'])} ({_sr(al['avg'], 2)} each); sharing {sh['n']} finished, "
                            f"{_sr(sh['sum'])} ({_sr(sh['avg'], 2)} each)."
                            + (f" Careful though: only {few} scans on the smaller side, so this is a few days of market rather than a pattern."
                               if few < TUNE_SPLIT_SCANS else ""))
        out.append({"key": "max_positions", "name": "Max open positions", "where": "Setup Wizard: Ataria, Crypto/Screener, Max open positions",
                    "current": halt, "unit": "", "label": "Best per scan", "rows": cands, "curve": _tune_curve(csrc), **pick, "split": split,
                    "newest": max(by, default=None), "waiting": f"coins scoring {fmt_n(thr)}+",
                    "note": f"Takes the coins with the highest screener interest from each scan, up to the number. The busiest scan had {top}; "
                            "positions still open from earlier scans are not counted, so this is a rough guide."})

    # 3. stop-hostility gate (Ataria 0.4): leave out hostile coins deeper than the margin
    gate = cur.get("deep_gate")
    withm = [(t, it, r) for t, it, r in fin if (it.get("m") or {}).get("hostility") == "hostile" and (it.get("m") or {}).get("host_margin") is not None]
    post = [(t, it, r) for t, it, r in fin if (it.get("mr") or {}).get("ataria") == "0.4 or later"]
    cands, csrc = [], {}
    for g in sorted({10.0, 20.0, 30.0} | ({float(gate)} if isinstance(gate, (int, float)) else set())):
        keep = [(t, r) for t, it, r in post if not ((it.get("m") or {}).get("hostility") == "hostile"
                                                     and (it.get("m") or {}).get("host_margin") is not None and it["m"]["host_margin"] < -g)]
        cands.append({"v": g, **_tune_stats(keep, cut)})
        csrc[g] = keep
    pick = _tune_pick(cands, float(gate) if isinstance(gate, (int, float)) else None, len(post), "the hostility gate") if len(withm) >= 10 else \
        {"state": "early", "have": len(withm), "need": 10, "say": f"{len(withm)} finished hostile coins with a margin so far (Ataria 0.4 started recording it on 17 Nov). Needs about 10 before comparing."}
    out.append({"key": "deep_gate", "name": "Stop-hostility gate", "where": "Setup Wizard: Ataria, market analysis, stop hostility: deep gate margin",
                "current": gate, "unit": "%", "label": "Leave out deeper than", "rows": cands, "curve": _tune_curve(csrc), **pick,
                "newest": max((t for t, _, _ in withm), default=None), "waiting": "hostile coins carrying a margin",
                "note": "Only scans from Ataria 0.4 on. Coins deeper than the current gate never reach the screener's list, so looser values can't be tested."})

    # 4. the guardian ladder: yours, the same ladder starting later, and a plain fixed stop and target, on the same positions
    thr_v = thr if isinstance(thr, (int, float)) else PAPER_MIN_INTEREST
    keys = [str(int(round(x * 100))) for x in PAPER_ALT_STARTS]

    def ok(it: Dict[str, Any]) -> bool:
        res = it.get("res") or {}
        alt = res.get("alt") or {}
        return ((res.get("ladder") or {}).get("status") in _LADDER_DONE
                and all((alt.get(k) or {}).get("status") in _LADDER_DONE for k in keys))
    same = [(t, it, r) for t, it, r in fin if ok(it)]
    at_thr = [x for x in same if (x[1].get("interest") or 0) >= thr_v]
    use, tag = (at_thr, f"{fmt_n(thr_v)}+ coins") if len(at_thr) >= TUNE_MIN else (same, "every followed coin")
    first = (guardian_ladder() or [{"trigger": 0}])[0]["trigger"]
    yours_rows = [(t, r) for t, it, r in use]
    cands = [{"v": "yours", "lab": f"yours ({int(round(first * 100))}%)", **_tune_stats(yours_rows, cut)}]
    csrc = {"yours": yours_rows}
    for k in keys:
        rows_k = [(t, it["res"]["alt"][k]["r"]) for t, it, _ in use]
        cands.append({"v": k, "lab": f"from {k}%", **_tune_stats(rows_k, cut)})
        csrc[k] = rows_k
    pick = _tune_pick(cands, "yours", len(use), "the guardian ladder")
    lab = {c["v"]: c["lab"] for c in cands}
    if pick["state"] == "test":
        b0 = next(c for c in cands if c["v"] == pick["best"])
        base = cands[0]
        pick["say"] = (f"Worth testing break-even at {pick['best']}% of the way: "
                       f"{b0['sum'] - base['sum']:+.1f}R against your ladder on the same {base['n']} positions, and it held on the newer ones too.")
    elif pick["state"] == "keep":
        pick["say"] = f"Keep your ladder: no later start did better on both the older and the newer positions ({len(use)} positions, {tag})."
    out.append({"key": "ladder", "name": "Guardian ladder", "where": "your guardian (mytradingaccount.py): raw_levels",
                "current": "yours", "unit": "", "label": "Managed by", "rows": cands, "curve": _tune_curve(csrc), **pick,
                "note": f"The same {len(use)} finished positions ({tag}) run through your ladder and the same ladder with break-even starting later"
                        + (", each with the guardian's 48-hour break-even and early close." if (_GUARD_CACHE.get("rules") or guardian_rules()).get("be_hours") else ".")})
    try:
        tr = _tune_target(fin, cut)
        if tr:
            out.append(tr)
    except Exception as ex:  # noqa: BLE001
        logger.warning("trading lab: target row failed: %s", ex)

    try:
        out.append(_tune_indicators(fin, pat, cut))
    except Exception as ex:  # noqa: BLE001
        logger.warning("trading lab: indicator row failed: %s", ex)
    return out


def _tune_current(V: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cur: Dict[str, Any] = {"score_threshold": None, "max_positions": None, "deep_gate": None}
    try:
        for row in plan_settings().get("variables") or []:
            if row.get("name") == "score_threshold":
                cur["score_threshold"] = float(_num_or(row.get("value")))
    except Exception:  # noqa: BLE001
        pass
    mp = _cfg_get(SCREENER + ".risk_limits.max_positions")
    if mp is None:
        try:
            snap = _mirror_json("watch.json", 600)
            mp = ((((snap or {}).get("data") or {}).get("rule") or {}).get("tune_cur") or {}).get("max_positions")
        except Exception:  # noqa: BLE001
            mp = None
    cur["max_positions"] = float(mp) if isinstance(mp, (int, float)) else None
    dg = None
    for k in ("skills.nexus.khromalabs.ataria.crypto.framework.market_analysis_service.stop_hostility.deep_gate_margin_pct",
              "skills.nexus.khromalabs.ataria.crypto.analysis.stop_hostility.deep_gate_margin_pct",
              "market_analysis.stop_hostility.deep_gate_margin_pct"):
        dg = _cfg_get(k)
        if dg is not None:
            break
    cur["deep_gate"] = float(dg) if isinstance(dg, (int, float)) else 30.0
    cur["deep_gate_src"] = "your setting" if isinstance(dg, (int, float)) else "Ataria default"
    if cur["score_threshold"] is None:
        cur["score_threshold"] = PAPER_MIN_INTEREST
    return cur


def paper_data(limit: int = 60) -> Dict[str, Any]:
    """What the lab's Watchlist tab shows: open hypothetical positions as order tickets, the finished ones, and a scorecard."""
    st = _load_paper()
    items = st.get("items") or {}
    meta = _hl_meta()
    try:
        px = {r["coin"].upper(): r["px"] for r in (market_live().get("rows") or []) if r.get("coin")}
    except Exception:  # noqa: BLE001
        px = {}
    risk_pct = 2.0
    risk_pct_out: Optional[float] = None
    try:
        for row in plan_settings().get("variables") or []:
            v = _num_or(row.get("value"))
            if row.get("name") == "risk_pct_good" and isinstance(v, (int, float)):
                risk_pct = float(v)
            elif row.get("name") == "risk_pct_outstanding" and isinstance(v, (int, float)):
                risk_pct_out = float(v)
    except Exception:  # noqa: BLE001
        pass
    now_ms = int(datetime.now().timestamp() * 1000)
    # positions opened under an earlier, lower threshold stay in the file but are not shown or counted
    rows = sorted((i for i in items.values() if (i.get("interest") or 0) >= PAPER_MIN_INTEREST), key=lambda i: i.get("t0") or 0, reverse=True)
    equity = _latest_equity(items.values())
    out, tally = [], {"tp": 0, "sl": 0, "expired": 0, "open": 0, "r_sum": 0.0}
    by_block: Dict[str, Dict[str, int]] = {}
    for it in rows:
        res = it.get("res") or {}
        stt = it.get("status")
        if stt in ("tp", "sl", "expired", "open"):
            tally[stt] += 1
        if stt in ("tp", "sl"):
            tally["r_sum"] += res.get("r") or 0
            for b in it.get("blocked_by") or []:
                b = "chop" if b.startswith("chop") else b
                e = by_block.setdefault(b, {"tp": 0, "sl": 0})
                e[stt] += 1
        d = {k: it.get(k) for k in ("coin", "dir", "interest", "at", "t0", "entry", "stop", "target", "blocked_by", "tier", "env", "past", "status", "m")}
        d["res"] = {k: res.get(k) for k in ("r", "mfe_r", "mae_r", "fill_ms", "exit_ms", "ambiguous", "rr_planned", "checked_at", "late", "ladder")}
        d["px_now"] = px.get(it["coin"])
        rp = abs(it["entry"] - it["stop"]) or None
        sg = 1 if it["dir"] == "LONG" else -1
        d["drift_r"] = round(sg * (d["px_now"] - it["entry"]) / rp, 2) if (d["px_now"] and rp) else None
        # an order ticket only for a fresh position (the last two scans): an older one is already running, its entry is history
        d["fresh"] = stt == "open" and (now_ms - (it.get("t0") or 0)) < 8 * 3_600_000
        # every position gets its order, sized from today's account, so its result can be shown in dollars
        d["ticket"] = _paper_ticket(it, equity, risk_pct, meta, risk_pct_out)
        d["usd"] = _paper_usd(it, d["ticket"])
        out.append(d)
    done = tally["tp"] + tally["sl"]
    dash = _paper_dash(rows, equity, risk_pct, now_ms)
    dash["usd"] = _paper_usd_dash(out, equity, now_ms)
    try:
        patterns = _paper_patterns([i for i in items.values() if (i.get("interest") or 0) >= PAPER_TRACK_MIN])
    except Exception as ex:  # noqa: BLE001
        logger.warning("trading lab: pattern search failed: %s", ex)
        patterns = None
    try:
        history = _paper_history([i for i in items.values() if (i.get("interest") or 0) >= PAPER_TRACK_MIN], equity, risk_pct, meta)
    except Exception as ex:  # noqa: BLE001
        logger.warning("trading lab: history table failed: %s", ex)
        history = []
    try:     # your 20-past routine: every coin it looked at, as live (shorts on the fixed rule, longs on the ladder)
        r20_items = list((st.get("r20") or {}).values())
        r20_history = _paper_history(r20_items, equity, risk_pct, meta)
        extra = {f"{i.get('coin')}|{i.get('dir')}|{i.get('t0')}": i for i in r20_items}
        for h in r20_history:
            it = extra.get(f"{h.get('coin')}|{h.get('dir')}|{h.get('t0')}") or {}
            h.update(qual=it.get("qual"), why=it.get("why"))
            if it.get("fixed"):
                for k in ("ls", "lr", "lusd", "lexit", "lstop", "llevel", "learly"):
                    h.pop(k, None)
                h["fixed"] = True
        r20_skips = list(st.get("r20_skip") or [])[-R20_SKIP_KEEP:]
        try:     # how far the lab has got through the routine's reports (it reads them oldest first, a few a refresh)
            cut = datetime.now().astimezone() - timedelta(days=R20_DAYS)
            names = [x.name for x in _reports_dir().iterdir() if "deterministic" in x.name and x.name.endswith(".md")
                     and (_report_dt(x.name) or cut) > cut]
            seen = st.get("r20_seen") or {}
            r20_progress = {"read": sum(1 for n in names if n in seen), "total": len(names)}
        except Exception:  # noqa: BLE001
            r20_progress = None
    except Exception as ex:  # noqa: BLE001
        logger.warning("trading lab: 20-past table failed: %s", ex)
        r20_history, r20_skips, r20_progress = [], [], None
    try:
        batches = _paper_batches([i for i in items.values()], patterns)
        bidx = batches.pop("_idx", {})
        for h in history:
            b = bidx.get(f"{h.get('coin')}|{h.get('dir')}|{h.get('t0')}")
            if b:
                h.update({k: v for k, v in b.items() if v is not None})
    except Exception as ex:  # noqa: BLE001
        logger.warning("trading lab: batches failed: %s", ex)
        batches = None
    try:
        tune_cur = _tune_current()
        tune_meta: Dict[str, Any] = {}
        tuning = _paper_tuning(list(items.values()), tune_cur, patterns, tune_meta)
    except Exception as ex:  # noqa: BLE001
        logger.warning("trading lab: tuning failed: %s", ex)
        tune_cur, tuning, tune_meta = {}, [], {}
    try:
        paths = _paper_paths(rows, out, patterns)
    except Exception as ex:  # noqa: BLE001
        logger.warning("trading lab: trade graph data failed: %s", ex)
        paths = {}
    return {"items": out[:limit], "total": len(out), "dash": dash, "patterns": patterns, "history": history, "r20_history": r20_history, "r20_skips": r20_skips, "r20_progress": r20_progress, "paths": paths, "batches": batches, "tuning": tuning, "tune_versions": tune_meta.get("versions"),
            "recalc": {"done": sum(1 for i in items.values() if i.get("rv") == PAPER_RULES_V), "total": len(items)},
            "fresh": _freshness(items),
            "tally": {**tally, "closed": done, "win_rate": round(100 * tally["tp"] / done, 1) if done else None,
                      "avg_r": round(tally["r_sum"] / done, 2) if done else None, "by_blocker": by_block},
            "rule": {"min_interest": PAPER_MIN_INTEREST, "atr_mult": PAPER_ATR_MULT, "rr": PAPER_RR, "horizon_h": PAPER_HORIZON_H,
                     "leverage": PAPER_LEVERAGE, "risk_pct": risk_pct, "risk_pct_out": risk_pct_out, "equity": equity, "fee_pct": PAPER_FEE_PCT,
                     "late_min": PAPER_LATE_MIN, "ladder": guardian_ladder(), "guard": guardian_rules(), "tune_cur": tune_cur},
            "since": min((i.get("at") for i in rows if i.get("at")), default=None)}



# ---------------------------------------------------------------------------
# Market pulse: live Hyperliquid tape (cached) + the screener's macro mood per scan
# ---------------------------------------------------------------------------
_MKT_CACHE: Dict[str, Any] = {"t": 0.0, "data": None}


def market_live(top_n: int = 60, max_age: float = 50.0) -> Dict[str, Any]:
    """Prices, 24h breadth and funding for the most-traded Hyperliquid perps. Public data, cached ~1 min."""
    now = datetime.now().timestamp()
    if _MKT_CACHE["data"] and now - _MKT_CACHE["t"] < max_age:
        return _MKT_CACHE["data"]
    try:
        meta, ctxs = _hl_post({"type": "metaAndAssetCtxs"}, timeout=8.0)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)[:200]}
    rows = []
    for u, c in zip(meta.get("universe", []), ctxs):
        if u.get("isDelisted"):
            continue
        mark, prev = _num(c.get("markPx")), _num(c.get("prevDayPx"))
        if not mark or not prev:
            continue
        rows.append({"coin": u.get("name"), "px": mark, "chg": (mark / prev - 1) * 100,
                     "vol": _num(c.get("dayNtlVlm")) or 0.0, "funding": _num(c.get("funding")) or 0.0,
                     "oi": (_num(c.get("openInterest")) or 0.0) * mark})
    rows.sort(key=lambda r: r["vol"], reverse=True)
    top = rows[:top_n]
    oi = sum(r["oi"] for r in top) or 1.0
    fund_8h = sum(r["funding"] * r["oi"] for r in top) / oi * 8 * 100  # OI-weighted, % per 8h
    pick = {r["coin"]: r for r in rows}
    _MKT_CACHE["marks"] = {r["coin"]: r["px"] for r in rows}
    data = {
        "ok": True, "at": datetime.now().astimezone().isoformat(timespec="seconds"), "universe": len(top),
        "majors": [{"coin": k, "px": pick[k]["px"], "chg": round(pick[k]["chg"], 2)} for k in ("BTC", "ETH", "SOL") if k in pick],
        "up": sum(1 for r in top if r["chg"] > 0.1), "down": sum(1 for r in top if r["chg"] < -0.1),
        "moves": sorted(round(r["chg"], 2) for r in top),
        "median_chg": round(sorted(r["chg"] for r in top)[len(top) // 2], 2) if top else None,
        "funding_8h": round(fund_8h, 4),
        "best": [{"coin": r["coin"], "chg": round(r["chg"], 1)} for r in sorted(top, key=lambda r: -r["chg"])[:3]],
        "worst": [{"coin": r["coin"], "chg": round(r["chg"], 1)} for r in sorted(top, key=lambda r: r["chg"])[:3]],
    }
    _MKT_CACHE.update(t=now, data=data)
    return data


def pulse_history(runs: List[Dict[str, Any]], n: int = 42) -> List[Dict[str, Any]]:
    out = []
    for r in runs[-n:]:
        m = r.get("macro") or {}
        if m.get("score") is None:
            continue
        decs = r.get("decisions") or []
        out.append({"t": r.get("started"), "score": m["score"], "env": r.get("environment"),
                    "drive": m.get("drive"), "chop": m.get("chop"),
                    # what the scan did, for the markers under the mood graph
                    "ai": (r.get("steps") or {}).get("entry_analyst") == "ran",
                    "n_dec": len(decs), "n_in": sum(1 for d in decs if d.get("entered")),
                    "n_act": sum(1 for c in (r.get("candidates") or []) if c.get("tier") == "actionable")})
    return out


# ---------------------------------------------------------------------------
# Live trades: open positions + pending entries with stop / target / guardian ladder
# Read-only (public info API with the wallet address).
# ---------------------------------------------------------------------------
_LIVE_CACHE: Dict[str, Any] = {"t": 0.0, "data": None, "fills_t": 0.0, "fills": []}
_DEFAULT_LADDER = [(0.90, 0.74), (0.80, 0.62), (0.70, 0.50), (0.60, 0.36), (0.50, 0.23), (0.40, 0.10), (0.30, 0.01)]


def guardian_rules() -> Dict[str, Any]:
    """The guardian's time and proximity rules, read from the guardian skill (mytradingaccount.py), for the Watchlist's
    simulation: break-even after N hours in profit (with its buffer), and the early close once price has covered a share
    of the way from entry to a loss-side stop (Ataria 0.4's guardian; older ones had no working proximity rule)."""
    try:
        w = _mirror_json("watch.json", 600)
        g = (((w or {}).get("data") or {}).get("rule") or {}).get("guard")
        if isinstance(g, dict) and g.get("source"):
            return {**g, "source": "trading machine"}
    except Exception:  # noqa: BLE001
        pass
    out: Dict[str, Any] = {"be_hours": None, "be_buffer_pct": 0.1, "proximity": None, "source": "not found"}
    try:
        txt = (Path(__file__).resolve().parent / "mytradingaccount.py").read_text(encoding="utf-8", errors="replace")
        for key, pat in (("be_hours", r"self\.breakeven_protect_hours\s*(?::[^=\n]*)?=\s*([0-9.]+)"),
                         ("be_buffer_pct", r"self\.breakeven_buffer_pct\s*(?::[^=\n]*)?=\s*([0-9.]+)"),
                         ("proximity", r"self\.guardian_proximity_traverse_pct\s*(?::[^=\n]*)?=\s*([0-9.]+)"),
                         ("long_max_chg24", r"\bENTRY_LONG_MAX_CHG24\s*=\s*(-?[0-9.]+)"),      # a routine's own limits on longs, if it has them
                         ("long_min_interest", r"\bENTRY_MIN_INTEREST\s*=\s*([0-9.]+)")):
            mm = re.search(pat, txt)
            if mm:
                out[key] = float(mm.group(1))
        out["source"] = "guardian skill"
    except Exception:  # noqa: BLE001
        pass
    if out["proximity"] is not None and not (0 < out["proximity"] < 1):
        out["proximity"] = None
    return out


def _guardian_rows() -> List[Dict[str, Any]]:
    """The guardian's own values as settings rows, so one search covers the ladder as well as the wizard.
    These live in mytradingaccount.py rather than a config file, so there is no documented default to
    compare them against -- the source says where they were read from instead."""
    rows: List[Dict[str, Any]] = []
    try:
        lad = guardian_ladder()
    except Exception:  # noqa: BLE001
        lad = []
    if lad:
        rows.append({
            "path": "guardian.raw_levels", "section": "guardian", "key": "raw_levels",
            # pairs of pairs read badly in a one-line table cell, so they are written the way the
            # rest of the lab writes them: trigger -> where the stop goes, as shares of the distance
            "value": ", ".join(f"{l['trigger'] * 100:g}%\u2192{l['sl'] * 100:g}%" for l in lad),
            "source": f"your guardian ({lad[0].get('source') or 'guardian skill'})",
            "summary": "The profit ladder, read as trigger\u2192stop. Once price has covered that share of the "
                       "distance from entry to target, the guardian moves the stop to the second figure and "
                       "leaves it there, so the trade can no longer give all of it back.",
            "origin": "your guardian"})
    try:
        g = guardian_rules()
    except Exception:  # noqa: BLE001
        g = {}
    src = g.get("source") or "guardian skill"
    for k, name, meaning in (
        ("be_hours", "breakeven_protect_hours",
         "Hours a trade must have been in profit before the guardian moves its stop to break-even."),
        ("be_buffer_pct", "breakeven_buffer_pct",
         "Buffer left above break-even when the stop is moved there, as a fraction of the entry price."),
        ("proximity", "guardian_proximity_traverse_pct",
         "Early close: how far price may travel from entry towards the losing side before the guardian "
         "closes the trade rather than waiting for the stop."),
    ):
        if g.get(k) is None:
            continue
        rows.append({"path": f"guardian.{name}", "section": "guardian", "key": name, "value": g[k],
                     "source": f"your guardian ({src})", "summary": meaning, "origin": "your guardian"})
    return rows


def _ladder_signature() -> str:
    """A short stable name for the ladder in force, so a change to your guardian's rungs forces every
    position to be replayed rather than leaving old results computed under the old ladder."""
    try:
        lad = guardian_ladder()
    except Exception:  # noqa: BLE001
        return "unknown"
    if not lad:
        return "none"
    return "-".join(f"{int(round(l['trigger'] * 100))}:{int(round(l['sl'] * 100))}" for l in lad)


def guardian_ladder() -> List[Dict[str, float]]:
    """The guardian's profit ladder, read from the guardian skill (mytradingaccount.py) next to this one.
    On a viewer machine it is the trading machine's ladder (published with its watchlist), since that guardian moves the stops."""
    try:
        w = _mirror_json("watch.json", 600)
        lad = (((w or {}).get("data") or {}).get("rule") or {}).get("ladder")
        if lad and all(isinstance(l.get("trigger"), (int, float)) and isinstance(l.get("sl"), (int, float)) for l in lad):
            return [{"trigger": float(l["trigger"]), "sl": float(l["sl"]), "source": "trading machine"} for l in sorted(lad, key=lambda l: l["trigger"])]
    except Exception:  # noqa: BLE001
        pass
    f = Path(__file__).resolve().parent / "mytradingaccount.py"
    pairs: List[Tuple[float, float]] = []
    try:
        txt = f.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"raw_levels\b[^=\n]*=\s*\[(.*?)\n\s*\]", txt, re.S) or re.search(r"raw_levels\s*=\s*\[(.*?)\]", txt, re.S)
        if m:
            for t, sl in re.findall(r'"trigger_pct"\s*:\s*([0-9.]+)\s*,\s*"sl_pct"\s*:\s*([0-9.]+)', m.group(1)):
                if 0 <= float(sl) <= float(t):
                    pairs.append((float(t), float(sl)))
    except Exception:
        pass
    src = "guardian skill" if pairs else "default"
    pairs = sorted(pairs or _DEFAULT_LADDER)
    return [{"trigger": t, "sl": s_, "source": src} for t, s_ in pairs]


def _journal_planned_stop(coin: str, side: str, opened_ms: Optional[int]) -> Optional[float]:
    """The stop the AI planned for this trade, from the learning journal (most recent matching entry)."""
    try:
        ents = (json.loads(_journal_path().read_text()).get("entries") or {}).values()
    except Exception:
        return None
    best = None
    for e in ents:
        if e.get("coin") != coin.lower() or not e.get("entered") or (e.get("direction") or "").upper() != side:
            continue
        sl = (e.get("planned") or {}).get("sl")
        if not sl:
            continue
        try:
            t = datetime.fromisoformat(e["decided_at"]).timestamp() * 1000
        except Exception:
            continue
        if opened_ms and not (opened_ms - 3 * 86400000 <= t <= opened_ms + 3600000):
            continue
        if best is None or t > best[0]:
            best = (t, sl)
    return best[1] if best else None


def _pos_state_path() -> Path:
    return Path(get_data_dir()) / OUTPUT_SUBDIR / "position_state.json"


ROUTINE_FIXED_BOOK = Path("~/.local/state/ainara/trading_lab/routine_fixed_shorts.json").expanduser()


def routine_fixed_shorts() -> set:
    """Coins whose open short the routine placed on its fixed rule (original stop, 2R target). The guardian
    leaves those alone, so the lab shows no ladder on them. Read from the small book the routine keeps
    (mytradingaccount.py, ENTRY_FIXED_BOOK); a missing or unreadable book means none, as it does for the guardian."""
    try:
        book = json.loads(ROUTINE_FIXED_BOOK.read_text()) or {}
        now = datetime.now().timestamp()
        return {str(c).lower() for c, e in book.items()
                if str((e or {}).get("side", "short")).lower() == "short"
                and now - float((e or {}).get("planned") or 0) <= 30 * 86400}
    except Exception:  # noqa: BLE001
        return set()


def live_trades(addr: Optional[str], max_age: float = 12.0) -> Dict[str, Any]:
    if not addr:
        return {"ok": False, "error": "no wallet address"}
    now = datetime.now().timestamp()
    if _LIVE_CACHE["data"] and now - _LIVE_CACHE["t"] < max_age:
        return _LIVE_CACHE["data"]
    try:
        ch = _hl_post({"type": "clearinghouseState", "user": addr}, timeout=8.0)
        orders = _hl_post({"type": "frontendOpenOrders", "user": addr}, timeout=8.0)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)[:200]}
    marks = _MKT_CACHE.get("marks") or {}
    if not marks:
        try:
            marks = {k: float(v) for k, v in _hl_post({"type": "allMids"}, timeout=8.0).items() if not k.startswith("@")}
        except Exception:
            marks = {}
    trig: Dict[str, Dict[str, List[float]]] = {}
    entries = []
    for o in orders or []:
        coin, ot = o.get("coin"), str(o.get("orderType", "")).lower()
        if o.get("isTrigger") or o.get("reduceOnly"):
            px = _num(o.get("triggerPx")) or _num(o.get("limitPx"))
            kind = "stop" if "stop" in ot else "tp" if "take profit" in ot else None
            if kind and px:
                trig.setdefault(coin, {}).setdefault(kind, []).append(px)
            continue
        entries.append({"coin": coin, "side": "LONG" if o.get("side") == "B" else "SHORT", "px": _num(o.get("limitPx")),
                        "sz": _num(o.get("sz")), "placed_ms": o.get("timestamp"), "mark": marks.get(coin)})
    eq = _num((ch.get("marginSummary") or {}).get("accountValue")) or 0.0
    positions = []
    for ap in ch.get("assetPositions", []):
        p = ap.get("position", {})
        szi = _num(p.get("szi")) or 0.0
        if not szi:
            continue
        positions.append({"coin": p.get("coin"), "szi": szi, "side": "LONG" if szi > 0 else "SHORT",
                          "entry": _num(p.get("entryPx")), "upnl": _num(p.get("unrealizedPnl")) or 0.0,
                          "value": _num(p.get("positionValue")), "liq": _num(p.get("liquidationPx")),
                          "lev": (p.get("leverage") or {}).get("value"), "mark": marks.get(p.get("coin"))})
    # remember the first stop seen for each position (= the original risk, for R multiples)
    try:
        ps = json.loads(_pos_state_path().read_text())
    except Exception:
        ps = {}
    changed = False
    if positions and now - _LIVE_CACHE["fills_t"] > 60:
        try:
            _LIVE_CACHE["fills"] = _hl_post({"type": "userFills", "user": addr}, timeout=8.0) or []
            _LIVE_CACHE["fills_t"] = now
        except Exception:
            pass
    ladder = guardian_ladder()
    fixed = routine_fixed_shorts() if positions else set()
    for p in positions:
        coin, sign = p["coin"], (1 if p["szi"] > 0 else -1)
        p["fixed"] = sign < 0 and str(coin).lower() in fixed   # the routine's fixed short: the guardian leaves it alone
        t = trig.get(coin, {})
        stops, tps = t.get("stop", []), t.get("tp", [])
        p["stop"] = (max(stops) if sign > 0 else min(stops)) if stops else None
        p["target"] = (min(tps) if sign > 0 else max(tps)) if tps else None
        key = f"{coin}:{p['side']}:{p['entry']}"
        st = ps.get(key) or {}
        if not st:
            opened = None
            for fl in sorted(_LIVE_CACHE["fills"], key=lambda x: -int(x.get("time", 0))):
                if fl.get("coin") != coin:
                    continue
                if str(fl.get("dir", "")).startswith("Open"):
                    opened = int(fl["time"])
                elif opened:
                    break
            st = {"first_seen": now, "opened_ms": opened}
            ps[key] = st
            changed = True
        if p["stop"] and not st.get("initial_stop"):
            st["initial_stop"] = p["stop"]
            changed = True
        if p["target"] and not st.get("initial_target"):
            st["initial_target"] = p["target"]
            changed = True
        p["opened_ms"] = st.get("opened_ms") or int(st.get("first_seen", now) * 1000)
        if not st.get("planned_stop"):
            ps_ = _journal_planned_stop(coin, p["side"], p["opened_ms"])
            if ps_:
                st["planned_stop"] = ps_
                changed = True
        init_stop = st.get("planned_stop") or st.get("initial_stop") or p["stop"]
        if init_stop and p["entry"] and (init_stop - p["entry"]) * sign >= 0:
            init_stop = None  # first stop we saw was already at break-even: original risk unknown
        size = abs(p["szi"])
        p["initial_stop"] = init_stop
        p["risk_usd"] = abs(p["entry"] - init_stop) * size if init_stop and p["entry"] else None
        p["r_mult"] = (p["upnl"] / p["risk_usd"]) if p.get("risk_usd") else None
        p["pct"] = (p["upnl"] / (p["entry"] * size) * 100) if p["entry"] and size else None
        p["protected"] = bool(p["stop"] and p["entry"] and (p["stop"] - p["entry"]) * sign >= 0)
        tgt = p["target"] or st.get("initial_target")
        if tgt and p["entry"] and p["mark"]:
            d = tgt - p["entry"]
            p["progress"] = (p["mark"] - p["entry"]) / d if d else None
            p["ladder"] = [{"trigger": l["trigger"], "sl": l["sl"], "trigger_px": p["entry"] + l["trigger"] * d,
                            "sl_px": p["entry"] + l["sl"] * d, "reached": (p["progress"] or 0) >= l["trigger"]} for l in ladder]
            for l in p["ladder"]:  # reached, but the guardian hasn't moved the stop there yet
                l["pending"] = bool(l["reached"] and p["stop"] and (l["sl_px"] - p["stop"]) * sign > 1e-12)
        else:
            p["progress"], p["ladder"] = None, []
        if p["fixed"]:
            # no ladder: only the routine's one step (18 Dec), stop to entry once the short is 1R in profit
            p["ladder"] = []
            if PAPER_SHORT_BE_AT_R and init_stop and tgt and p["entry"] and p["mark"]:
                d, risk = tgt - p["entry"], abs(p["entry"] - init_stop)
                trig_px = p["entry"] - PAPER_SHORT_BE_AT_R * risk
                sl_px = p["entry"] * (1 - PAPER_BE_BUFFER_PCT / 100.0)
                frac = (trig_px - p["entry"]) / d if d else None
                if frac and 0 < frac < 1:
                    reached = (p["progress"] or 0) >= frac
                    p["ladder"] = [{"trigger": frac, "sl": (sl_px - p["entry"]) / d, "trigger_px": trig_px, "sl_px": sl_px,
                                    "reached": reached, "be_step": True,
                                    "pending": bool(reached and p["stop"] and (p["stop"] - sl_px) > 1e-12)}]
    for e in entries:
        t = trig.get(e["coin"], {})
        sign = 1 if e["side"] == "LONG" else -1
        e["stop"] = ((max if sign > 0 else min)(t["stop"])) if t.get("stop") else None
        e["target"] = ((min if sign > 0 else max)(t["tp"])) if t.get("tp") else None
    live_keys = {f"{p['coin']}:{p['side']}:{p['entry']}" for p in positions}
    for k in [k for k in ps if k not in live_keys and now - ps[k].get("first_seen", now) > 7 * 86400]:
        del ps[k]
        changed = True
    if changed:
        try:
            _pos_state_path().parent.mkdir(parents=True, exist_ok=True)
            _pos_state_path().write_text(json.dumps(ps))
        except Exception:
            pass
    data = {"ok": True, "at": datetime.now().astimezone().isoformat(timespec="seconds"), "equity": eq,
            "positions": positions, "entries": entries, "ladder_source": ladder[0]["source"] if ladder else None}
    _LIVE_CACHE.update(t=now, data=data)
    return data


# ---------------------------------------------------------------------------
# Why shortlisted coins never reach the AI (from the screener's own wording)
# ---------------------------------------------------------------------------
GATE_MIN_SCANS = 6          # below this there is nothing worth reading into the split

# Ordered: the first rule that matches wins, so the most specific gate is named first.
# "where" points at the setting that controls the gate; None means there is no single dial.
GATES = [
    ("regime", "Regime unclear",
     ("indeterminate", "hybrid regime", "no tradeable edge"),
     "Setup Wizard: Ataria, Crypto/Screener, ranging / trending thresholds"),
    ("hostile", "Stop hostility",
     ("stop-hostile", "stop hostility", "rar ", "inefficient path", "unreliable in this environment"),
     "Setup Wizard: Ataria, market analysis, stop hostility"),
    ("walls", "Range walls not tested enough",
     ("no validated range walls", "boundaries not repeatedly tested", "not repeatedly tested"),
     "Setup Wizard: Ataria, Crypto/Screener, range wall touches required"),
    ("trigger", "Setup hasn't triggered yet",
     ("no fresh", "fresh structural trigger", "awaiting trigger", "no confirmed trigger",
      "awaiting confirmation", "awaiting a confirmation", "no confirmation", "pending confirmation"),
     None),
    ("overext", "Overextended",
     ("overextended", "stretched"),
     "Setup Wizard: Ataria, Crypto/Screener, frenzy threshold"),
    ("chop", "Too choppy",
     ("choppy", "chop "),
     "Setup Wizard: Ataria, Crypto/Screener, choppiness hard block"),
    ("htf", "Higher timeframe disagrees",
     ("htf warning", "htf conflict", "higher timeframe"),
     None),
    ("geometry", "No usable geometry",
     ("geometry unavailable", "no usable geometry", "geometry not available"),
     None),
    # Last: it is the name of a whole section, so it would swallow the real reasons above it.
    ("maturing", "Still maturing on the watch list",
     ("workbook maturing setup", "maturing setup", "moderate-tier candidate"),
     None),
]


DEEP_WINDOW_H = 48          # how long after the gate to watch
DEEP_CALLS = 6              # candle fetches per refresh
DEEP_KEEP = 1200            # most recent gate events kept (about ten days at six scans a day)
DEEP_MIN_N = 8              # events measured before the comparison is printed

# "ATARIA/SCREENER: ZEC GATED - deep stop-hostility (margin -80%, deep threshold -30%); full analysis skipped"
_DEEP_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2})[,.]\d+.*?ATARIA/SCREENER:\s+([A-Za-z0-9]+)\s+GATED\s*[\u2014\u2013-]\s*"
    r"deep stop-hostility\s*\(\s*margin\s*([+\-\u2212]?\s*[0-9.]+)\s*%", re.M)


def _path_quality(cs: List[Dict[str, float]], t0: int, hours: int = DEEP_WINDOW_H) -> Optional[Dict[str, float]]:
    """How cleanly price travelled over the window: net move, full range, and net/range.

    Percentages, not ATR, so gated coins (which have no metrics -- their analysis was skipped) and
    shortlisted ones are measured the same way. net/range is what stop hostility claims to detect:
    a coin that swings 8% to end up 1% away has an inefficient path and would shake a stop out."""
    t1 = t0 + hours * 3600_000
    win = [c for c in cs if t0 <= c["t"] <= t1]
    if len(win) < max(6, hours // 4):
        return None
    p0, p1 = win[0]["c"], win[-1]["c"]
    hi = max(c["h"] for c in win if c.get("h"))
    lo = min(c["l"] for c in win if c.get("l"))
    if not p0 or not hi or not lo or hi <= lo:
        return None
    net = abs(p1 - p0) / p0 * 100.0
    rng = (hi - lo) / p0 * 100.0
    return {"net": round(net, 2), "range": round(rng, 2), "eff": round(net / rng, 3) if rng else 0.0}


def _deep_events(keep: int = DEEP_KEEP) -> List[Dict[str, Any]]:
    """Coins the screener threw out on deep stop-hostility before they ever reached the shortlist.

    These never become candidates, so every other number in the lab is blind to them -- which is
    exactly the population the hostility gate is actually throwing away."""
    base = _reports_dir().parent.parent
    # oldest rotation first, live log last, so the newest events win the deque
    files = [base / f"orakle.log.{i}" for i in range(5, 0, -1)] + [base / "orakle.log"]
    out: Deque[Dict[str, Any]] = deque(maxlen=keep)
    for f in files:
        try:
            with f.open("r", encoding="utf-8", errors="replace") as fh:
                for ln in fh:
                    if "GATED" not in ln:      # cheap check first: almost no line matches
                        continue
                    m = _DEEP_RE.match(ln)
                    if not m:
                        continue
                    try:
                        t = int(datetime.fromisoformat(m.group(1).replace(" ", "T")).timestamp() * 1000)
                    except Exception:  # noqa: BLE001
                        continue
                    out.append({"coin": m.group(2).lower(), "t": t,
                                "margin": float(m.group(3).replace("\u2212", "-").replace(" ", ""))})
        except Exception:  # noqa: BLE001  a missing or unreadable rotation is normal
            continue
    return list(out)


GATE_FWD_H = (24, 48)       # hours after the scan to measure
GATE_FWD_MIN_N = 8          # blocks measured before a gate's average is worth printing
GATE_FWD_CALLS = 8          # candle fetches per refresh; the rest backfill on later ones
GATE_FWD_MIN_AGE_H = 50     # leave a scan alone until the whole window has happened


def _px_at(cs: List[Dict[str, float]], t: int) -> Optional[float]:
    """Close of the first candle at or after t, or None when the series ends first.

    None matters: without it a scan from two hours ago would read the latest price as its
    "48 hours later" and quietly invent a result."""
    for c in cs:
        if c["t"] >= t:
            return c["c"]
    return None


def _gate_forward(runs: List[Dict[str, Any]], max_calls: int = GATE_FWD_CALLS) -> int:
    """How far price moved the way the screener called it, in ATR, over the 24 and 48 hours after
    a coin was blocked. Counting blocks says where coins stop; this says whether stopping them was right.

    One candle fetch per coin, shared by every block on that coin. Coins with the most blocks go first,
    so the rows that carry the most weight settle soonest."""
    now = int(datetime.now().timestamp() * 1000)
    todo: Dict[str, List[Tuple[Dict[str, Any], int]]] = {}
    done = 0
    for r in runs:
        t0 = _iso_ms(r.get("started"))
        if not t0 or now - t0 < GATE_FWD_MIN_AGE_H * 3600_000:
            continue
        for c in r.get("candidates") or []:
            # Both measurements are wanted, and "pq" arrived in a later build than "fwd": a candidate
            # the old code measured has one and not the other, so skipping on "fwd" alone left the
            # deep-gate comparison with nothing to compare against.
            if _classify(c) in (None, "held") or ("fwd" in c and "pq" in c):
                continue
            if not c.get("coin"):
                c["fwd"] = c["pq"] = None     # nothing to fetch candles for
                done += 1
                continue
            todo.setdefault(c["coin"], []).append((c, t0))
    for coin, items in sorted(todo.items(), key=lambda kv: -len(kv[1]))[:max_calls]:
        lo = min(t for _, t in items)
        hi = max(t for _, t in items) + (max(GATE_FWD_H) + 2) * 3600_000
        try:
            cs = _candles(coin, lo - 3600_000, min(hi, now), "1h")
        except Exception:  # noqa: BLE001
            cs = None
        if not cs:
            continue
        for c, t0 in items:
            # Path quality needs only candles, so it is measured even where the signed move cannot be:
            # a coin with no direction or no ATR still counts toward the deep-gate comparison.
            c["pq"] = _path_quality(cs, t0)
            p0 = _px_at(cs, t0)
            atr = (c.get("m") or {}).get("atr_pct")
            if p0 and c.get("dir") and isinstance(atr, (int, float)) and atr > 0:
                sign = 1 if str(c["dir"]).upper() == "LONG" else -1
                fwd: Dict[str, float] = {}
                for h in GATE_FWD_H:
                    p = _px_at(cs, t0 + h * 3600_000)
                    if p:
                        fwd[str(h)] = round(sign * (p / p0 - 1) / (atr / 100.0), 2)
                c["fwd"] = fwd or None
            else:
                c["fwd"] = None
            done += 1
    return done


def deep_gate_check(store: Dict[str, Any], runs: List[Dict[str, Any]], max_calls: int = DEEP_CALLS) -> bool:
    """Measure the coins the deep stop-hostility gate throws out, and compare them with the ones that got through.

    The gate panel cannot see these: a deep-gated coin never reaches the curated view, so it never becomes a
    candidate. Everything else the lab says about hostility is therefore about the coins that PASSED the deep
    gate. This reads the gate's own log lines and measures the rest."""
    now = int(datetime.now().timestamp() * 1000)
    seen: Dict[str, Any] = store.setdefault("events", {})
    for e in _deep_events():
        seen.setdefault(f"{e['coin']}|{e['t']}", e)
    todo: Dict[str, List[Dict[str, Any]]] = {}
    for e in seen.values():
        if "pq" in e or now - e["t"] < (DEEP_WINDOW_H + 2) * 3600_000:
            continue
        todo.setdefault(e["coin"], []).append(e)
    changed = False
    for coin, items in sorted(todo.items(), key=lambda kv: -len(kv[1]))[:max_calls]:
        lo, hi = min(i["t"] for i in items), max(i["t"] for i in items) + (DEEP_WINDOW_H + 2) * 3600_000
        try:
            cs = _candles(coin, lo - 3600_000, min(hi, now), "1h")
        except Exception:  # noqa: BLE001
            cs = None
        if not cs:
            continue
        for e in items:
            e["pq"] = _path_quality(cs, e["t"])
            changed = True
    gated = [e["pq"] for e in seen.values() if isinstance(e.get("pq"), dict)]
    passed = [c["pq"] for r in runs for c in (r.get("candidates") or []) if isinstance(c.get("pq"), dict)]

    def avg(rows: List[Dict[str, float]]) -> Optional[Dict[str, Any]]:
        if len(rows) < DEEP_MIN_N:
            return None
        return {"n": len(rows), **{k: round(sum(r[k] for r in rows) / len(rows), 2 if k != "eff" else 3)
                                   for k in ("net", "range", "eff")}}

    store["summary"] = {"events": len(seen), "coins": len({e["coin"] for e in seen.values()}),
                        "measured": len(gated), "gated": avg(gated), "passed": avg(passed),
                        "window_h": DEEP_WINDOW_H,
                        "worst": sorted(({"coin": e["coin"], "margin": e["margin"]} for e in seen.values()),
                                        key=lambda x: x["margin"])[:5]}
    if len(seen) > DEEP_KEEP:      # keep the newest; the oldest have served their purpose
        for k in sorted(seen, key=lambda k: seen[k]["t"])[:len(seen) - DEEP_KEEP]:
            seen.pop(k, None)
    return changed or bool(store["summary"])


def _fwd_avg(by_h: Optional[Dict[str, List[float]]]) -> Optional[Dict[str, Any]]:
    """Mean move per horizon, plus how many blocks it rests on. None until there are a few."""
    if not by_h:
        return None
    out: Dict[str, Any] = {"n": max(len(v) for v in by_h.values())}
    if out["n"] < GATE_FWD_MIN_N:
        return None
    for hk, v in by_h.items():
        out[hk] = round(sum(v) / len(v), 2)
    return out


def _gate_text(c: Dict[str, Any]) -> str:
    """Everything the screener said about why this coin sits where it does, as one lowercase haystack."""
    return " ".join(str(c.get(k) or "") for k in ("nr_why", "reason", "why", "signal", "near_boundary")).lower()


def _classify(c: Dict[str, Any]) -> Optional[str]:
    """Which gate stopped this coin, or None when it is not blocked (actionable / already held)."""
    tier = c.get("tier")
    if tier == "actionable":
        return None
    if tier == "exposure":
        return "held"
    txt = _gate_text(c)
    if c.get("hostile") is True:
        return "hostile"
    for key, _name, needles, _where in GATES:
        if any(n in txt for n in needles):
            return key
    if c.get("bos_ok") is False:
        return "trigger"
    # No reason stated. The screener usually gives none: for most coins the Signal line just
    # describes the setup. The section it filed the coin under still says something, and it is
    # the screener's own split -- "Actionable Setups" is headed "(Triggered Evaluation)", so a
    # coin left in the candidate list has not triggered, and "Needs Review" is headed
    # "no tradeable edge detected". Inferred, not quoted, and marked as such on the page.
    if tier == "moderate":
        return "trigger"
    if tier == "needs_review":
        return "edge"
    return "other"


def gate_breakdown(runs: List[Dict[str, Any]], limit: int = 90) -> Dict[str, Any]:
    """Why shortlisted coins never reached the AI, counted over the most recent scans.

    Counts coin-slots, not coins: a coin blocked in ten scans counts ten times, because the
    question is how often a gate fires, not how many coins it has ever touched."""
    use = [r for r in runs if not r.get("parse_error") and r.get("candidates")][-limit:]
    if not use:
        return {"state": "none"}
    names = {k: n for k, n, _t, _w in GATES}
    names.update({"held": "Already in a position", "other": "Something else",
                  "edge": "No tradeable edge"})
    where = {k: w for k, _n, _t, w in GATES}
    counts: Dict[str, int] = {}
    samples: Dict[str, int] = {}
    fwd: Dict[str, Dict[str, List[float]]] = {}
    last_fired: Dict[str, Any] = {}
    slots = act = held = 0
    last_act = None
    coins_blocked: Dict[str, set] = {}
    for r in use:
        t = r.get("started")
        for c in r.get("candidates") or []:
            slots += 1
            g = _classify(c)
            if g is None:
                act += 1
                last_act = t or last_act
                continue
            if g == "held":      # already in a position: not a gate, so it never dilutes the shares below
                held += 1
                continue
            counts[g] = counts.get(g, 0) + 1
            last_fired[g] = t or last_fired.get(g)
            if isinstance(c.get("fwd"), dict):
                for hk, v in c["fwd"].items():
                    fwd.setdefault(g, {}).setdefault(hk, []).append(v)
            coins_blocked.setdefault(g, set()).add(c.get("coin") or "?")
            if g == "other":
                s = (c.get("reason") or c.get("why") or c.get("signal") or "").strip()[:90]
                if s:
                    samples[s] = samples.get(s, 0) + 1
    uni = [c for c in ((r.get("coverage") or {}).get("universe") for r in use) if isinstance(c, (int, float))]
    passed = [c for c in ((r.get("coverage") or {}).get("passed_filter") for r in use) if isinstance(c, (int, float))]
    blocked = sum(counts.values())
    rows = [{"key": k, "name": names.get(k, k), "n": n,
             "pct": round(100.0 * n / blocked) if blocked else 0,
             "coins": len(coins_blocked.get(k) or ()), "last": last_fired.get(k),
             "where": where.get(k), "inferred": k in ("trigger", "edge"),
             "fwd": _fwd_avg(fwd.get(k)),
             "examples": ([{"text": t, "n": c} for t, c in sorted(samples.items(), key=lambda kv: -kv[1])[:6]]
                          if k == "other" and samples else None)}
            for k, n in sorted(counts.items(), key=lambda kv: -kv[1])]
    return {"state": "ok" if len(use) >= GATE_MIN_SCANS else "thin",
            "scans": len(use), "since": (use[0].get("started") or None),
            "slots": slots, "actionable": act, "held": held, "blocked": blocked,
            # the mean lags for weeks after top_n changes, so the newest scan is reported alongside it
            "universe": round(sum(uni) / len(uni)) if uni else None,
            "universe_now": uni[-1] if uni else None,
            "passed": round(sum(passed) / len(passed)) if passed else None,
            "last_actionable": last_act, "rows": rows}


_GUARD_LABEL = {
    "INVALIDATION_BREACH": "watch-list invalidation", "ORDER_INVALIDATION": "watch-list invalidation",
    "ORDER_EXPIRY": "order expired", "STALE_ORDER": "stale order", "MAX_PENDING_ORDERS": "too many waiting orders",
    "ABSOLUTE_TIME_LIMIT": "7-day limit", "SL_PROXIMITY": "early close near the stop",
    "STORM_SCENARIO": "circuit breaker", "DERIVATIVES_ANOMALY": "funding alarm",
    "MACRO_BLACK_SWAN": "market crash rule", "MACRO_TOTAL_BLACK_SWAN": "market crash rule",
    "ORPHAN_POSITION": "position with no plan", "ORDER_RECONCILE": "order clean-up",
}
_GUARD_ACT_RE = re.compile(r'"action":\s*"(close_position|cancel_order)"')
_GA_CACHE: Dict[str, List[Dict[str, Any]]] = {}
_RR_CACHE: Dict[str, Dict[str, Any]] = {}


def _report_dt(name: str) -> Optional[datetime]:
    m = _REPORT_RE.match(name)
    if not m:
        return None
    try:
        return datetime.strptime(m.group("ts"), "%Y%m%d_%H%M").astimezone()
    except Exception:  # noqa: BLE001
        return None


def _guard_file_actions(f: Path) -> List[Dict[str, Any]]:
    """Positions one guardian report closed and orders it cancelled (each report is read once per process)."""
    at = _report_dt(f.name)
    if at is None:
        return []
    if f.name not in _GA_CACHE:
        acts: List[Dict[str, Any]] = []
        try:
            txt = f.read_text(errors="replace")
        except Exception:  # noqa: BLE001
            txt = ""
        hits = list(_GUARD_ACT_RE.finditer(txt)) if ("close_position" in txt or "cancel_order" in txt) else []
        for i, h in enumerate(hits):
            seg = txt[h.end(): min(hits[i + 1].start() if i + 1 < len(hits) else len(txt), h.end() + 6000)]
            coin = re.search(r'"coin":\s*"([^"]+)"', seg)
            if not coin:
                continue
            rule = re.search(r'"rule":\s*"([^"]+)"', seg)
            why = re.search(r'"reason":\s*"([^"]*)"', seg)
            r = rule.group(1) if rule else ""
            acts.append({"at": at.isoformat(), "ms": int(at.timestamp() * 1000), "coin": coin.group(1).lower(),
                         "action": h.group(1), "rule": r, "label": _GUARD_LABEL.get(r, r.replace("_", " ").lower() or "guardian"),
                         "reason": (why.group(1) if why else "")[:200]})
        _GA_CACHE[f.name] = acts
    return _GA_CACHE[f.name]


def guardian_actions(reports: Path, hours: float = 72.0) -> List[Dict[str, Any]]:
    """Positions the guardian closed and orders it cancelled, with its rule and reason, from every
    plan report of the last few days (each report is read once; finished reports never change)."""
    out: List[Dict[str, Any]] = []
    cutoff = datetime.now().astimezone() - timedelta(hours=hours)
    try:
        files = [f for f in reports.iterdir() if f.name.endswith(".md")]
    except Exception:  # noqa: BLE001
        return out
    for f in files:
        at = _report_dt(f.name)
        if at is None or at < cutoff:
            continue
        out.extend(_guard_file_actions(f))
    seen, uniq = set(), []
    for a in sorted(out, key=lambda a: a["ms"]):
        k = (a["ms"], a["coin"], a["action"], a["rule"])
        if k not in seen:
            seen.add(k)
            uniq.append(a)
    return uniq


def _scan_market(txt: str, env) -> Dict[str, Any]:
    """The market read behind a scan's label: each coin's choppiness, the drive, and the screener's own reason."""
    seg = txt[env.end(): env.end() + 2000] if env else ""
    m = re.search(r'"macro_coins":\s*(\{(?:[^{}]|\{[^{}]*\})*\})', seg)
    try:
        coins = {k: _num_or(v.get("choppiness")) for k, v in json.loads(m.group(1)).items() if isinstance(v, dict)} if m else {}
    except ValueError:
        coins = {}
    dr = re.search(r'"weighted_drive":\s*(-?[0-9.]+)', seg)
    why = re.search(r'"reason":\s*"([^"]*)"', seg)
    return {"macro": {"coins": coins, "drive": float(dr.group(1)) if dr else None} if coins or dr else None,
            "env_reason": why.group(1)[:200] if why else None}


def routine_runs(reports: Path, hours: float = 30.0) -> List[Dict[str, Any]]:
    """What each run of a deterministic (rules) plan planned, placed and skipped, for the timeline."""
    out: List[Dict[str, Any]] = []
    cutoff = datetime.now().astimezone() - timedelta(hours=hours)
    try:
        files = [f for f in reports.iterdir() if "deterministic" in f.name and f.name.endswith(".md")]
    except Exception:  # noqa: BLE001
        return out
    for f in files:
        at = _report_dt(f.name)
        if at is None or at < cutoff:
            continue
        if f.name not in _RR_CACHE:
            try:
                txt = f.read_text(errors="replace")
            except Exception:  # noqa: BLE001
                txt = ""
            orders = []
            for n in range(1, 10):
                i = txt.find('"order_%d": {' % n)
                if i < 0:
                    continue
                seg = txt[i: i + 2500]
                coin = re.search(r'"coin_id":\s*"([^"]+)"', seg)
                side = re.search(r'"action":\s*"(buy|sell)"', seg)
                if not (coin and side):
                    continue
                j = txt.find("Step: `place_order_%d`" % n)
                body = txt[j: j + 3000] if j >= 0 else ""
                placed = j >= 0 and '"amount"' in body and '"error"' not in body[:800]
                orders.append({"coin": coin.group(1).lower(), "side": side.group(1), "placed": placed})
            i = txt.find('"skipped": [')
            sk = txt[i: txt.find("]", i) + 1] if i >= 0 else ""
            env = re.search(r'"classification":\s*"([A-Z_]+)"', txt)
            stat = re.search(r"\*\*Status:\*\*\s*(.+)", txt)
            _RR_CACHE[f.name] = {"at": at.isoformat(), "orders": orders, "environment": env.group(1) if env else None,
                                 "ok": ("SUCCESS" in stat.group(1).upper()) if stat else None, **_scan_market(txt, env),
                                 "skipped": [{"coin": c.lower(), "why": w[:160]} for c, w in
                                             re.findall(r'"coin":\s*"([^"]+)",\s*"why":\s*"([^"]*)"', sk)][:30]}
        out.append(_RR_CACHE[f.name] if _RR_CACHE[f.name]["ok"] is not None else _RR_CACHE.pop(f.name))
    return sorted(out, key=lambda r: r["at"])


def trading_summary(reports: Path, plan: Optional[str]) -> Optional[Dict[str, Any]]:
    if not plan:
        return None
    runs = update_run_log(reports, plan)
    try:
        journal = update_journal(reports, plan, runs)
    except Exception as e:  # noqa: BLE001  never let the journal break the status bar
        logger.warning("trading lab: journal failed: %s", e)
        journal = None
    last = dict(runs[-1]) if runs else None
    if last:
        known = {}
        for r in runs:
            for w in r.get("workbook") or []:
                if w.get("direction"):
                    known[w.get("coin")] = w["direction"]
        last["workbook"] = [dict(w, direction=w.get("direction") or known.get(w.get("coin"))) for w in last.get("workbook") or []]
    dec_run = next((r for r in reversed(runs) if r.get("decisions")), None)
    last_decisions = None
    if dec_run:
        # "pending limit" is what the AI said it would do. Whether an order exists is a different question,
        # and the status bar was answering the first while looking like it answered the second.
        tlog = _trade_log(200)
        items = []
        try:
            ga = guardian_actions(reports)
            t_dec = datetime.fromisoformat(str(dec_run.get("started"))).timestamp() * 1000
        except Exception:  # noqa: BLE001
            ga, t_dec = [], None
        for it in dec_run["decisions"]:
            d = dict(it)
            # what the guardian did to it afterwards (an order cancelled, a position closed), if anything
            d["guard"] = next((a for a in ga if t_dec is not None and a["coin"] == str(it.get("coin") or "").lower()
                               and a["ms"] >= t_dec - 60_000), None)
            d["order"] = _order_outcome({"entered": it.get("entered"), "coin": it.get("coin"),
                                         "decided_at": dec_run.get("started")}, tlog)
            items.append(d)
        last_decisions = {"at": dec_run.get("started"), "items": items}
    # when the latest scan failed, keep the pulse going from the last scan that worked
    last_good = None
    if last and last.get("ok") is False:
        g = next((r for r in reversed(runs) if r.get("ok") and (r.get("macro") or r.get("candidates"))), None)
        if g:
            last_good = {k: g.get(k) for k in ("started", "macro", "macro_chop", "drive_pct", "environment", "env_reason",
                                               "workbook", "coverage", "decisions", "score_threshold", "workbook_capacity")}
            last_good["failed_since"] = next((r.get("started") for r in runs if r.get("ok") is False
                                              and (r.get("started") or "") > (g.get("started") or "")), last.get("started"))
    src = last
    if last_good:
        src = next((r for r in reversed(runs) if r.get("started") == last_good["started"]), last)
    closest = []
    if src:
        closest = sorted(src.get("candidates") or [],
                         key=lambda c: (c.get("tier") == "actionable", c.get("interest") or 0), reverse=True)
    return {"plan": plan, "last": last, "last_good": last_good, "last_decisions": last_decisions, "closest": closest,
            "closest_from": src.get("started") if src else None,
            "history": watch_history(runs), "heat": heat_map(runs), "journal": journal,
            "gates": _gates_safe(runs), "deep_gate": _deep_summary(), "r_unit": _r_unit(),
            "pulse": pulse_history(runs), "recent_runs": recent_runs(runs),
            "guard_actions": _safe_list(lambda: guardian_actions(reports)),
            "routine_runs": _safe_list(lambda: routine_runs(reports))}


def _safe_list(fn) -> List[Dict[str, Any]]:
    try:
        return fn()
    except Exception as e:  # noqa: BLE001  never let a log reader break the status bar
        logger.warning("trading lab: %s", e)
        return []


def _deep_summary() -> Optional[Dict[str, Any]]:
    """The deep-gate comparison as last written to the run log."""
    try:
        return (json.loads(_run_log_path().read_text()).get("deep") or {}).get("summary")
    except Exception:  # noqa: BLE001
        return None


FRESH_STALE_D = 7           # a finished position unchecked this long is called stale


def _freshness(items: Dict[str, Any]) -> Dict[str, Any]:
    """When the finished positions were last re-judged.

    Worth showing: results freeze once a position is counted finished, so a figure can rest on a
    reading taken weeks ago. That is how 14 positions sat recorded as expired when they had in fact
    stopped out, flattering every total the lab printed."""
    now = int(datetime.now().timestamp() * 1000)
    ages = [now - c for c in (i.get("checked_at") for i in items.values()
                              if i.get("status") in _PAPER_DONE) if isinstance(c, (int, float)) and c]
    if not ages:
        return {"n": 0}
    cut = FRESH_STALE_D * 86400_000
    return {"n": len(ages), "oldest_d": round(max(ages) / 86400_000, 1),
            "median_d": round(sorted(ages)[len(ages) // 2] / 86400_000, 1),
            "stale": sum(1 for a in ages if a > cut), "stale_after_d": FRESH_STALE_D}


def _r_unit() -> Dict[str, Any]:
    """What one R is worth in money right now.

    Every result in the lab is in R, which is meaningless until it has a figure beside it. One R is
    what a trade puts at risk: the plan's risk percent of the account."""
    pct, eq = None, None
    try:
        for row in plan_settings().get("variables") or []:
            if row.get("name") == "risk_pct_good":
                v = _num_or(row.get("value"))
                if isinstance(v, (int, float)):
                    pct = float(v)
    except Exception:  # noqa: BLE001
        pass
    try:
        lv = market_live() or {}
        eq = lv.get("equity") if lv.get("account_ok") else None
    except Exception:  # noqa: BLE001
        pass
    usd = round(float(eq) * pct / 100.0, 2) if (eq and pct) else None
    return {"pct": pct, "equity": eq, "usd": usd}


def _gates_safe(runs: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Never let the gate breakdown break the status bar."""
    try:
        return gate_breakdown(runs)
    except Exception as e:  # noqa: BLE001
        logger.warning("trading lab: gate breakdown failed: %s", e)
        return None


def recent_runs(runs: List[Dict[str, Any]], n: int = 18) -> List[Dict[str, Any]]:
    """Small per-scan summary (newest first) so chat answers work on viewers too."""
    out = []
    for r in reversed(runs[-n:]):
        steps = r.get("steps") or {}
        cov = r.get("coverage") or {}
        cands = r.get("candidates") or []
        out.append({
            "at": r.get("started"), "ok": r.get("ok"),
            "why_failed": (r.get("diag") or {}).get("why") if r.get("ok") is False else None,
            "failed_step": next((s for s, v in steps.items() if v == "failed"), None),
            "environment": r.get("environment"), "env_reason": (r.get("env_reason") or "")[:200] or None,
            "macro": {"coins": {k: (v or {}).get("chop") for k, v in ((r.get("macro") or {}).get("coins") or {}).items()},
                      "drive": (r.get("macro") or {}).get("drive")} if r.get("macro") else None,
            "passed_filter": cov.get("passed_filter"), "universe": cov.get("universe"),
            "actionable": [c["coin"].upper() for c in cands if c.get("tier") == "actionable" and c.get("coin")],
            "moderate": [c["coin"].upper() for c in cands if c.get("tier") == "moderate" and c.get("coin")],
            "ai_ran": steps.get("entry_analyst") == "ran",
            "decisions": [{"coin": (d.get("coin") or "").upper(), "direction": d.get("direction"), "score": d.get("score"),
                           "entered": bool(d.get("entered"))} for d in r.get("decisions") or []],
            "watching": len(r.get("workbook") or []),
        })
    return out


def _local_status() -> Dict[str, Any]:
    """Everything the lab's status bar shows, for THIS machine. Local and read-only."""
    now = datetime.now().astimezone()
    cfg_dir = _config_dir()
    unit_dir = Path.home() / ".config" / "systemd" / "user"
    procs = _proc_list()

    def _find(pat: str) -> List[Dict[str, Any]]:
        rx = re.compile(pat)
        return [p for p in procs if rx.search(p["cmd"])]

    def _script(p: Dict[str, Any]) -> str:
        args = [a for a in p["argv"][1:] if not a.startswith("-")]
        return re.split(r"[\\/]", args[0])[-1] if args else ""

    sched_p = [p for p in procs if re.split(r"[\\/]", p["argv"][0])[-1].lower().startswith("python") and _script(p) == "scheduler.py"]
    orakle_p = _find(r"-m ainara\.orakle\.server")
    bureau_p = _find(r"-m ainara\.bureau\.server")
    polaris_p = [p for p in procs if re.search(r"(?i)polaris", p["cmd"]) and re.search(r"(?i)electron|polaris(\.AppImage)?(\s|$)", p["cmd"])
                 and "scheduler.py" not in p["cmd"]]
    sp = min(sched_p, key=lambda p: p.get("started") or 0) if sched_p else None

    unit_file = unit_dir / SERVICE_UNIT
    enabled_link = unit_dir / "default.target.wants" / SERVICE_UNIT
    wt = _win_task(WIN_TASK) if IS_WIN else None
    service = {
        "platform": "windows" if IS_WIN else "linux",
        "unit": WIN_TASK if IS_WIN else SERVICE_UNIT,
        "installed": wt["installed"] if wt else unit_file.exists(),
        "enabled": wt["enabled"] if wt else (enabled_link.exists() or enabled_link.is_symlink()),
        "running": bool(sp),
        "pid": sp["pid"] if sp else None,
        "since": _iso(sp.get("started")) if sp else None,
        "uptime_min": round((now.timestamp() - sp["started"]) / 60.0, 1) if sp and sp.get("started") else None,
        "orakle_pid": orakle_p[0]["pid"] if orakle_p else None,
        "bureau_pid": bureau_p[0]["pid"] if bureau_p else None,
        "duplicate_schedulers": max(0, len(sched_p) - 1),
        "polaris_open": bool(polaris_p),
    }

    # scheduler.yaml (read by scheduler.py only when it starts)
    sy_path = cfg_dir / "scheduler.yaml"
    sched_cfg: Dict[str, Any] = {}
    sy_err = None
    sy_mtime = None
    try:
        sched_cfg = (yaml.safe_load(sy_path.read_text(encoding="utf-8")) or {}).get("plans") or {}
        sy_mtime = sy_path.stat().st_mtime
    except FileNotFoundError:
        sy_err = "scheduler.yaml not found"
    except Exception as e:
        sy_err = f"scheduler.yaml unreadable: {e}"
    if not isinstance(sched_cfg, dict):
        sched_cfg = {}
    stale_cfg = bool(sp and sp.get("started") and sy_mtime and sy_mtime > sp["started"] + 2)

    # Bureau (live state; resets when the service restarts)
    health, h_err = _http_json("http://127.0.0.1:8010/health")
    cstat, c_err = _http_json("http://127.0.0.1:8010/v1/conductor/status") if health else (None, h_err)
    bureau = {"up": bool(health), "error": None if health else h_err, "conductor_error": None if isinstance(cstat, dict) else c_err}
    cstat = cstat if isinstance(cstat, dict) else {}

    plans_dir = _bureau_dir()
    plan_files = {f.stem: f for f in sorted(plans_dir.glob("*.yaml"))} if plans_dir.is_dir() else {}
    reports = _reports_dir()
    since = now.timestamp() - 86400

    plans: List[Dict[str, Any]] = []
    for name in sorted(set(plan_files) | set(sched_cfg)):
        sc = sched_cfg.get(name) if isinstance(sched_cfg.get(name), dict) else {}
        target = (sc or {}).get("plan", name)
        pf = plan_files.get(target)
        cls = _classify_plan(pf) if pf else {"kind": "other", "error": "plan file missing"}
        cron = (sc or {}).get("cron")
        enabled = bool((sc or {}).get("enabled", False)) and bool(cron)
        live = cstat.get(target) or {}
        nxt = _next_fire(cron) if (enabled and service["running"]) else None
        rep = _plan_reports(reports, target, since)
        latest = rep.get("latest") or {}
        interval = _cron_interval_min(cron) if cron else None
        overdue = bool(enabled and service["running"] and interval and latest.get("age_min") is not None
                       and latest["age_min"] > interval * 2 + 5
                       and (service.get("uptime_min") or 0) > interval * 2 + 5)
        never_ran = bool(enabled and service["running"] and not latest and interval
                         and (service.get("uptime_min") or 0) > interval + 5)
        plans.append({
            "name": name, "plan": target, "kind": cls.get("kind"), "file_ok": bool(pf) and not cls.get("error"),
            "file_error": cls.get("error"), "agent_steps": cls.get("agent_steps"), "steps": cls.get("steps"),
            "scheduled": bool(sc), "enabled": enabled, "cron": cron, "every": _human_cron(cron) if cron else None,
            "interval_min": interval, "avoid_if": (sc or {}).get("avoid_if"),
            "next_run": nxt.isoformat(timespec="seconds") if nxt else None,
            "next_in_min": round((nxt - now).total_seconds() / 60.0, 1) if nxt else None,
            "loaded_in_bureau": target in cstat, "state": live.get("state"),
            "last_run": live.get("last_run"), "last_result": live.get("last_result"),
            "last_failure": live.get("last_failure"),
            "runs_24h": rep.get("count_24h", 0), "fails_24h": rep.get("fails_24h", 0), "reports_total": rep.get("total", 0),
            "latest_report": latest or None, "overdue": overdue, "never_ran": never_ran,
            "live_run": _live_run(target, len(live.get("steps") or []), live.get("last_run"))
            if live.get("state") == "running" else None,
        })

    guardian = [p for p in plans if p["kind"] == "guardian"]
    trading = [p for p in plans if p["kind"] == "trading"]
    g_on = [p for p in guardian if p["enabled"]]
    t_on = [p for p in trading if p["enabled"]]
    g_last = max((p["latest_report"] for p in guardian if p.get("latest_report")),
                 key=lambda r: r.get("mtime") or "", default=None)

    # One-line verdicts for the bar
    if not service["running"]:
        g_state = "crit" if g_on else "warn"
        g_text = "scheduler stopped -- stop-losses are not being trailed"
    elif not g_on:
        g_state, g_text = "crit", "no guardian plan enabled -- stop-losses are not being trailed"
    elif stale_cfg:
        g_state, g_text = "warn", "scheduler.yaml changed after the service started -- restart it to apply"
    else:
        gp = g_on[0]
        bad = gp["overdue"] or gp["never_ran"] or (gp["latest_report"] or {}).get("ok") is False or gp["state"] == "failed"
        g_state = "warn" if bad else "good"
        g_text = (f"{gp['every']}" + (" -- overdue" if gp["overdue"] else "") + (" -- no run yet" if gp["never_ran"] else "")
                  + (" -- last run failed" if (gp["latest_report"] or {}).get("ok") is False else ""))
    if t_on and service["running"] and stale_cfg:
        t_state, t_text = "warn", (f"{', '.join(p['name'] for p in t_on)} is enabled in scheduler.yaml, but the running "
                                   "service hasn't loaded it yet -- restart the service")
    elif t_on and service["running"]:
        t_state, t_text = "live", f"ON -- {', '.join(p['name'] for p in t_on)} scans and opens trades on schedule"
    elif t_on:
        t_state, t_text = "warn", "enabled in scheduler.yaml, but the scheduler is stopped"
    elif any(p["state"] == "running" for p in trading):
        t_state, t_text = "live", "a trading plan is running right now (started by hand)"
    else:
        t_state, t_text = "off", "off -- no trading plan is scheduled; Ainara will not open trades by herself"

    warnings: List[str] = []
    if service["duplicate_schedulers"]:
        warnings.append(f"{service['duplicate_schedulers'] + 1} scheduler processes are running; stop the extra one.")
    if service["polaris_open"] and service["running"]:
        warnings.append("Polaris is open on this machine while the scheduler service runs; close Polaris to avoid two Orakle/Bureau copies.")
    if service["running"] and not bureau["up"]:
        warnings.append("The scheduler is up but Bureau is not answering on port 8010.")
    if not service["installed"] and not service["running"]:
        # a scheduler started some other way (cron, OpenRC, runit, by hand) is fine: only say so when none is running
        warnings.append(f"{service['unit']} is not installed for this user."
                        + (" Run extras\\windows\\install-scheduler-task.ps1 to set it up." if IS_WIN
                           else " Fine if you start the scheduler another way, such as cron (see the README)."))
    elif service["installed"] and not service["enabled"]:
        warnings.append(f"{service['unit']} is not enabled, so it will not start after a reboot.")
    if sy_err:
        warnings.append(sy_err)
    if stale_cfg:
        warnings.append("scheduler.yaml was edited after the service started; restart it ("
                        + (f"Stop-ScheduledTask / Start-ScheduledTask -TaskName '{WIN_TASK}'" if IS_WIN
                           else "systemctl --user restart ainara-scheduler") + ") so the new schedule takes effect.")
    for p in plans:
        if p["enabled"] and not p["file_ok"]:
            warnings.append(f"Plan '{p['name']}' is scheduled but its plan file is missing or broken.")
    gj = (g_last or {}).get("guardian") or {}
    if gj.get("breaker_tripped"):
        warnings.append("Circuit breaker is tripped: " + str(gj.get("breaker_reason") or "loss limit reached"))

    import socket

    tplan = (t_on or trading or [{}])[0].get("plan")
    try:
        trading_info = trading_summary(reports, tplan)
    except Exception as e:  # never let the history break the status bar
        logger.warning("trading lab: run log failed: %s", e)
        trading_info = None
    try:
        eq_plans = sorted({p.get("plan") or p["name"] for p in plans if p.get("kind") in ("guardian", "trading")})
        equity_info = equity_series(update_equity_log(reports, eq_plans))
    except Exception as e:  # noqa: BLE001
        logger.warning("trading lab: equity log failed: %s", e)
        equity_info = None

    return {
        "host": socket.gethostname(), "user": Path.home().name, "checked_at": now.isoformat(timespec="seconds"),
        "service": service, "bureau": bureau, "plans": plans,
        "scheduler_yaml": {"path": str(sy_path), "error": sy_err, "changed_after_start": stale_cfg, "mtime": _iso(sy_mtime)},
        "guardian": {"state": g_state, "text": g_text, "plans": [p["name"] for p in g_on], "last": g_last},
        "auto_trading": {"state": t_state, "text": t_text, "plans": [p["name"] for p in t_on],
                         "available": [p["name"] for p in trading]},
        "warnings": warnings,
        "trading": trading_info,
        "equity": equity_info,
        "market": market_live(),
        "live": live_trades(_cfg_get("apis.cryptoexchanges.hyperliquid.wallet_address")),
        "platform": "windows" if IS_WIN else "linux",
        "paths": {"config": str(cfg_dir), "reports": str(reports), "logs": str(reports.parent.parent),
                  "lab": str(Path(__file__).resolve().parent.parent / "_components" / "CryptoTradinglab" / "index.html"),
                  "skills": str(Path(__file__).resolve().parent.parent), "python": sys.executable},
    }


# ---------------------------------------------------------------------------
# Mirror mode: a viewer machine (no scheduler installed) shows the trading machine's
# snapshot, published read-only by lab_share (lab_snapshot.py + a static file server).
# Config: <ainara config>/lab_share.yaml  ->  sentinel_url: http://<trading machine IP>:8766
# ---------------------------------------------------------------------------
_MIRROR: Dict[str, Any] = {"t": 0.0, "snap": None, "journal": None, "jt": 0.0, "error": None}


def _mirror_url() -> Optional[str]:
    for d in (_config_dir(), Path.home() / ".config" / "ainara"):
        f = d / "lab_share.yaml"
        try:
            u = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("sentinel_url")
            if u:
                return str(u).rstrip("/")
        except Exception:
            continue
    return None


_VIEWER: Dict[str, Any] = {"t": 0.0, "url": None, "files": {}}


def _viewer_url() -> Optional[str]:
    """The trading machine's lab_share address when THIS machine is only a viewer (lab_share.yaml is set and no
    scheduler is installed here). A viewer answers from the trading machine's published data, like the phone does."""
    now = datetime.now().timestamp()
    if now - _VIEWER["t"] < 120:
        return _VIEWER["url"]
    url = _mirror_url()
    if url:
        try:
            here = _win_task(WIN_TASK)["installed"] if IS_WIN else (Path.home() / ".config" / "systemd" / "user" / SERVICE_UNIT).exists()
        except Exception:  # noqa: BLE001
            here = False
        if here:
            url = None
    _VIEWER.update(t=now, url=url)
    return url


def _mirror_json(name: str, max_age: float = 60.0) -> Optional[Dict[str, Any]]:
    """One of the trading machine's published files (lab.json, watch.json, learning.json, history.json), or None when
    this machine is not a viewer or the file can't be read. The last good copy is kept while the machine is unreachable."""
    url = _viewer_url()
    if not url:
        return None
    now = datetime.now().timestamp()
    ent = _VIEWER["files"].get(name)
    if ent and now - ent["t"] < max_age:
        return ent["data"]
    data, _err = _http_json(f"{url}/{name}", timeout=6.0)
    if isinstance(data, dict) and not data.get("error"):
        _VIEWER["files"][name] = {"t": now, "data": data}
        return data
    if ent:
        ent["t"] = now - max_age + 20   # try again shortly, keep showing the last good copy
        return ent["data"]
    return None


def _mirror_fetch(url: str, max_age: float = 30.0) -> Optional[Dict[str, Any]]:
    now = datetime.now().timestamp()
    if _MIRROR["snap"] and now - _MIRROR["t"] < max_age:
        return _MIRROR["snap"]
    data, err = _http_json(url + "/snapshot.json", timeout=4.0)
    if isinstance(data, dict) and isinstance(data.get("status"), dict):
        _MIRROR.update(t=now, snap=data, error=None)
    else:
        _MIRROR.update(t=now, error=err or "no snapshot")
    return _MIRROR["snap"]


def mirror_journal() -> Dict[str, Any]:
    url = _mirror_url()
    if not url:
        return {}
    now = datetime.now().timestamp()
    if _MIRROR["journal"] is None or now - _MIRROR["jt"] > 120:
        data, _err = _http_json(url + "/trade_journal.json", timeout=6.0)
        if isinstance(data, dict):
            _MIRROR.update(journal=data, jt=now)
    return _MIRROR["journal"] or {}


def system_status() -> Dict[str, Any]:
    st = _local_status()
    sv = st.get("service") or {}
    url = _mirror_url()
    if not url or sv.get("installed") or sv.get("running"):
        return st  # the trading machine itself (or no mirror configured): unchanged
    snap = _mirror_fetch(url)
    if not snap:
        st["mirror"] = {"ok": False, "url": url, "error": _MIRROR.get("error")}
        return st
    remote = dict(snap["status"])
    age = None
    try:
        age = datetime.now().timestamp() - datetime.fromisoformat(snap.get("written_at")).timestamp()
    except Exception:
        pass
    # live market and our own account view are read here, fresh; keep the R multiple the trading machine knows
    rlive = {p.get("coin"): p for p in ((remote.get("live") or {}).get("positions") or [])}
    live = st.get("live") or {}
    for p in live.get("positions") or []:
        rp = rlive.get(p.get("coin"))
        if rp and rp.get("fixed") and p.get("side") == "SHORT":  # only the trading machine has the routine's book
            p["fixed"], p["ladder"] = True, []
        if rp and p.get("r_mult") is None and rp.get("risk_usd"):
            p["initial_stop"], p["risk_usd"] = rp.get("initial_stop"), rp["risk_usd"]
            p["r_mult"] = p["upnl"] / rp["risk_usd"] if rp["risk_usd"] else None
    remote["market"] = st.get("market") or remote.get("market")
    remote["live"] = live if live.get("ok") else remote.get("live")
    stale = age is not None and age > 15 * 60
    remote["mirror"] = {"ok": True, "url": url, "host": remote.get("host"), "written_at": snap.get("written_at"),
                        "age_s": round(age) if age is not None else None, "stale": stale,
                        "fetch_error": _MIRROR.get("error"), "viewer_host": st.get("host")}
    if stale:
        remote.setdefault("warnings", []).append(
            f"The snapshot from {remote.get('host')} is {round(age / 60)} min old: the trading machine may be off or lab_share stopped.")
    return remote


# ---------------------------------------------------------------------------
# Chat answers (work on the trading machine and, through the mirror, on a viewer)
# ---------------------------------------------------------------------------
def trading_brief(st: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    st = st or system_status()
    TR = st.get("trading") or {}
    L = TR.get("last") or {}
    G = TR.get("last_good") if L.get("ok") is False and TR.get("last_good") else L   # data from the last scan that worked
    M = G.get("macro") or {}
    C = TR.get("closest") or []
    K = st.get("market") or {}
    LV = st.get("live") or {}
    act = [c for c in C if c.get("tier") == "actionable"]
    bos = [c for c in C if c.get("bos_ok")]
    known = any(c.get("bos_ok") is not None for c in C)
    verdict = ("tradeable: " + ", ".join(c["coin"].upper() for c in act) + " actionable") if act else \
              (f"setups forming: {len(bos)} coin(s) with a fresh breakout") if bos else \
              ("not a trading market right now" if known else "no scan details yet")
    if G is not L:
        verdict = (f"latest scan FAILED ({(L.get('diag') or {}).get('why') or 'see last_scan'}); no new trades until scans work. "
                   f"The last good scan ({str(G.get('started'))[11:16]}) said: {verdict}")
    blockers = []
    for c in C[:5]:
        miss = []
        if c.get("tier") != "actionable":
            if c.get("bos_ok") is False:
                miss.append("no fresh breakout")
            if isinstance(c.get("chop"), (int, float)) and c["chop"] >= 50:
                miss.append(f"choppy {c['chop']:.0f}")
            if c.get("hostile"):
                miss.append("stop-hostile")
        blockers.append({"coin": c["coin"].upper(), "interest": c.get("interest"), "tier": c.get("tier"),
                         "direction": c.get("dir"), "missing": miss, "screener_reason": c.get("why") or c.get("reason")})
    g = st.get("guardian") or {}
    sv = st.get("service") or {}
    positions = []
    for p in LV.get("positions") or []:
        nxt = next((l for l in p.get("ladder") or [] if not l.get("reached")), None)
        due = [l for l in p.get("ladder") or [] if l.get("pending")]
        positions.append({"coin": p.get("coin"), "side": p.get("side"), "entry": p.get("entry"), "price": p.get("mark"),
                          "pnl_usd": round(p.get("upnl") or 0, 2), "r_multiple": round(p["r_mult"], 2) if p.get("r_mult") is not None else None,
                          "stop": p.get("stop"), "target": p.get("target"), "protected": p.get("protected"),
                          "progress_to_target_pct": round(p["progress"] * 100) if p.get("progress") is not None else None,
                          "guardian_next": (f"stop moves to {due[-1]['sl_px']:.6g} at the next check" if due else
                                            f"at {nxt['trigger_px']:.6g} the stop moves to {nxt['sl_px']:.6g}" if nxt else None)})
    out = {
        "machine": st.get("host"), "via_snapshot": bool((st.get("mirror") or {}).get("ok")),
        "snapshot_age_min": round(((st.get("mirror") or {}).get("age_s") or 0) / 60, 1) if st.get("mirror") else None,
        "health": {"scheduler": "running" if sv.get("running") else ("not installed" if not sv.get("installed") else "stopped"),
                   "guardian": g.get("text"), "auto_trading": (st.get("auto_trading") or {}).get("text"),
                   "warnings": st.get("warnings") or []},
        "market_mood": {"score": M.get("score"), "summary": M.get("summary"), "drive_pct": round(M["drive"] * 100) if M.get("drive") is not None else None,
                        "btc_chop": (G.get("macro_chop") or {}).get("btc"), "from_scan_at": G.get("started")},
        "last_scan": {"at": L.get("started"), "ok": L.get("ok"),
                      "why_failed": (L.get("diag") or {}).get("why") if L.get("ok") is False else None,
                      "failing_since": (TR.get("last_good") or {}).get("failed_since") if L.get("ok") is False else None,
                      "next_scan": next((p.get("next_run") for p in st.get("plans") or []
                                         if p.get("kind") == "trading" and p.get("enabled") and p.get("next_run")), None),
                      "recent": [("ok" if r.get("ok") else "failed") + " " + str(r.get("at") or "")[11:16]
                                 for r in (TR.get("recent_runs") or [])[:6]]},
        "verdict": verdict, "closest_coins": blockers,
        "watch_list": [f"{w.get('coin', '').upper()} {(w.get('direction') or '').lower()}".strip() for w in G.get("workbook") or []],
        "live_market": {k: K.get(k) for k in ("majors", "up", "down", "median_chg", "funding_8h")} if K.get("ok") else None,
        "open_positions": positions,
        "pending_entries": [{"coin": e.get("coin"), "side": e.get("side"), "limit": e.get("px"), "price": e.get("mark"),
                             "stop": e.get("stop"), "target": e.get("target")} for e in LV.get("entries") or []],
        "last_ai_decisions": (TR.get("last_decisions") or {}).get("items"),
    }
    return out


def trade_explain(coin: Optional[str]) -> Dict[str, Any]:
    """Why a trade was (or wasn't) taken: the full decision context from the learning journal."""
    try:
        j = json.loads(_journal_path().read_text())
    except Exception:
        j = {}
    if _viewer_url() or (not j.get("entries") and _mirror_url()):   # a viewer answers from the trading machine's journal
        j = mirror_journal() or j
    ents = list((j.get("entries") or {}).values())
    if coin:
        ents = [e for e in ents if e.get("coin") == coin.lower().replace("/usdc", "").strip()]
    if not ents:
        return {"found": False, "note": ("No AI decision recorded" + (f" for {coin.upper()}" if coin else "") +
                                         " yet. The journal fills when a scan gets as far as the AI scoring a coin.")}
    e = max(ents, key=lambda x: x.get("decided_at") or "")
    keep = {k: e.get(k) for k in ("coin", "direction", "decided_at", "entered", "timing", "score_txt", "tier", "threshold",
                                  "planned", "signal_regime", "sentiment", "market", "account_equity", "analyst_text", "news")}
    keep["screener_view"] = e.get("screener_text")
    keep["other_decisions_recorded"] = len(ents) - 1
    return {"found": True, "decision": keep}


# ---------------------------------------------------------------------------
# Lab guide, coin report, scan report, learning report (chat answers, read-only)
# ---------------------------------------------------------------------------
LAB_GUIDE: Dict[str, Dict[str, Any]] = {
    "target_distance": {"title": "Target distance (Tune)", "aliases": ["target", "target distance", "2r target", "min_rr", "rr", "reward risk", "min_rr_feasibility", "min_rr_good"], "text": (
        "A row that replays every finished pretend position with the target moved: 0.5R, 0.75R, 1R, 1.25R, 1.5R and the "
        "2R the lab actually uses. It does not re-run anything -- each position records how far it ever ran in the called "
        "direction (mfe_r), and a position stops being followed when it hits its stop, so if it ran past a nearer target it "
        "would have filled there. Entry, stop and direction never change; only the target moves. The matching Ataria "
        "settings are scoring.min_rr_feasibility on the screener and min_rr_good in the trading plan. Two cautions: this is "
        "the fixed rule WITHOUT the guardian ladder, so it does not line up with the ladder row; and when every target "
        "loses money the row says MIXED and states that the better one is less bad rather than good, instead of "
        "recommending a loss.")},
    "placed_or_passed": {"title": "Entered or passed, and rejected orders", "aliases": ["placed", "passed", "placed or passed", "did the ai filter work", "not placed", "skipped orders", "ai decisions", "rejected", "never saw", "guardrail"], "text": (
        "The AI decisions tab was retired on 13 December 2026: with only a handful of AI trades it had nothing to say "
        "yet, and its trades already show on Results > Your trades tagged AI. Its one live part moved there: ORDERS THE "
        "EXCHANGE NEVER SAW, folded at the foot of Your trades, lists orders the AI decided to place that Ataria's own "
        "checks rejected before they reached Hyperliquid, each with its date and Ataria's reason. It only appears when "
        "there is at least one. The entered-or-passed comparison (the AI's own plans checked against real candles, "
        "entered versus passed) still runs: ask for the learning report. It needs about 8 finished on each side before it "
        "means anything.")},
    "how_it_works": {"title": "The How it works tab", "aliases": ["how it works", "guide tab", "animation", "ladder animation", "explainer", "new user", "getting started"], "text": (
        "A tab that explains the lab itself: what it is, an animation of the guardian ladder drawn from the live rung "
        "settings, how a pretend position is opened and followed, what R, ATR, interest and score each mean, and what the "
        "lab will not tell you. It is the place to send someone new. The first-run note on Now links straight to it.")},
    "ai_score": {"title": "The AI's score is a gate, not a dial", "aliases": ["score", "score_threshold", "conviction", "w_structure", "out of 13", "structure gate"], "text": (
        "The agent scores a setup out of 13 from three weights: 10 for structure, 1 for market cap, 2 for a catalyst. The "
        "structure weight is all-or-nothing -- it is awarded only when fresh aligned structure and a valid stop both pass. "
        "So a setup that fails it can reach 3 at most, and one that passes starts at 10. There is no middle. That means "
        "score_threshold chooses which KIND of setup may enter, not how many: at 10 a clean setup is enough on its own, at "
        "11 it also needs an established coin or a catalyst, at 12 a catalyst, at 13 all three. The score is calculated by "
        "the agent and only for coins the screener hands it as actionable, so a coin the AI never traded has no score at "
        "all -- which is why the lab's own rows use the screener's interest instead.")},
    "overview": {"title": "What the trading lab is", "aliases": ["lab", "layout", "panels", "tabs", "card", "what is"], "text": (
        "The lab is a read-only dashboard for the Ataria auto-trader, in four tabs. NOW answers 'is it running and safe': "
        "a headline, today's scans (AI scans at five past; a rule-based routine, if you run one, as small ticks), four "
        "status lights (account, guardian, auto-trading, last scan), live trades while a position is open, market mood "
        "and the coins on the radar. RESULTS holds Your trades (real closed trades, tagged AI, Routine or Manual) and "
        "Skipped coins (what the coins the AI passed on would have made, as pretend positions). TUNE is one page: your "
        "settings now, the tested settings to keep, recommended changes, and every setting to search. HOW IT WORKS "
        "explains the lab itself, with an animation of the guardian ladder. Beside the tabs: refresh, the theme button "
        "(dark, light, Flight deck, which adds the R tape of open positions, and Premium, a plain look with one row per open "
        "trade) and [$] presentation mode, which shows "
        "every cash figure as a % of the account. The lab never places or changes orders; its only two buttons (run "
        "guardian now, stop ai steps) ask before acting.")},
    "market_pulse": {"title": "Market pulse", "aliases": ["pulse", "mood", "gauge", "bias", "bearish", "bullish", "tape", "funding", "breadth", "live now", "rally", "sell-off"], "text": (
        "Left: the MOOD GAUGE, the screener's BTC/ETH bias from the last scan, from -1 (strongly bearish) to +1 "
        "(strongly bullish), with a trail of recent scans. Under it, LIVE NOW is a live estimate from Hyperliquid on every "
        "refresh: half from breadth (coins up minus coins down out of the 60 most-traded perps) and half from their median "
        "24h move; it keeps working when scans fail. Middle: the VERDICT -- 'Tradeable' (a coin is actionable and the AI is "
        "scoring it), 'Setups forming' (some coins have a fresh breakout but fail another check) or 'Not a trading market "
        "right now' -- plus the reasons, the scan time and the next scan. If the latest scan failed it shows the last good "
        "scan, labelled. Right: the LIVE TAPE: BTC/ETH/SOL, one tick per coin coloured by its 24h move, up vs down count, "
        "median move and funding per 8h (above +0.03% = longs crowded, below -0.005% = shorts crowded). A 'Broad rally' or "
        "'Broad sell-off' banner shows when 80%+ of those coins move the same way with a median move of 3%+. A mood is "
        "not a trade signal: trades need the per-coin checks too.")},
    "screener_tiers": {"title": "Screener tiers", "aliases": ["tier", "actionable", "moderate", "needs review", "already held", "exposure", "shortlisted", "interest"], "text": (
        "Every scan the screener ranks the top 60 coins by market cap after its filters (24h move of 2.5%+, volume $1M+, "
        "market cap $50M+). INTEREST is its attention score from the 24h move and volume only -- how lively a coin is, not "
        "how good the setup is. Each coin then gets a tier: ACTIONABLE = passed every check, so it goes to the AI (entry "
        "analyst) to score; MODERATE = close, the workbook curator may add it to the watch list; ALREADY HELD = you have a "
        "position in it; NEEDS REVIEW = something unusual. Only actionable coins can lead to an order.")},
    "checks": {"title": "The checks a coin must pass", "aliases": ["gate", "gates", "breakout", "bos", "fresh breakout", "chop", "choppiness", "choppy", "stop hostile", "hostile", "overextended", "overextension", "what's missing", "what is missing", "blocked", "why no trades", "stopping trades"], "text": (
        "1) FRESH BREAKOUT (BOS, break of structure): price must have broken a recent swing high/low lately; 'no fresh' is "
        "the most common blocker. 2) CHOPPINESS per coin (0-100): under the grey zone (50) is fine, 50-60 needs a clean "
        "breakout, 60+ is blocked. The BTC chop in the pulse is the market's, not the coin's. 3) REWARD-TO-RISK at least the "
        "minimum (e.g. 1.8) from realistic stop and target levels. 4) NOT OVEREXTENDED: no chasing a coin that has "
        "already run far from its average. 5) In a RANGING market, a confirmed bounce off the range boundary. STOP-HOSTILE "
        "means the price swings so much the stop would likely be hit by noise -- a warning that lowers the setup's quality. "
        "The lab's 'what's missing' line lists the failed checks per coin.")},
    "heat_map": {"title": "Coin heat map", "aliases": ["heat", "heatmap", "squares", "grid", "glow", "pulses"], "text": (
        "Under 1:history. Rows are coins, columns are the last ~30 scans (newest on the right). Each square's colour is the "
        "coin's interest score that scan; a green square = actionable (sent to the AI); a diamond = an order was placed; a dot "
        "= on the watch list now. Only a coin actionable in the latest scan pulses; scores of 10+ glow but stay still. The "
        "line above it says what is stopping trades across the coins, the bars on the right show each coin's recent scores, "
        "and 'show all' lists more coins. Hover a square for its checks.")},
    "skipped_split": {"title": "Skipped coins: longs, shorts and both together", "aliases": ["pretend position", "pretend positions", "skipped coins", "skipped", "longs and shorts", "long rule", "short rule", "both together", "fixed 2r", "pump guard", "why shorts", "shorts fixed"], "text": (
        "The top of Results > Skipped coins shows the coins the AI passed on in two parts, each under its own rule, because "
        "the evidence says longs and shorts need different ones. LONGS: interest 10 or more, managed by the guardian ladder. "
        "SHORTS: any interest, but skipping coins up more than 20% in the last 24 hours, judged on a fixed 2R target with "
        "the ladder drawn on the same chart for comparison. Why: across 39 finished pretend shorts (all in a risk-off "
        "market, mid-November to mid-December 2026) a fixed 2R target made +33R against +13R with the ladder, whose first "
        "rung closed 8 of the 24 winners at about break-even; and every short at interest 11+ was on a coin that had just "
        "pumped 13 to 94% in a day (interest rewards a big 24-hour move), which came to 0R while the rest made +33R. BOTH "
        "TOGETHER adds the two and says how many were open at once at most -- usually far more than an account's position "
        "limit, so it is a ceiling, not a forecast. Every figure comes from the rows in Every position, with the data, so "
        "each can be checked there with the filters. It is still one kind of market: the lab keeps following shorts in "
        "every market, so the comparison updates when the market turns.")},
    "watch_list": {"title": "Watch list (workbook)", "aliases": ["watch", "watching", "workbook", "curator", "watchlist", "on watch"], "text": (
        "The workbook is the AI's watch list, kept by the workbook curator step each scan: it adds up to a few moderate coins "
        "per run, keeps pending limit orders and held trades, and removes stale WATCH entries after the plan's set number "
        "of days. Capacity (e.g. 10) is the plan's workbook_capacity; 'watching 3/10' means 3 of 10 slots used. Watching is "
        "not trading: a watched coin still has to become actionable.")},
    "ai_decision": {"title": "How the AI decides a trade", "aliases": ["ai", "entry analyst", "score", "threshold", "outstanding", "good tier", "decision", "why did it take", "why skip", "13"], "text": (
        "For actionable coins the entry analyst (an AI agent, with news from the researcher steps) scores the setup out of "
        "13 against a threshold (default 10). Above the threshold = OUTSTANDING, which may use the plan's outstanding risk "
        "per trade; at the threshold = GOOD, using the good risk; below = passed, no order. It plans entry, stop and target "
        "and needs the minimum reward-to-risk. Ataria's own limits still apply (risk cap, leverage, margin, max positions, "
        "circuit breaker). Ask 'why did it take/skip <coin>' for the full reasoning (trade_explain).")},
    "guardian": {"title": "Stop-loss guardian and its profit ladder", "aliases": ["guardian", "sentinel", "stop moves", "ladder", "trailing", "break even", "breakeven", "protect", "rung"], "text": (
        "The guardian runs every 15 minutes (its own plan), checks open positions and orders, and moves stops up a profit "
        "ladder as price travels from entry towards target. In the default ladder, at 30% of the way the stop goes to about break-even (+1%), at 40% "
        "it locks 10%, 50%->23%, 60%->36%, 70%->50%, 80%->62%, 90%->74% of the move. It only ever tightens stops, and it "
        "also runs the circuit breaker check. 'Run guardian now' in the lab triggers one check immediately.")},
    "live_trades": {"title": "Live trades card", "aliases": ["live trade", "open trade", "position", "track", "r multiple", "r-multiple", "pnl", "liquidation", "pending entry", "entry order"], "text": (
        "Shown only while trading. Each position sits on a track from its stop to its target with the live price, the "
        "guardian's ladder rungs (reached ones filled), P&L in $, in R and in %, distances to stop/target/liquidation and "
        "time in trade. R (R multiple) = profit divided by the money at risk at entry: +1R means you made what you risked. "
        "Pending entry orders show how far price is from the entry. It refreshes every 15 s while a trade is open. "
        "A short the routine placed on its fixed rule is marked 'Fixed rule' (and 'fixed' on the Flight deck R tape) and "
        "shows no rungs: the guardian leaves it alone, so its stop and 2R target stay where the routine placed them until "
        "one is hit.")},
    "circuit_breaker": {"title": "Circuit breaker", "aliases": ["breaker", "circuit", "tripped", "daily loss"], "text": (
        "If the account loses more than the set percentage (e.g. -5%) within the window (24 h), the circuit breaker "
        "trips: no new trades until the loss ages out of the window, and the guardian closes at market every open trade whose stop isn't yet at or past entry. Trades already protected past entry keep running. A routine short on the fixed rule "
        "never is (its stop stays where it was placed), so a trip closes it. Set it wider than a "
        "normal bad day (all your open trades stopping out together), so it acts as a safety net rather than cutting "
        "trades before their own stops.")},
    "scan_failed": {"title": "When a scan fails", "aliases": ["failed", "fail", "error", "crash", "why line", "red line"], "text": (
        "A failed scan shows a red 'why:' line under last scan, worked out by the lab from the scan's report and from "
        "orakle.log/bureau.log around that time, with the raw error underneath. Missing coin data (e.g. a coin with no 24h "
        "change) is a provider problem that only Ataria's developer can guard against; timeouts and rate limits usually "
        "clear by the next scan. While scans fail the guardian keeps protecting open trades, no new trades are opened, and the "
        "pulse uses the last good scan.")},
    "settings_score": {"title": "The risk check", "aliases": ["score", "grade", "100", "worst day", "break-even win rate", "sliders", "what if", "risk per trade", "risk lab", "risk-lab", "monte carlo", "losing run", "position size", "risk check"], "text": (
        "The risk check scores how well the wizard's risk settings fit together (not how the strategy will perform): risk "
        "per trade vs the margin cap, how many positions fit, the 'worst day' if every open position stops out at once vs "
        "the circuit breaker, and the break-even win rate from the minimum reward-to-risk (1 / (1 + R:R)). Its findings "
        "appear on the Tune page under Recommended changes, FROM THE RISK CHECK. The old Risk lab sliders are no longer "
        "shown. Nothing is saved -- changes are made in the Setup Wizard.")},
    "presentation_mode": {"title": "Presentation mode ([$])", "aliases": ["presentation", "presentation mode", "[$]", "hide balance", "screenshot", "share", "video", "percent", "%"], "text": (
        "The [$] button beside the tabs turns every cash figure on every page into a % of the account and shows the "
        "account value as dots, so a screenshot, screen share or video discloses no balance. Press it again ([%]) for "
        "dollars. The lab remembers the choice on each device, and inside Ainara separately from the browser. The CSV "
        "download and the copy-for-Ainara order text keep real dollars. Results in R are always safe to share.")},
    "flight_deck": {"title": "Themes: Flight deck with its R tape, and Premium", "aliases": ["flight deck", "premium", "theme", "r tape", "tape", "dark", "light", "look", "diamond", "hollow"], "text": (
        "The theme button steps through dark, light, Flight deck and Premium. Flight deck adds the R TAPE under the header on "
        "every page: each open position on one line between its stop (-1R) and its target. A solid diamond is a live "
        "position, a hollow one tagged lab is a pretend position; the faint amber ticks are the guardian ladder's rungs; "
        "a green bar back to a green mark shows what a raised stop has locked in, a red mark a stop still on the loss "
        "side. The markers sweep out from 0R once when the page opens. PREMIUM is the fourth theme: plain dark, with green only for "
        "profit, red for loss or risk and amber for something that needs a look. Its Now page opens with the account value "
        "and its change today and over 7 days, then one row per live trade (white bar = stop, dot = price now, ring = "
        "target, red band = still at risk; choose a row for its prices), today's scans, the market and the coins closest to "
        "a trade. The mood dial and coin radar are behind a button at the bottom of that page.")},
    "viewer": {"title": "Viewer, phone and laptop", "aliases": ["viewer", "mirror", "snapshot", "phone", "iphone", "laptop", "unreachable", "tailscale"], "text": (
        "The trading machine (e.g. a 24/7 mini PC) writes a read-only snapshot every 2 minutes and serves the lab on port 8766 for the "
        "phone. Another computer with lab_share.yaml set is a VIEWER: it shows the trading machine's scans and settings "
        "from that snapshot and reads prices and open trades live from Hyperliquid; its buttons are hidden. 'Trading "
        "machine unreachable' means the snapshot couldn't be fetched (machine off, lab-share stopped, or a home-network "
        "address used while away -- the Tailscale address works anywhere).")},
    "history_tab": {"title": "Your trades and the learning journal", "aliases": ["history", "account value", "equity", "journal", "learning", "win rate", "trades", "your trades", "placed by", "manual", "routine"], "text": (
        "Results > Your trades shows your real closed Hyperliquid trades, rebuilt from fills. Filter by period, side and "
        "PLACED BY: Ataria (the AI and your routine), Manual (trades you placed by hand) or All. The net P&L card carries "
        "the account value over the last 7 days; then win rate, profit factor, win vs loss size, worst drawdown, fees and "
        "funding, the cumulative P&L line, recent trades tagged AI, Routine or Manual, the watch history per coin, the "
        "coin heat map and, folded at the foot, orders the exchange never saw. A trade counts as the AI's only when an AI "
        "decision on the same coin and side placed an order that was not rejected; a routine trade is matched from the "
        "routine's own run report. The lab also keeps a learning journal (trade_journal.json): the full context of every "
        "AI decision and a log of settings changes, which the learning report uses to link decisions to results.")},
    "r_multiple": {"title": "R, and why results are not in money", "aliases": ["r", "what is r", "r multiple", "1r", "2r", "-1r", "r value", "what does r mean", "why not dollars", "money"], "text": (
        "One R is what a trade puts at risk: the distance from the entry to the stop, sized by the plan's risk "
        "percent of the account. A trade that ends at +2R made twice what it risked. One at -1R lost all of it. "
        "Zero means it came out level. The lab shows R rather than money so a result does not depend on the "
        "account size -- a +2R trade reads the same on a $400 account as on a $40,000 one, and totals from "
        "different weeks stay comparable even as the balance moves. The main page prints what one R is worth in "
        "money at the current balance (or as a % of the account in presentation mode), and the Your trades table shows both side by side. One caution on adding "
        "them up: a total of +5R is five times the risk per trade, not five times the account.")},
    "suggested_settings": {"title": "Tune: settings to keep and recommended changes", "aliases": ["suggested", "suggestion", "tune", "tuning", "replay", "keep", "worth testing", "too early", "should i change", "what should i change", "interest", "interest cutoff", "score threshold", "recommended", "your settings now"], "text": (
        "Tune is one page. YOUR SETTINGS NOW: eight tiles (risk per trade, max open positions, the AI's score to enter, "
        "the target, the stop-hostility gate, the guardian ladder, leverage and the circuit breaker), each marked Keep, "
        "Worth testing or See note where the lab has a verdict. TESTED: KEEP: the lab re-runs every finished pretend "
        "position at several values of a setting and compares the totals in R; one line per setting your results back, "
        "opening to a chart of the running total at each value. RECOMMENDED CHANGES: a change is only suggested when it "
        "beat your current value on BOTH the older positions and the newer ones the comparison never saw, with at least "
        "30 finished positions, so one lucky stretch cannot carry it. Under it, FROM THE RISK CHECK lists what the "
        "settings check flags (worked out from the settings, not from results, so it can disagree with them), and STILL "
        "MEASURING lists rows waiting for enough positions. The rows are the screener interest cutoff, max open "
        "positions, the stop-hostility gate, the guardian ladder, target distance and indicator filters. Two traps. The "
        "INTEREST score is the screener's pre-filter, 70% trading volume and 30% the 24-hour move: it ranks how liquid "
        "and busy a coin is, not how good the setup is, and it is NOT the plan's score_threshold, the AI's conviction "
        "score out of 13. And a waiting row is not always counting up: in a quiet market the coins it counts can stop "
        "appearing for days. Nothing here changes Ataria: every change is made by hand in the Setup Wizard or the trading "
        "plan.")},
    "why_blocked": {"title": "Why coins don't reach the AI", "aliases": ["isn't it trading", "isnt it trading", "nothing happening", "why so few", "why blocked", "blocked", "gate", "gates", "not trading", "why no trades", "passive", "nothing to trade", "stopped", "shortlist", "hostility gate", "regime unclear"], "text": (
        "Folded at the foot of the Tune page, under All settings. Most coins never get as far as a trading decision, and this counts where they "
        "stop. The first line is the funnel: coins that reached the shortlist, how many became actionable, and when the last "
        "actionable setup was. Then one row per gate -- stop hostility, an unclear regime, range walls not tested enough, "
        "overextension, choppiness and so on -- with how often it fired and the Setup Wizard setting behind it. Where the "
        "screener printed a reason the lab quotes it; where it did not, the lab uses the section the coin was filed under "
        "and says so. Each row then reports WHAT HAPPENED NEXT: how far price moved in the direction the screener called, "
        "in ATR, over the following 24 and 48 hours. A NEGATIVE number means those coins went the other way, so the gate was "
        "right to refuse them. A POSITIVE number means they ran the way the screener expected, so the gate may be costing "
        "trades. That is the difference between knowing where the constraint is and knowing whether to touch it. Two limits: "
        "a move in the called direction does not mean the trade would have won, because the stop could have been hit first "
        "on the way; and only scans older than 50 hours are measured, so the last two days never count.")},
    "settings_tab": {"title": "All settings (Tune)", "aliases": ["settings tab", "all settings", "211", "257", "what have i changed", "change history", "timeline", "plan variables", "defaults", "search settings"], "text": (
        "The last section of the Tune page: one searchable list of everything that decides a trade, wherever it is "
        "written down -- Ataria's documented settings, anything in your config Ataria does not document, your trading "
        "plan and your guardian's ladder and timing rules. Tick 'only what's mine' to see what differs from Ataria's "
        "defaults. Anything whose name looks like a credential is listed without its value. Folded underneath: WHAT "
        "YOU'VE CHANGED, every settings or plan change the lab has recorded, newest first (results before and after a "
        "change are not like for like, so give a change a few weeks before judging it), and WHY COINS DON'T REACH THE AI.")},
}


def lab_guide(topic: Optional[str]) -> Dict[str, Any]:
    if not topic:
        return {"topics": {k: v["title"] for k, v in LAB_GUIDE.items()}, "overview": LAB_GUIDE["overview"]["text"],
                "note": "Ask for a topic for the details."}
    q = topic.lower().strip()
    scored = []
    for k, v in LAB_GUIDE.items():
        s = 0
        if q == k or q.replace(" ", "_") == k:
            s += 10
        for a in [k.replace("_", " ")] + v["aliases"]:
            hit = (re.search(r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])", q) is not None
                   if len(a) <= 2 else a in q)
            if hit:
                s += 2 + len(a) / 10
            elif q in a:
                s += 1
        if s:
            scored.append((s, k))
    scored.sort(reverse=True)
    hits = [k for sc, k in scored[:2] if sc >= scored[0][0] / 2] or ["overview"]
    return {"topic": topic, "answers": [{"title": LAB_GUIDE[k]["title"], "text": LAB_GUIDE[k]["text"]} for k in hits],
            "other_topics": [LAB_GUIDE[k]["title"] for k in LAB_GUIDE if k not in hits]}


def _gate_issues(c: Dict[str, Any], grey: float = 50, hard: float = 60) -> List[str]:
    if c.get("tier") == "actionable":
        return []
    out = []
    if c.get("bos_ok") is False:
        out.append("no fresh breakout")
    ch = c.get("chop")
    if isinstance(ch, (int, float)):
        if ch >= hard:
            out.append(f"too choppy ({ch:.0f})")
        elif ch >= grey:
            out.append(f"choppy {ch:.0f}: needs a clean breakout")
    if c.get("hostile"):
        out.append("stop-hostile")
    return out


def _journal_any() -> Dict[str, Any]:
    try:
        j = json.loads(_journal_path().read_text())
    except Exception:
        j = {}
    if _viewer_url() or (not j.get("entries") and _mirror_url()):
        j = mirror_journal() or j
    return j or {}


def _ms_iso(ms: Optional[int]) -> Optional[str]:
    return datetime.fromtimestamp(ms / 1000).astimezone().isoformat(timespec="minutes") if ms else None


def _trade_rows(trades: List[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(trades)
    wins = sum(1 for t in trades if t.get("outcome") == "WIN")
    losses = sum(1 for t in trades if t.get("outcome") == "LOSS")
    net = sum(t.get("net") or 0 for t in trades)
    return {"trades": n, "wins": wins, "losses": losses, "breakeven": n - wins - losses,
            "win_rate_pct": round(wins / (wins + losses) * 100, 1) if wins + losses else None,
            "net_usd": round(net, 2), "avg_usd": round(net / n, 2) if n else None}


def coin_report(coin: Optional[str]) -> Dict[str, Any]:
    if not coin:
        return {"found": False, "note": "Say which coin, e.g. SOL."}
    c = coin.lower().replace("/usdc", "").replace("-perp", "").strip()
    st = system_status()
    TR = st.get("trading") or {}
    heat = TR.get("heat") or {}
    grey, hard = heat.get("chop_grey") or 50, heat.get("chop_hard") or 60
    out: Dict[str, Any] = {"coin": c.upper()}
    cand = next((x for x in TR.get("closest") or [] if x.get("coin") == c), None)
    scan_at = TR.get("closest_from") or (TR.get("last") or {}).get("started")
    if cand:
        out["latest_scan"] = {"at": scan_at, "tier": cand.get("tier"), "interest": cand.get("interest"),
                              "direction": cand.get("dir"), "regime": cand.get("regime"),
                              "fresh_breakout": cand.get("bos_ok"), "breakout_text": cand.get("bos"),
                              "choppiness": cand.get("chop"), "stop_hostile": cand.get("hostile"),
                              "missing": _gate_issues(cand, grey, hard) if cand.get("tier") != "actionable" else [],
                              "screener_says": cand.get("why") or cand.get("reason")}
    else:
        out["latest_scan"] = {"at": scan_at, "note": "Not among the latest scan's candidates (filtered out: too quiet, "
                                                      "too small, or outside the top 60)."}
    LL = TR.get("last") or {}
    wl = ((TR.get("last_good") or {}) if LL.get("ok") is False and TR.get("last_good") else LL).get("workbook") or []
    w = next((x for x in wl if x.get("coin") == c), None)
    out["on_watch_list"] = {"now": bool(w), "direction": (w or {}).get("direction")}
    hrec = next((x for x in (TR.get("history") or {}).get("coins") or [] if x.get("coin") == c), None)
    if hrec:
        out["watch_history"] = {k: hrec.get(k) for k in ("watched", "shortlisted", "actionable", "considered", "traded",
                                                           "max_interest", "avg_interest", "longest_streak",
                                                           "current_streak", "first_seen", "last_seen", "directions")}
        out["watch_history"]["scans_in_log"] = (TR.get("history") or {}).get("runs")
    row = next((r for r in heat.get("rows") or [] if r.get("coin") == c), None)
    if row:
        cols = heat.get("cols") or []
        trail = []
        for col, cell in list(zip(cols, row.get("cells") or []))[-10:]:
            if cell:
                trail.append({"at": col.get("t"), "interest": cell.get("i"), "tier": cell.get("tier"),
                              "watched": cell.get("w"), "breakout": cell.get("bos_ok"), "chop": cell.get("chop"),
                              "order": cell.get("trade")})
        out["last_scans"] = trail
        out["interest_trend"] = row.get("trend")
    ents = [e for e in (_journal_any().get("entries") or {}).values() if e.get("coin") == c]
    ents.sort(key=lambda e: e.get("decided_at") or "", reverse=True)
    out["ai_decisions"] = [{"at": e.get("decided_at"), "direction": e.get("direction"), "score": e.get("score_txt"),
                            "threshold": e.get("threshold"), "tier": e.get("tier"), "entered": e.get("entered"),
                            "rr": (e.get("planned") or {}).get("rr")} for e in ents[:6]]
    pos = next((p for p in (st.get("live") or {}).get("positions") or [] if str(p.get("coin", "")).lower() == c), None)
    if pos:
        out["open_position"] = {k: pos.get(k) for k in ("side", "entry", "mark", "stop", "target", "upnl", "r_mult", "protected")}
    addr = _cfg_get("apis.cryptoexchanges.hyperliquid.wallet_address")
    if addr:
        h = fetch_trade_history(addr, None)
        if h.get("ok"):
            tr = [t for t in h["trades"] if str(t.get("coin", "")).lower() == c]
            out["your_trades"] = _trade_rows(tr)
            out["your_trades"]["last"] = [{"side": t.get("side"), "opened": _ms_iso(t.get("open")), "closed": _ms_iso(t.get("close")),
                                           "net_usd": round(t.get("net") or 0, 2), "outcome": t.get("outcome")} for t in tr[-5:][::-1]]
    out["how_to_read"] = ("interest = how lively the coin is (24h move + volume), not setup quality; only 'actionable' "
                          "coins reach the AI; 'missing' lists the checks it failed.")
    return out


def scan_report() -> Dict[str, Any]:
    st = system_status()
    TR = st.get("trading") or {}
    L = TR.get("last") or {}
    if not L:
        return {"found": False, "note": "No trading scan recorded yet on the trading machine."}
    heat = TR.get("heat") or {}
    grey, hard = heat.get("chop_grey") or 50, heat.get("chop_hard") or 60
    out: Dict[str, Any] = {"at": L.get("started"), "ok": L.get("ok")}
    if L.get("ok") is False:
        d = L.get("diag") or {}
        out["failed"] = {"why": d.get("why"), "step": d.get("step"), "error": d.get("error"), "where": d.get("where")}
        lg = TR.get("last_good")
        if lg:
            out["last_good_scan"] = lg.get("started")
            out["failing_since"] = lg.get("failed_since")
    G = TR.get("last_good") if L.get("ok") is False and TR.get("last_good") else L
    if G is not L:
        out["note"] = "The latest scan failed, so the details below are from the last scan that worked (last_good_scan)."
    out["environment"] = G.get("environment")
    out["environment_reason"] = G.get("env_reason")
    out["coverage"] = G.get("coverage")
    m = G.get("macro") or {}
    out["market_mood"] = {"score": m.get("score"), "summary": m.get("summary"), "btc_chop": (G.get("macro_chop") or {}).get("btc")}
    cands = TR.get("closest") or []
    if TR.get("closest_from") and TR.get("closest_from") != L.get("started"):
        out["candidates_from"] = TR.get("closest_from")
    out["candidates"] = [{"coin": x.get("coin", "").upper(), "tier": x.get("tier"), "interest": x.get("interest"),
                          "direction": x.get("dir"), "watched": x.get("watched"),
                          "missing": _gate_issues(x, grey, hard), "screener_says": (x.get("why") or x.get("reason") or "")[:200] or None}
                         for x in cands[:12]]
    out["ai_ran"] = (L.get("steps") or {}).get("entry_analyst") == "ran"
    out["ai_decisions"] = [{"coin": (d.get("coin") or "").upper(), "direction": d.get("direction"), "score": d.get("score"),
                            "entered": bool(d.get("entered")), "rr": d.get("rr")} for d in G.get("decisions") or []]
    out["score_threshold"] = G.get("score_threshold")
    out["watch_list"] = [f"{(w.get('coin') or '').upper()} {(w.get('direction') or '').lower()}".strip() for w in G.get("workbook") or []]
    out["workbook_capacity"] = G.get("workbook_capacity")
    out["steps"] = L.get("steps")
    nxt = next((p for p in st.get("plans") or [] if p.get("kind") == "trading" and p.get("enabled") and p.get("next_run")), None)
    out["next_scan"] = nxt.get("next_run") if nxt else None
    rr = TR.get("recent_runs") or []
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    day = [r for r in rr if (r.get("at") or "") >= cutoff[:19]]
    out["last_24h"] = {"scans": len(day), "failed": sum(1 for r in day if r.get("ok") is False),
                       "ai_ran": sum(1 for r in day if r.get("ai_ran")),
                       "orders": sum(1 for r in day for d in r.get("decisions") or [] if d.get("entered"))}
    out["recent_scans"] = rr[:8]
    return out


def link_ai_trades(trades: List[Dict[str, Any]], entries: List[Dict[str, Any]],
                   window_h: float = 48.0) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
    """Match each AI decision that placed an order to the Hyperliquid trade that followed it
    (same coin and side, opened from 10 min before to `window_h` hours after the decision).
    Trades with no matching decision are the user's own (manual) trades."""
    def _ts(s: Optional[str]) -> float:
        try:
            return datetime.fromisoformat(str(s)).timestamp()
        except Exception:
            return 0.0
    linked, used = [], set()
    # A decision whose own order the trading log shows as refused placed nothing, so it cannot claim a
    # trade -- otherwise a manual trade on the same coin soon after is credited to the AI.
    try:
        _tlog = _trade_log()
    except Exception:  # noqa: BLE001
        _tlog = []

    def _refused(e: Dict[str, Any]) -> bool:
        if e.get("source") == "routine" or not _tlog:
            return False
        try:
            return _order_outcome(e, _tlog).get("state") == "rejected"
        except Exception:  # noqa: BLE001
            return False
    for e in sorted((e for e in entries if e.get("entered") and not _refused(e)), key=lambda e: e.get("decided_at") or ""):
        t0 = _ts(e.get("decided_at")) * 1000
        for i, t in enumerate(trades):
            if i in used or str(t.get("coin", "")).lower() != e.get("coin") or (t.get("side") or "") != (e.get("direction") or ""):
                continue
            if t0 - 600_000 <= (t.get("open") or 0) <= t0 + window_h * 3_600_000:
                used.add(i)
                linked.append((e, t))
                break
    return linked


_ROUTINE_CACHE: Dict[str, Any] = {}


def _routine_entries(days: int = 120) -> List[Dict[str, Any]]:
    """Orders your deterministic routine sent, one per place_order step that completed, read from the
    routine's own run reports (the AI journal never sees them). Guardian and AI-plan reports are skipped
    by name, so only a handful of files are ever read, and each is parsed once (cached by mtime)."""
    d = _reports_dir()
    if not d or not d.is_dir():
        return []
    cutoff = datetime.now().timestamp() - days * 86400
    out: List[Dict[str, Any]] = []
    for f in sorted(d.glob("plan_*.md")):
        n = f.name
        if "guardian" in n or "trading_template" in n:
            continue
        try:
            mt = f.stat().st_mtime
        except Exception:  # noqa: BLE001
            continue
        if mt < cutoff:
            continue
        hit = _ROUTINE_CACHE.get(n)
        if hit and hit[0] == mt:
            out.extend(hit[1])
            continue
        found: List[Dict[str, Any]] = []
        try:
            txt = f.read_text(errors="replace")
        except Exception:  # noqa: BLE001
            txt = ""
        if "### Step: `entry_planner`" in txt and "place_order_1" in txt:
            m = re.search(r"\*\*Start Time:\*\*\s*(\S+)", txt)
            done = sorted({int(x) for x in re.findall(r"^\| `place_order_(\d)` \| skill \| \u2705 Completed", txt, re.M)})
            if m and done:
                seg = txt.split("### Step: `entry_planner`", 1)[1].split("### Step:", 1)[0]
                res: Dict[str, Any] = {}
                mj = re.search(r"```text\s*\n(.*?)\n```", seg, re.S)
                if mj:
                    try:
                        res = (json.loads(mj.group(1)) or {}).get("result") or {}
                    except Exception:  # noqa: BLE001
                        res = {}
                for k in done:
                    o = res.get("order_%d" % k) if isinstance(res.get("order_%d" % k), dict) else None
                    if o is None:   # report trimmed: read the order's two fields straight from the text
                        mo = re.search(r'"order_%d":\s*\{(.*?)\}' % k, seg, re.S)
                        body = mo.group(1) if mo else ""
                        c = re.search(r'"coin_id":\s*"([^"]+)"', body)
                        a = re.search(r'"action":\s*"([^"]+)"', body)
                        o = {"coin_id": c.group(1) if c else "", "action": a.group(1) if a else ""}
                    coin = str(o.get("coin_id") or "").lower()
                    act = str(o.get("action") or "").lower()
                    side = "LONG" if act == "buy" else "SHORT" if act == "sell" else None
                    if coin and side:
                        found.append({"key": "routine:%s:%d" % (f.stem, k), "coin": coin, "direction": side,
                                      "decided_at": m.group(1), "entered": True, "source": "routine"})
        _ROUTINE_CACHE[n] = (mt, found)
        out.extend(found)
    return out


def _tag_guard_closes(trades: List[Dict[str, Any]]) -> None:
    """Name the guardian rule that closed a trade at market (circuit breaker, 7-day limit...) on the trade itself, from the
    report written at that moment. The page's own list only covers the last 72 hours, so older closes lost their label."""
    want = [t for t in trades if t.get("close") and t.get("close_type") == "market"]
    if not want:
        return
    files = [(d.timestamp() * 1000, f) for f in _reports_dir().iterdir() if f.name.endswith(".md") and (d := _report_dt(f.name))]
    for t in want:
        near = [f for ms, f in files if ms - 5 * 60_000 <= t["close"] <= ms + 30 * 60_000]
        for a in (x for f in near for x in _guard_file_actions(f)):
            if a["action"] == "close_position" and a["coin"] == str(t.get("coin") or "").lower():
                t["guard"] = {"label": a["label"], "reason": a["reason"]}
                break


def ataria_results(h: Dict[str, Any]) -> Dict[str, Any]:
    """Only the trades Ataria's AI opened (linked through the learning journal), for the phone's Results."""
    j = _journal_any()
    ents = list((j.get("entries") or {}).values())
    trades = [t for t in (h.get("trades") or []) if t.get("close")]
    linked = link_ai_trades(trades, ents)
    taken = {id(t) for _e, t in linked}
    try:
        rents = _routine_entries()
    except Exception:  # noqa: BLE001
        rents = []
    # the routine places market orders, so its trade opens within minutes of the run
    rlinked = link_ai_trades([t for t in trades if id(t) not in taken], rents, window_h=0.25) if rents else []
    mine = []
    for e, t in linked + rlinked:
        mine.append(dict(t, source=e.get("source") or "ai", ai_score=e.get("score_txt"), ai_tier=e.get("tier"),
                         decided_at=e.get("decided_at"), planned_rr=(e.get("planned") or {}).get("rr")))
    mine.sort(key=lambda t: t.get("close") or 0)
    _save_stop_cost(mine)
    try:
        _tag_guard_closes(mine)
    except Exception as e:  # noqa: BLE001  the label is a nicety; never let it break the results
        logger.warning("trading lab: guardian close labels failed: %s", e)
    since = min((e.get("decided_at") or "" for e in ents), default="") or None
    return {"trades": mine, "stats": trade_stats(mine) if mine else None, "since": since,
            "ai_orders": sum(1 for e in ents if e.get("entered")), "routine_orders": len(rents),
            "manual_excluded": len(trades) - len(mine)}


def watchlist_report(data: Dict[str, Any], coin: Optional[str], days: Optional[int], topic: Optional[str]) -> Dict[str, Any]:
    """The Watchlist's pretend positions in words and small tables, for chat: how the coins the AI skipped would have done
    with the guardian ladder, per coin and side, and what the winners had in common. Optional coin, days and a side or
    '10+' in topic narrow it down."""
    H = list(data.get("history") or [])
    rule = data.get("rule") or {}
    min_i = rule.get("min_interest") or PAPER_MIN_INTEREST
    if not H:
        return {"note": "No pretend positions are recorded yet (or the lab on the trading machine is older than this feature).", "view": "watch"}
    words = str(topic or "").lower()
    side = "LONG" if "long" in words else "SHORT" if "short" in words else None
    only_min = bool(re.search(r"10\s*\+|ten\s*plus|score", words))
    since = int((datetime.now().timestamp() - days * 86400) * 1000) if days else 0
    c = str(coin or "").upper().replace("/USDC", "").strip() or None
    rows = [h for h in H if (not c or h.get("coin") == c) and (not side or h.get("dir") == side)
            and (h.get("t0") or 0) >= since and (not only_min or (h.get("interest") or 0) >= min_i)]
    done = ("tp", "sl", "ladder", "expired")

    def lr(h: Dict[str, Any]) -> Optional[float]:      # as it would really have been traded: with the ladder
        if h.get("ls"):
            return h.get("lr") if h["ls"] in done else None
        return h.get("r") if h.get("status") in done else None

    def agg(hs: List[Dict[str, Any]], get=lr) -> Dict[str, Any]:
        rs = [v for v in (get(h) for h in hs) if isinstance(v, (int, float))]
        if not rs:
            return {"finished": 0}
        w = sum(1 for v in rs if v > 0)
        return {"finished": len(rs), "average_r": round(sum(rs) / len(rs), 2), "total_r": round(sum(rs), 2),
                "in_profit": f"{w} of {len(rs)} ({round(100 * w / len(rs))}%)"}

    def brief(h: Dict[str, Any]) -> Dict[str, Any]:
        st = h.get("ls") or h.get("status")
        v = lr(h)
        return {"coin": h.get("coin"), "side": str(h.get("dir") or "").lower(), "scanned": h.get("at"), "score": h.get("interest"),
                "result_r": v, "closed_at": {"tp": "target", "sl": "stop", "ladder": "raised stop", "expired": "expired"}.get(st, "still running"),
                "held_back_by": h.get("blocked")}

    fin = [h for h in rows if lr(h) is not None]
    run = [h for h in rows if lr(h) is None]
    out: Dict[str, Any] = {
        "what_this_is": ("Pretend positions: coins the screener analysed but the AI did not trade, entered by one fixed rule "
                         f"(next 15-minute open, stop {rule.get('atr_mult', PAPER_ATR_MULT)}x the 4h ATR, target {rule.get('rr', PAPER_RR)}R) and managed "
                         "with the guardian ladder. Results are in R (1R = the amount risked). No real orders; a record, not advice."),
        "filters": {"coin": c, "side": side.lower() if side else None, "period": f"last {days} days" if days else "everything recorded",
                    "scores": f"{min_i:g}+ only" if only_min else "every score"},
        "positions": {"followed": len(rows), "finished": len(fin), "running": len(run)},
        "with_guardian_ladder": agg(rows),
        "fixed_rule_for_comparison": agg(rows, lambda h: h.get("r") if h.get("status") in done else None),
    }
    usd = [h.get("lusd") if h.get("ls") else h.get("usd") for h in fin]
    usd = [v for v in usd if isinstance(v, (int, float))]
    if usd and rule.get("equity"):
        out["with_guardian_ladder"]["dollars_at_todays_balance"] = round(sum(usd), 2)
        out["with_guardian_ladder"]["balance_used"] = rule.get("equity")
    if not only_min:
        out["score_%g_plus_only" % min_i] = agg([h for h in rows if (h.get("interest") or 0) >= min_i])
    if not side:
        out["by_side"] = {k.lower(): agg([h for h in rows if h.get("dir") == k]) for k in ("LONG", "SHORT")}
    if not c:
        coins: Dict[str, List[Dict[str, Any]]] = {}
        for h in fin:
            coins.setdefault(h.get("coin") or "?", []).append(h)
        out["by_coin"] = [{"coin": k, **agg(v)} for k, v in sorted(coins.items(), key=lambda kv: -len(kv[1]))[:10]]
    ranked = sorted(fin, key=lambda h: lr(h) or 0)
    out["best"] = [brief(h) for h in ranked[::-1][:3]]
    out["worst"] = [brief(h) for h in ranked[:3]]
    out["running_now"] = [brief(h) for h in run[:8]]
    if c:      # one coin: its positions with what the screener saw each time
        keys = ("rsi", "adx", "chop", "bos_ok", "hostility", "aex_atr", "er", "bias", "bias_conf", "macd", "vol_x", "funding")
        out["positions_in_this_coin"] = [{**brief(h), "screener_saw": {k: (h.get("m") or {}).get(k) for k in keys if (h.get("m") or {}).get(k) is not None}}
                                         for h in rows[:8]]
    P = data.get("patterns") or {}
    if P.get("metrics") and not (c or side or days or only_min):      # the pattern search runs over everything, so only report it unfiltered
        leads = [m for m in P["metrics"] if m.get("state") in ("strong", "lead")]
        show = leads or P["metrics"][:3]
        out["what_the_winners_had_in_common"] = {
            "finished_positions": P.get("n"), "needed_before_trusting_it": P.get("need"),
            "status": (f"{len(leads)} measurement(s) currently separate winners from losers" if leads else "no measurement separates winners from losers yet")
                      + ("" if (P.get("n") or 0) >= (P.get("need") or 100) else "; too few positions to trust, treat as leads only"),
            "measurements": [{"measurement": m["name"], "strength": {"strong": "clear difference", "lead": "possible lead"}.get(m["state"], "no clear difference"),
                              "groups": [f"{g['label']}: {g['avg_r']:+.2f}R average, {g['wins']} of {g['n']} in profit" for g in m["groups"]]} for m in show[:6]],
            "caution": "With about 28 measurements, one or two look like leads by chance alone. A lead matters only if it holds as more positions finish.",
        }
    B = data.get("batches") or {}
    if B.get("n"):     # coins one scan picked up together: which were above entry at the same time and what they shared
        out["batches_same_scan"] = {
            "batches": B.get("n"), "finished": B.get("finished"), "ended_up": B.get("win"), "ended_down": B.get("lose"),
            "average_r_all_batches": B.get("base_avg"), "shared_means": f"{B.get('share_pct', 75)}%+ of a batch on the same side of a reading's split",
            "readings_shared_and_how_those_batches_did": [{"reading": e["n"], "side": e["g"], "finished_batches": e["batches"], "ended_up": e["win"],
                                                          "ended_down": e["lose"], "average_r": e["avg_r"]} for e in (B.get("shared") or [])[:8]],
            "latest": [{"scan": b.get("at"), "coins": [f"{x['coin']} {x['dir'].lower()} {'running' if x['r'] is None else ('%+.2fR' % x['r'])}" for x in b.get("pos") or []],
                        "most_above_entry_at_once": b.get("peak"), "hours_after_scan": b.get("peak_h"),
                        "shared": [f"{x['n']}: {x['g']} ({x['c']} of {x['of']})" for x in b.get("shared") or []]} for b in (B.get("batches") or [])[:5]],
            "caution": "Coins from one scan move with the market together, so a shared reading can look good because the whole market moved. "
                       "Under about 20 finished batches this is a record, not a pattern.",
        }
    if data.get("tuning"):    # findings turned into Ataria settings (only suggests a change that held on newer positions)
        out["suggested_settings"] = [{"setting": x["name"], "where": x["where"], "now": x.get("current"), "verdict": x["state"], "says": x["say"],
                                      "replay_total_r": {f"{c['v']}{(' ' + c['tag']) if c.get('tag') else ''}": c["sum"] for c in x.get("rows") or [] if c.get("n")}}
                                     for x in data["tuning"]]
    out["view"] = "watch"
    return out


def watchlist_export(data: Dict[str, Any], filt: Optional[str]) -> Dict[str, Any]:
    """Write the Watchlist's full table to a CSV file in this machine's Downloads folder (the lab's own panel cannot
    hand a file to the browser, so the skill saves it). filt is the page's filter state as JSON; the rows and columns
    match the page's own download."""
    import csv
    try:
        f = json.loads(filt) if filt else {}
    except Exception:  # noqa: BLE001
        f = {}
    H = list(data.get("r20_history" if f.get("src") == "r20" else "history") or [])
    if not H:
        return {"saved": False, "error": "There are no positions to export yet."}
    min_i = (data.get("rule") or {}).get("min_interest") or PAPER_MIN_INTEREST
    done = ("tp", "sl", "ladder", "expired")

    def lr(h: Dict[str, Any]) -> Optional[float]:
        if h.get("ls"):
            return h.get("lr") if h["ls"] in done else None
        return h.get("r") if h.get("status") in done else None

    def keep(h: Dict[str, Any]) -> bool:
        v = lr(h)
        res = f.get("res") or "all"
        near = 0.05 if f.get("src") == "r20" else 0      # the routine table counts a close at entry as no win (R2_BE on the page)
        return ((f.get("score") or "all") == "all" or (h.get("interest") or 0) >= min_i) \
            and ((f.get("dir") or "all") == "all" or h.get("dir") == f.get("dir")) \
            and (not f.get("coin") or h.get("coin") == f.get("coin")) \
            and (res == "all" or (res == "run" and v is None) or (res == "win" and v is not None and v > near) or (res == "loss" and v is not None and v <= near))

    rows = [h for h in H if keep(h)]
    if f.get("batch"):      # the batch download: only coins that came with others from the same scan, scan by scan
        rows = sorted((h for h in H if (h.get("bn") or 0) >= PAPER_BATCH_MIN), key=lambda h: (-(h.get("t0") or 0), str(h.get("coin"))))
        if not rows:
            return {"saved": False, "error": "No scan has picked up two or more coins yet."}
    iso = lambda ms: datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if ms else ""  # noqa: E731
    mk = sorted({k for h in rows for k in (h.get("m") or {})})
    rk = sorted({k for h in rows for k in (h.get("mr") or {})})
    head = ["coin", "direction", "direction_from", "scan_time", "interest_score", "tier", "environment", "held_back_by", "entry", "stop", "target",
            "filled_at", "ladder_closed_as", "ladder_r", "ladder_usd", "ladder_closed_at", "ladder_stop", "ladder_level", "fixed_closed_as", "fixed_r",
            "fixed_usd", "fixed_closed_at", "best_r", "worst_r", "from_past_scan", "batch_size", "batch_finished", "batch_in_profit",
            "batch_most_in_profit_at_once", "batch_peak_hours_after_scan"] + ["m_" + k for k in mk] + ["market_" + k for k in rk]
    folder = Path.home() / "Downloads"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"ataria-watchlist{'-batches' if f.get('batch') else ''}-{datetime.now().strftime('%Y-%m-%d_%H%M')}.csv"
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(head)
            for h in rows:
                w.writerow(["" if v is None else v for v in [
                    h.get("coin"), h.get("dir"), h.get("dir_from") or "screener", h.get("at"), h.get("interest"), h.get("tier"), h.get("env"),
                    h.get("blocked"), h.get("entry"), h.get("stop"), h.get("target"), iso(h.get("fill")), h.get("ls"), h.get("lr"), h.get("lusd"),
                    iso(h.get("lexit")), h.get("lstop"), h.get("llevel"), h.get("status"), h.get("r"), h.get("usd"), iso(h.get("exit")), h.get("mfe"),
                    None if h.get("mae") is None else -abs(h["mae"]), "yes" if h.get("past") else "no",
                    h.get("bn") or 1, h.get("bdone"), h.get("bwin"), h.get("bpk"), h.get("bpkh")]
                    + [(h.get("m") or {}).get(k) for k in mk] + [(h.get("mr") or {}).get(k) for k in rk]])
    except Exception as ex:  # noqa: BLE001
        return {"saved": False, "error": f"Could not write the file: {str(ex)[:160]}"}
    return {"saved": True, "path": str(path), "file": path.name, "folder": "Downloads", "rows": len(rows)}


def learning_report(days: Optional[int]) -> Dict[str, Any]:
    j = _journal_any()
    ents = list((j.get("entries") or {}).values())
    since_ms = int((datetime.now().timestamp() - days * 86400) * 1000) if days else 0
    out: Dict[str, Any] = {"period": f"last {days} days" if days else "all recorded history"}
    addr = _cfg_get("apis.cryptoexchanges.hyperliquid.wallet_address")
    trades: List[Dict[str, Any]] = []
    open_now: List[Dict[str, Any]] = []
    if addr:
        h = fetch_trade_history(addr, days)
        if h.get("ok"):
            trades = [t for t in h["trades"] if (t.get("open") or 0) >= since_ms]
            open_now = list(h.get("open") or [])
        else:
            out["trades_error"] = h.get("error")
    else:
        out["trades_error"] = "No Hyperliquid wallet address in this machine's Ainara config."
    out["all_trades"] = _trade_rows(trades)
    out["by_side"] = {s: _trade_rows([t for t in trades if t.get("side") == s]) for s in ("LONG", "SHORT")}
    coins: Dict[str, List[Dict[str, Any]]] = {}
    for t in trades:
        coins.setdefault(str(t.get("coin")).upper(), []).append(t)
    by_coin = sorted(((k, _trade_rows(v)) for k, v in coins.items()), key=lambda kv: -kv[1]["trades"])
    out["by_coin"] = {k: v for k, v in by_coin[:10]}
    # link AI decisions that placed an order to the trade that followed (same coin and side, opened within 48 h)
    def _ts(s: Optional[str]) -> float:
        try:
            return datetime.fromisoformat(str(s)).timestamp()
        except Exception:
            return 0.0
    if days:
        ents = [e for e in ents if _ts(e.get("decided_at")) * 1000 >= since_ms]
    linked = link_ai_trades(trades, ents)
    # per-decision outcome for the Learning tab: closed trades (with R multiple) and trades still open
    links: Dict[str, Any] = {}
    for e, t in linked:
        pl = e.get("planned") or {}
        risk_usd = (e.get("account_equity") or 0) * (pl.get("risk_pct") or 0) / 100.0
        net = t.get("net") or 0
        links[e["key"]] = {"status": "closed", "outcome": t.get("outcome"), "net_usd": round(net, 2),
                           "net_pct_equity": None if t.get("net_pct_equity") is None else round(t["net_pct_equity"], 2),
                           "r_multiple": round(net / risk_usd, 2) if risk_usd > 0 else None,
                           "hours": None if t.get("hours") is None else round(t["hours"], 1),
                           "opened": _ms_iso(t.get("open")), "closed": _ms_iso(t.get("close")), "entry_px": t.get("entry_px")}
    used = {e["key"] for e, _t in linked}
    for e, t in link_ai_trades(open_now, [e for e in ents if e.get("key") not in used]):
        links[e["key"]] = {"status": "open", "opened": _ms_iso(t.get("open")), "entry_px": t.get("entry_px")}
    out["links"] = links
    out["ai_decisions"] = {"total": len(ents), "orders_placed": sum(1 for e in ents if e.get("entered")),
                           "passed": sum(1 for e in ents if not e.get("entered")),
                           "orders_that_filled": len(linked)}
    tiers: Dict[str, List[Dict[str, Any]]] = {}
    buckets: Dict[str, List[Dict[str, Any]]] = {}
    for e, t in linked:
        tiers.setdefault(e.get("tier") or "unknown", []).append(t)
        s = e.get("score")
        b = "unknown" if s is None else ("12-13" if s >= 12 else "11" if s >= 11 else "10" if s >= 10 else "under 10")
        buckets.setdefault(b, []).append(t)
    out["ai_trades_by_tier"] = {k: _trade_rows(v) for k, v in tiers.items()}
    out["ai_trades_by_score"] = {k: _trade_rows(v) for k, v in sorted(buckets.items())}
    out["ai_trades_detail"] = [{"coin": e.get("coin", "").upper(), "direction": e.get("direction"), "decided": e.get("decided_at"),
                                "score": e.get("score_txt"), "tier": e.get("tier"), "planned_rr": (e.get("planned") or {}).get("rr"),
                                "net_usd": round(t.get("net") or 0, 2), "outcome": t.get("outcome")} for e, t in linked[-10:]]
    out["manual_or_unlinked_trades"] = len(trades) - len(linked)
    # results between settings changes
    hist = j.get("settings_history") or []
    periods = []
    for i, hrec in enumerate(hist):
        a = _ts(hrec.get("at")) * 1000
        b = _ts(hist[i + 1].get("at")) * 1000 if i + 1 < len(hist) else float("inf")
        tr = [t for t in trades if a <= (t.get("open") or 0) < b]
        if not tr and i + 1 < len(hist):
            continue
        periods.append({"from": hrec.get("at"), "changes": [f"{c.get('name')}: {c.get('from')} -> {c.get('to')}" for c in hrec.get("changes") or []][:8],
                        "results": _trade_rows(tr)})
    out["by_settings_period"] = periods[-6:]
    n = out["all_trades"]["trades"]
    out["confidence"] = ("too few trades to draw conclusions yet (under 10); treat this as a log, not a lesson" if n < 10 else
                         "early signs only (10-30 trades); patterns may be luck" if n < 30 else
                         "enough trades for rough patterns, still not proof")
    out["note"] = ("The journal started recording on " + str(min((e.get("decided_at") or "" for e in ents), default="") or "?")[:10] +
                   "; trades before that have no AI context. Not financial advice.")
    return out


def learning_data(limit: int = 60) -> Dict[str, Any]:
    """Everything the lab's Learning tab shows: the scorecards, each AI decision with its context and (when there is
    one) the trade that followed, and the settings-change log. Read-only; texts are capped to keep it small."""
    rep = learning_report(None)
    j = _journal_any()
    ents = sorted((j.get("entries") or {}).values(), key=lambda e: e.get("decided_at") or "", reverse=True)
    links = rep.pop("links", {}) or {}
    sh = _load_shadow()
    tlog = _trade_log()
    cards = []
    for e in ents[:limit]:
        news = {k: _cap(v, 1800) for k, v in (e.get("news") or {}).items() if v}
        cards.append({
            "key": e.get("key"), "decided_at": e.get("decided_at"), "coin": (e.get("coin") or "").upper(),
            "direction": e.get("direction"), "timing": e.get("timing"), "entered": bool(e.get("entered")),
            "below_threshold": bool(e.get("below_threshold")), "score": e.get("score"), "score_txt": e.get("score_txt"),
            "threshold": e.get("threshold"), "tier": e.get("tier"), "planned": e.get("planned") or {},
            "regime": e.get("signal_regime"), "sentiment": e.get("sentiment"),
            "market": {k: (e.get("market") or {}).get(k) for k in ("environment", "env_reason", "macro_chop", "drive_pct")},
            "equity": e.get("account_equity"),
            "screener_text": _cap(e.get("screener_text"), 1800), "analyst_text": _cap(e.get("analyst_text"), 2600),
            "news": news or None, "result": links.get(e.get("key")), "shadow": sh.get(e.get("key")),
            "order": _order_outcome(e, tlog),
        })
    settings = [{"at": h.get("at"), "changes": [{"name": c.get("name"), "from": c.get("from"), "to": c.get("to")}
                                                 for c in (h.get("changes") or [])][:12]}
                for h in (j.get("settings_history") or [])][-12:]
    def _sum(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        st = [(c["shadow"] or {}) for c in rows if c.get("shadow")]
        cnt = {k: sum(1 for x in st if x.get("status") == k) for k in ("tp", "sl", "unfilled", "open", "waiting", "expired")}
        res = [x for x in st if x.get("status") in ("tp", "sl", "expired")]
        return {"decisions": len(rows), "checked": len(st), "counts": cnt, "resolved": len(res),
                "avg_r": round(sum(x.get("r") or 0 for x in res) / len(res), 2) if res else None,
                "hit_target_pct": round(cnt["tp"] / (cnt["tp"] + cnt["sl"]) * 100, 0) if cnt["tp"] + cnt["sl"] else None}
    shadow = {"passed": _sum([c for c in cards if not c["entered"]]), "entered": _sum([c for c in cards if c["entered"]]),
              "horizon_h": SHADOW_HORIZON_H, "fill_h": SHADOW_FILL_H}
    meant = [c for c in cards if c["entered"]] if _trade_log_path().exists() else []
    orders = {"fix": _trade_log_fix_day(tlog), "log_rows": len(tlog), "meant_to_enter": len(meant),
              "filled": sum(1 for c in meant if (c.get("order") or {}).get("state") == "filled"),
              "rejected": sum(1 for c in meant if (c.get("order") or {}).get("state") == "rejected"),
              "unrecorded": sum(1 for c in meant if (c.get("order") or {}).get("state") == "unrecorded"),
              "no_order": sum(1 for c in meant if (c.get("order") or {}).get("state") == "none"),
              "why": [{"coin": c["coin"], "at": c.get("decided_at"), "why": (c.get("order") or {}).get("why")}
                      for c in meant if (c.get("order") or {}).get("state") == "rejected"][:8]}
    return {"report": rep, "decisions": cards, "total_decisions": len(ents), "settings": settings, "shadow": shadow,
            "orders": orders,
            "since": min((e.get("decided_at") or "" for e in ents), default=None) or None}


def auto_trader_now(st: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Short 'what the auto-trader is doing' block, added to other answers so chat always has it."""
    try:
        b = trading_brief(st)
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)[:160]}
    return {"last_scan": b.get("last_scan"), "verdict": b.get("verdict"), "watch_list": b.get("watch_list"),
            "closest_coins": [{"coin": c["coin"], "tier": c["tier"], "missing": c["missing"]} for c in (b.get("closest_coins") or [])[:3]],
            "open_positions": len(b.get("open_positions") or []), "pending_entries": len(b.get("pending_entries") or []),
            "scheduler": (b.get("health") or {}).get("scheduler"),
            "tip": "For why it isn't trading use trading_status or scan_report; for one coin use coin_report."}


class CryptoTradinglab(Skill):
    """**Trading lab**: opens the user's trading lab to tune and check their Ataria auto-trading wizard settings, and shows their past Hyperliquid trades, win rate and P&L"""

    matcher_info = (
        "The user's TRADING LAB. Use when the user asks to open or show the trading lab or lab; to review, check, "
        "explain or tune their auto-trading settings or risk settings; asks whether their settings are good, safe "
        "or risky; asks what happens if they increase or decrease a setting (risk per trade, leverage, max open "
        "positions, margin per position, circuit breaker, reward to risk, stop distance) and whether they should "
        "change it; or asks how their past Hyperliquid trades went, their win rate, success rate, profit and loss "
        "or trade history; or asks whether the stop-loss guardian or auto-trading is running or scheduled; or asks how the "
        "market is doing, whether anything is close to trading or what is stopping trades, about an open trade, or why the "
        "AI took or skipped a trade; or asks why it isn't trading, what the last scan found or why a scan failed; asks "
        "about one coin (how is SOL looking, has it traded NEAR); asks what the trade history teaches (what have we "
        "learned, what works, which setups win); or asks what anything in the lab means (heat map, mood gauge, live now, "
        "actionable, breakout, choppiness, stop-hostile, guardian ladder, R multiple, circuit breaker). "
        "or asks how the lab's Watchlist of pretend positions is doing (would the coins the AI skipped have made money, "
        "what do the winners have in common, how would a coin have done). "
        "Not the Ataria trading workbook itself and not for placing orders.\n\n"
        "Keywords: trading lab, lab, open the lab, auto trading settings, risk settings, what if, risk per trade, "
        "leverage, should I change, win rate, success rate, trade history, past trades, hyperliquid pnl, pie chart, "
        "guardian running, stop loss guardian status, is auto trading on, scheduler status, market mood, how is the market, "
        "is anything close to trading, what is stopping trades, why did it take the trade, why did ainara buy, why short, "
        "open trade, how is my trade doing, when does the stop move, watch list, is the mini pc ok, sentinel status, "
        "why isn't it trading, why no trades, last scan, scan failed, how is sol looking, coin report, what have we learned, "
        "learning, what works, explain the heat map, what does choppiness mean, what is actionable, what does live now mean, "
        "how is the watchlist doing, pretend positions, skipped coins, what do the winners have in common, would it have made money, "
        "batches, coins in profit together, what did the batch share"
    )

    def __init__(self):
        super().__init__()
        self.logger = logging.getLogger(__name__)

    async def run(
        self,
        action: Annotated[
            Literal["review", "what_if", "explain", "history", "lab_data", "history_data", "learning_data", "watch_data", "system_status",
                    "trading_status", "trade_explain", "scan_report", "coin_report", "learning_report", "watchlist_report", "watchlist_export", "lab_guide",
                    "panel_run_guardian", "panel_stop_ai"],
            "'review' checks the current auto-trading settings and opens the trading lab; 'what_if' tests proposed "
            "setting changes and says if they're advisable; 'explain' describes one setting; 'history' summarises "
            "past Hyperliquid trades (win rate, P&L) and opens the Trade history tab; 'lab_data'/'history_data' "
            "feed the lab card; 'system_status' says whether the scheduler service, the stop-loss guardian "
            "schedule and auto-trading are running on this machine; 'trading_status' answers how the market and the "
            "auto-trader are doing right now (market mood, whether anything can trade and what is missing, closest coins, "
            "watch list, open trades and what the guardian does next, health of the trading machine); 'trade_explain' says "
            "why the AI took or passed a trade (score, setup, planned stop, its reasoning) -- give coin; "
            "'scan_report' = the last scan in detail (ok or failed and why, every candidate and the checks it fails, AI "
            "decisions, watch list, next scan, last 24 h of scans) -- use for 'why isn't it trading', 'what did the last scan "
            "find', 'why did the scan fail'; 'coin_report' = everything about one coin (latest checks, watch history, recent "
            "scans, AI decisions, the user's trades and P&L in it, open position) -- give coin; 'learning_report' = what the "
            "trade history teaches (win rate by side, coin, AI tier and score, results between settings changes) -- optional "
            "days; 'watchlist_report' = how the lab's pretend positions did (coins the screener analysed but the AI skipped, "
            "entered by a fixed rule and managed with the guardian ladder): totals, by coin and side, best and worst, what is "
            "running, and what the winners had in common across the screener's measurements -- optional coin, days, and "
            "topic 'long', 'short' or '10+' to narrow it; use for 'how is the watchlist doing', 'would the skipped coins have "
            "made money', 'what do the winners have in common', 'how would HYPE have done', 'which coins were in profit "
            "together', 'what did the coins from one scan share' (batches), 'what settings should I change', 'should I keep interest 10' (suggested settings); "
            "'lab_guide' = explains any part of the lab or a term (pulse, mood, live now, tiers, breakout, choppiness, "
            "stop-hostile, heat map, watch list, AI score, guardian ladder, R multiple, circuit breaker, failed scans, viewer, "
            "suggested settings and what Keep/Worth testing/Too early mean, why coins don't reach the AI and which gate "
            "stopped them, the risk lab's sliders, the settings tab and the change history) -- give topic, or omit it for "
            "the list; use this whenever someone is unsure what a card or a term in the lab means; "
            "'watchlist_export' saves the watchlist's full table as a CSV file in this computer's Downloads folder and "
            "says where -- use for 'export / download the watchlist data'; "
            "'panel_run_guardian'/'panel_stop_ai' are lab "
            "buttons only: never call them from chat",
        ] = "review",
        changes: Annotated[
            Optional[str],
            "For what_if: settings to try, e.g. 'max_leverage=3, max_positions=4' or "
            "'risk_limits.max_position_risk_pct=2'",
        ] = None,
        parameter: Annotated[Optional[str], "For explain: the setting, e.g. 'max_leverage' or 'circuit_breaker_pct'"] = None,
        coin: Annotated[Optional[str], "For trade_explain / coin_report: the coin, e.g. 'NEAR' (trade_explain: omit for the latest decision)"] = None,
        topic: Annotated[Optional[str], "For lab_guide: what to explain, e.g. 'heat map', 'choppiness', 'live now' (omit for the list)"] = None,
        days: Annotated[Optional[int], "For history / learning_report: only the last N days (omit for all)"] = None,
        include_live_data: Annotated[bool, "Read the Hyperliquid account (read-only)"] = True,
        open_report: Annotated[bool, "Deprecated, ignored: the lab only shows in its panel", "hidden"] = False,
        confirm: Annotated[Optional[str], "Set only by the lab's own buttons", "hidden"] = None,
    ) -> Dict[str, Any]:
        """Executes the trading lab"""
        try:
            if action in ("panel_run_guardian", "panel_stop_ai"):
                if confirm != "lab-panel":
                    return {"success": False, "error": "This action is only available from the trading lab's buttons."}
                fn = panel_run_guardian if action == "panel_run_guardian" else panel_stop_ai
                return await asyncio.to_thread(fn)

            if action == "trading_status":
                return {"success": True, "result": await asyncio.to_thread(trading_brief)}

            if action == "trade_explain":
                return {"success": True, "result": await asyncio.to_thread(trade_explain, coin)}

            if action == "scan_report":
                return {"success": True, "result": await asyncio.to_thread(scan_report)}
            if action == "coin_report":
                return {"success": True, "result": await asyncio.to_thread(coin_report, coin)}
            if action == "learning_report":
                rep = await asyncio.to_thread(learning_report, days)
                rep.pop("links", None)  # per-decision links are for the Learning tab only
                return {"success": True, "result": rep}
            if action == "learning_data":  # the lab's Learning tab (not for chat)
                def _learning() -> Dict[str, Any]:
                    m = _mirror_json("learning.json", 120)
                    if m and isinstance(m.get("data"), dict):   # viewer: the trading machine's journal
                        return m["data"]
                    try:  # follow unsettled decisions through later prices (throttled; the snapshot job does this on the trading machine)
                        update_shadow(max_calls=4)
                    except Exception:  # noqa: BLE001
                        pass
                    return learning_data()
                return {"success": True, "result": await asyncio.to_thread(_learning)}
            if action == "watch_data":  # the lab's Watchlist tab (not for chat)
                def _watch() -> Dict[str, Any]:
                    m = _mirror_json("watch.json", 120)
                    if m and isinstance(m.get("data"), dict):   # viewer: the trading machine's watchlist
                        return m["data"]
                    try:  # on a machine without the snapshot job, bring the positions up to date first (a few public calls)
                        paper_update(max_calls=10)
                    except Exception:  # noqa: BLE001
                        pass
                    return paper_data()
                return {"success": True, "result": await asyncio.to_thread(_watch)}
            if action == "watchlist_report":
                def _wl() -> Dict[str, Any]:
                    m = _mirror_json("watch.json", 120)
                    d = m["data"] if m and isinstance(m.get("data"), dict) else paper_data()
                    return watchlist_report(d, coin, days, topic)
                return {"success": True, "result": await asyncio.to_thread(_wl)}
            if action == "watchlist_export":
                def _wx() -> Dict[str, Any]:
                    m = _mirror_json("watch.json", 120)
                    d = m["data"] if m and isinstance(m.get("data"), dict) else paper_data()
                    return watchlist_export(d, topic)
                r = await asyncio.to_thread(_wx)
                return {"success": bool(r.get("saved")), "result": r, "error": r.get("error")}
            if action == "lab_guide":
                return {"success": True, "result": lab_guide(topic or parameter)}

            if action == "system_status":
                st = await asyncio.to_thread(system_status)
                return {"success": True, "result": {"status": st}}

            if action == "lab_data":
                m = await asyncio.to_thread(_mirror_json, "lab.json", 300)
                if m and isinstance(m.get("lab"), dict):   # viewer: the trading machine's settings and plan
                    return {"success": True, "result": {"lab": m["lab"]}}
                lab = await asyncio.to_thread(build_lab_data, include_live_data)
                return {"success": True, "result": {"lab": lab}}

            addr = _cfg_get("apis.cryptoexchanges.hyperliquid.wallet_address")
            if action == "history_data":
                m = await asyncio.to_thread(_mirror_json, "history.json", 300)
                if m and isinstance(m.get("history"), dict):   # viewer: the trading machine's history and Ataria's own results
                    return {"success": True, "result": {"history": m["history"], "ataria": m.get("ataria") or {}}}
                h = await asyncio.to_thread(fetch_trade_history, addr, None)
                if not h.get("ok"):
                    return {"success": False, "error": h.get("error")}
                try:
                    ataria = await asyncio.to_thread(ataria_results, h)
                except Exception as e:  # noqa: BLE001
                    ataria = {"error": str(e)[:160]}
                return {"success": True, "result": {"history": h, "ataria": ataria}}

            V, _ = resolve_wizard()

            if action == "explain":
                mapped, _u = map_changes({parameter or "": 0})
                pid = next(iter(mapped), None)
                if not pid:
                    return {"success": False, "error": "Unknown setting. Choose one of: " + ", ".join(p["key"] for p in WIZARD_PARAMS)}
                p = PARAM_BY_ID[pid]
                return {"success": True, "result": {
                    "setting": p["title"], "where": p.get("where"), "current_value": V[pid],
                    "suggested_range": f"{_fmt(p['lo'])} to {_fmt(p['hi'])} {p['unit']}",
                    "meaning": p["meaning"], "if_raised": p["raise"], "if_lowered": p["lower"]}}

            if action == "history":
                h = await asyncio.to_thread(fetch_trade_history, addr, days)
                if not h.get("ok"):
                    return {"success": False, "error": h.get("error")}
                out = history_summary(h, V)
                out["period"] = f"last {days} days" if days else "all available history"
                out["view"] = "history"
                return {"success": True, "result": out}

            live = await asyncio.to_thread(fetch_hyperliquid, addr) if include_live_data else {}
            if action == "what_if":
                ch, unknown = map_changes(parse_changes(changes))
                if not ch:
                    return {"success": False, "error": "what_if needs 'changes', e.g. 'max_leverage=3'"}
                res = what_if(V, ch, live)
                if unknown:
                    res["ignored"] = unknown
                res["note"] = "Wizard settings are changed by the user in the Setup Wizard; this was a what-if only."
                return {"success": True, "result": res}

            a = analyze_wizard(V, live)
            result = {
                "grade": a["grade"], "score": a["score"], "serious_issues": a["crit"], "warnings": a["warn"],
                "key_findings": [f"[{x['sev'].upper()}] {x['title']}: {x['detail']}" for x in a["findings"] if x["sev"] in ("critical", "warning")][:8],
                "metrics": {k: round(v, 2) if isinstance(v, float) else v for k, v in a["metrics"].items()},
                "settings": {PARAM_BY_ID[k]["title"]: v for k, v in V.items() if k != "atr_pct"},
                "view": "lab",
                "ainara_recommends": (lambda R: {"summary": R["summary"], "changes": [
                    {"setting": r["setting"], "where": r["where"], "from": r["from"], "to": r["to"], "why": r["why"],
                     "what_it_does_to_trading": r["effect"]} for r in R["recommendations"]],
                    "score_before": R["before"]["score"], "score_after": R["after"]["score"]})(recommend(V, live)),
                "how_to_talk_about_it": ("The lab card is open for the user to move settings. Explain plainly, lead with "
                                         "serious issues, then present 'ainara_recommends' as 'Ainara recommends' with the reason and "
                                         "what each change does to their trading. Not financial advice -- the user decides and "
                                         "applies changes in the Setup Wizard."),
            }
            result["auto_trader_now"] = await asyncio.to_thread(auto_trader_now)
            if live.get("account_ok"):
                result["live_account"] = {"equity": round(live["equity"], 2), "open_positions": len(live["positions"]),
                                          "open_risk_pct": round(live["open_risk_pct"], 2), "unprotected": live["unprotected"]}
            return {"success": True, "result": result}
        except Exception as e:
            self.logger.error(f"{self.name} failed: {e}", exc_info=True)
            return {"success": False, "error": str(e)}


def _main(argv: List[str]) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Check Ataria auto-trading wizard settings and write the trading lab HTML.")
    ap.add_argument("--changes", help="What-if, e.g. 'max_leverage=3, max_positions=4'")
    ap.add_argument("--no-live", action="store_true", help="Skip Hyperliquid data")
    ap.add_argument("--out", help="Output HTML path")
    ap.add_argument("--status", action="store_true", help="Print scheduler / guardian / auto-trading status and exit")
    a = ap.parse_args(argv)
    if a.status:
        print(json.dumps(system_status(), indent=2, default=str))
        return 0
    V, _ = resolve_wizard()
    live = {} if a.no_live else fetch_hyperliquid(_cfg_get("apis.cryptoexchanges.hyperliquid.wallet_address"))
    if a.changes:
        ch, unknown = map_changes(parse_changes(a.changes))
        print(json.dumps({**what_if(V, ch, live), "ignored": unknown}, indent=2, default=str))
        return 0
    s = analyze_wizard(V, live)
    lab = build_lab_data(not a.no_live, not a.no_live)
    out = write_lab(lab, Path(a.out) if a.out else None)
    print(json.dumps({"grade": s["grade"], "metrics": s["metrics"],
                      "findings": [x["title"] for x in s["findings"]],
                      "history": history_summary(lab.get("history") or {"ok": False, "error": "skipped"}, V),
                      "lab": str(out)}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))

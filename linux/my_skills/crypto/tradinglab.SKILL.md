---
name: "crypto_tradinglab"
version: "2.4"
description: "Trading lab: the Ataria auto-trader's dashboard -- settings check, why it is or isn't trading, last scan and failures, any coin, open trades, lessons from past trades, and what everything in the lab means"
category: "crypto"
---

# Crypto Trading Lab

## Description

Reads the user's live Ataria wizard settings that decide how much auto-trading can risk
(max risk per trade, max leverage, max margin per position, max open positions, circuit
breaker, min reward:risk, frenzy threshold, choppiness and regime thresholds, trend/range
stop distances), scores them, and opens the Trading Lab card where every slider move is
re-checked instantly with a verdict ("Good change", "More conservative", "Riskier",
"Risky -- this breaks something"). Also rebuilds the user's Hyperliquid fills into trades
for win rate, outcome pie chart, cumulative P&L and per-coin results, compared with the
settings.

Key model: Ataria's AI picks each trade's size up to the max risk cap, so the lab assumes
the worst case allowed. Risk per trade is limited by the margin cap on tight stops; the
number of positions open at once is the smaller of the position limit and what fits in
margin; "worst day" = all of them stopping out together, compared with the circuit breaker
(which, once tripped, stops new trades and closes every trade whose stop isn't past entry).

Read-only: never places, edits or cancels orders and never writes the config. Wizard
settings are changed by the user in the Setup Wizard. Hyperliquid is read through the
public info API using only the wallet address.

## Status bar (system_status)

The top of the card is a `systemctl status`-style block, refreshed every 60 s, read from the machine
Orakle runs on (meant for the 24/7 mini PC): whether `ainara-scheduler.service` is running (/proc,
systemd user unit + enabled link), the stop-loss guardian plan's schedule (scheduler.yaml cron, next
run via APScheduler like scripts/scheduler.py), its last run from the Bureau forensic reports (ok or
failed, runs in the last 24 h, guardian summary, equity, circuit breaker), whether any trading plan
(agent steps / entry analyst) is scheduled -- i.e. whether Ainara is scanning coins and opening trades
by herself -- and warnings (Polaris open next to the service, Bureau down, scheduler.yaml edited after
the service started, breaker tripped). Local files and 127.0.0.1 only; no exchange calls.

It also reads the trading plan's reports: the last scan (environment, coins passing filters, whether the AI
ran), the current watch list (workbook) and the shortlisted candidates, and the entry analyst's last decisions
(coin, direction, score, entered or not, R:R). Each report is parsed once into
`get_data_dir()/trading_lab/run_log.json`, which feeds the **watch history** under 1:history: per coin, how many
scans it was watched or shortlisted, directions, longest watch streak, orders placed, first and last seen.

## Viewer machines (lab_share)

A machine without the scheduler installed is a **viewer**. If `lab_share.yaml` in the Ainara config folder sets
`sentinel_url` (the trading machine's lab-share address), `system_status`, `trading_status` and `trade_explain`
answer from that machine's read-only snapshot (refreshed every 2 minutes), while prices and the account's open
trades are still read live from Hyperliquid. The card shows "mirroring" and hides its action buttons.

## Card (Trading Lab)

`my_skills/_components/CryptoTradinglab/index.html` (auto-associated by name). Tabs:
**0:lab**, **1:history**, **2:settings**. The skill never opens a browser; the card is the only UI (a standalone HTML copy can still be written with the CLI `--out`) (scored settings with sources, live account,
all ~200 other Ataria settings listed unscored). The card calls back via
`http://localhost:8100/run/user_crypto_tradinglab` (`lab_data`, `history_data`, `system_status`).

The card's JS `evaluate()` mirrors `analyze_wizard()` in tradinglab.py -- change both together.

## How to answer (for Ainara)

- The user runs Ataria auto-trading 24/7 on a trading machine (the mini PC). The plan scans every 4 hours and places
  trades by itself; the stop-loss guardian runs every 15 minutes. Don't ask whether it is meant to trade
  automatically -- read the status instead.
- "Why isn't it trading?" / "what did the last scan find?" / "why did the scan fail?" -> `scan_report` (or
  `trading_status` for the short version). The settings score from `review` says nothing about why trades aren't
  happening; `review` results include `auto_trader_now` for that.
- "How is SOL looking?" / "has it traded NEAR?" -> `coin_report` with `coin`.
- "What have we learned?" / "what works?" / "do higher scores win more?" -> `learning_report` (optional `days`).
  Respect its `confidence` field: with few trades, say it's too early for lessons.
- "What does X mean?" for anything in the lab (heat map, mood gauge, live now, actionable, breakout, choppiness,
  stop-hostile, watch list, AI score, guardian ladder, R multiple, circuit breaker, failed scan, viewer) -> `lab_guide`
  with `topic`. Use its text rather than guessing.
- Lead with the answer in plain words, then the reason. Name the checks a coin failed ("no fresh breakout") instead of
  internal field names. Not financial advice; the lab never places orders.

## Trigger Conditions

Use when the user asks to open or show the trading lab or lab; to review, check, explain or tune their auto-trading or risk settings; asks whether their settings are good, safe or risky; asks what happens if they increase or decrease a setting (risk per trade, leverage, max open positions, margin per position, circuit breaker, reward to risk, stop distance) and whether they should change it; or asks how their past Hyperliquid trades went, their win rate, success rate, profit and loss or trade history; or asks whether the stop-loss guardian or auto-trading is running or scheduled; or asks why it isn't trading, what the last scan found or why a scan failed; asks about one coin; asks what the trade history teaches; or asks what anything in the lab means. Not the Ataria trading workbook/watchlist and not for placing orders.

## Parameters

| Name | Type | Required | Default | Description |
|------|------|----------|---------|-------------|
| action | Literal['review', 'what_if', 'explain', 'history', 'lab_data', 'history_data', 'system_status', 'trading_status', 'trade_explain', 'scan_report', 'coin_report', 'learning_report', 'lab_guide'] | no | review | review = check settings + open the lab (includes `auto_trader_now`); what_if = test changes; explain = one setting; history = past trades summary; system_status = scheduler / guardian / auto-trading status; trading_status = how the market and the auto-trader are doing now (mood, verdict, last scan ok/failed and why, what's missing, closest coins, watch list, open trades and the guardian's next step, machine health); trade_explain = why the AI took or skipped a trade; scan_report = the last scan in detail plus the last 24 h of scans; coin_report = one coin: latest checks, watch history, recent scans, AI decisions, the user's trades in it; learning_report = win rate by side / coin / AI tier / score and between settings changes; lab_guide = explains a part of the lab or a term |
| coin | str | no | None | For trade_explain and coin_report, e.g. `NEAR` |
| topic | str | no | None | For lab_guide, e.g. `heat map`, `choppiness`, `live now` (omit for the list of topics) |
| changes | str | no | None | For what_if, e.g. `max_leverage=3, max_positions=4` or `risk_limits.max_position_risk_pct=2` |
| parameter | str | no | None | For explain, e.g. `max_leverage` or `circuit_breaker_pct` |
| days | int | no | None | For history and learning_report: last N days only |
| include_live_data | bool | no | True | Read the Hyperliquid account (read-only) |

## Returns

| Field | Type | Description |
|-------|------|-------------|
| success | boolean | Whether the operation succeeded |
| result | object | review: grade, serious_issues, warnings, key_findings, metrics, settings, live_account, view. what_if: verdict, reason, changes, metric_changes, new_issues, resolved_issues. history: win_rate_pct, net_usd, profit_factor, payoff_ratio, notes, view |
| error | string | Error message (present on failure) |

## Examples

```
# Input: "Open my trading lab"
# action: "review"
# Output: {"success": true, "result": {"grade": "Too risky as set", "key_findings": ["[CRITICAL] One bad market day could cost a large share of the account: About 21% ..."], "view": "lab"}}

# Input: "What if I drop to 4 positions and 2% risk per trade?"
# action: "what_if", changes: "max_positions=4, max_position_risk_pct=2"
# Output: {"success": true, "result": {"verdict": "Good change -- it fixes a problem", "metric_changes": {"Worst day, all stop out (%)": "21 -> 8"}}}

# Input: "How did my trades go this month? What's my win rate?"
# action: "history", days: 30

# Input: "Is my stop-loss guardian running? Is auto-trading on?"
# action: "system_status"
# Output: {"success": true, "result": {"status": {"service": {"running": true, ...}, "guardian": {"state": "good", "text": "every 20 min"}, "auto_trading": {"state": "off", ...}}}}

# Input: "How's the market? Is anything close to trading?"
# action: "trading_status"

# Input: "Why did it take the NEAR trade?"
# action: "trade_explain", coin: "NEAR"

# Input: "Why hasn't it been trading lately?"
# action: "scan_report"

# Input: "How's SOL looking?"
# action: "coin_report", coin: "SOL"

# Input: "What have we learned from my trades so far?"
# action: "learning_report"

# Input: "What does the heat map show?" / "What does choppiness mean?"
# action: "lab_guide", topic: "heat map"

# Input: "What does max leverage do?"
# action: "explain", parameter: "max_leverage"
```

## Standalone

```
python tradinglab.py [--changes "max_leverage=3"] [--no-live] [--out lab.html] [--status]
```

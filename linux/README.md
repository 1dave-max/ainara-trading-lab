# Trading Lab for Ainara + Ataria

A user skill for [Ainara](https://github.com/khromalabs/ainara) that checks the Ataria auto-trading
settings you set in the Setup Wizard, shows your Hyperliquid trade history, and gives you a live status
bar for the Sentinel scheduler, the stop-loss guardian and auto-trading.

**Read-only, with two buttons.** The lab never places, edits or cancels orders and never changes your settings.
The status bar has two buttons that each ask before acting: **run guardian now** (starts your stop-loss guardian
plan once) and **stop ai steps** (aborts a running plan; orders already on the exchange stay). They call Ainara's
Bureau on the same machine and can't be triggered from chat. It needs
no API key or secret: it reads your Hyperliquid **wallet address** from your own Ainara config and uses
Hyperliquid's public info API. Nothing in this package contains anyone's keys or account details.

Not financial advice. The lab measures how much your settings allow auto-trading to risk; it can't
predict the market.

---

## What you get

| Tab | What it answers |
|---|---|
| **Now** | Is everything running and safe? One sentence on what Ataria is doing, today's scans (AI scans, plus your own routine if you run one), the account, guardian, auto-trading and last scan, live trades with what each stop has locked in, market mood and the coins on the radar. |
| **Results › Your trades** | Your real closed trades, tagged by who placed them (AI, Routine or Manual), filtered by period, side and who placed them: net P&L with account value, cumulative P&L, recent trades, watch history, coin heat map, and orders Ataria's own checks rejected before they reached the exchange. |
| **Results › Skipped coins** | Pretend positions for every coin the screener analysed but the AI didn't trade, managed with your guardian ladder exactly as Ataria would: longs and shorts each under its own rule (longs 10+ with the ladder; shorts at any interest, skipping 24h pumps, on a fixed 2R target) and both together, running now (Protected / Break-even / At risk), order tickets, and the table of every position with the screener's measurements, filters for market mood and the coin's own 4-hour trend, grouping by scan and CSV download. The trade graph, results by what held coins back and what the winners had in common are folded underneath. |
| **Tune** | One page: your settings now, the tested settings your results back, recommended changes (with the risk check's notes and what is still measuring), and every setting in one searchable list with your change history. |
| **How it works** | The rules in plain words, with an animation of the guardian ladder. |

Beside the tabs: **refresh**, **theme** (dark, light, **Flight deck**, which adds the R tape of open positions, and **Premium**, a plain look with one row per open trade) and
**[$] presentation mode**, which shows every cash figure as a % of the account for screenshots, screen shares and videos.

A plain-words guide to every tab is in **`LAB_GUIDE.md`**, next to this file.

---

## What's new (15 Dec 2026)

- **Fixed-rule shorts on the live cards.** A short your routine placed on a fixed stop and 2R target (listed in
  `routine_fixed_shorts.json`) is marked *Fixed rule*, with no guardian rungs, on the live trades card and the Flight deck
  R tape. Every other position looks as before.
- **Skipped coins splits longs and shorts.** Each side has its own result, chart and rule: longs at interest 10+ with the
  guardian ladder; shorts at any interest, skipping coins up more than 20% in 24 hours, on a fixed 2R target with the ladder
  drawn alongside. A line underneath adds the two. Why: across 39 finished pretend shorts, a fixed 2R target made +33R against
  +13R with the ladder, and the 11+ shorts were all fades of fresh pumps (0R). Details in `LAB_GUIDE.md` and the changelog.

## What's new (13 Dec 2026)

- **Less on every page.** Now, Results and Tune were decluttered page by page: repeated numbers said once, long cards folded
  into one-line rows, and the detail kept one click away.
- **Tune is one page:** your settings now, the tested settings to keep, recommended changes, then every setting to search.
  The Risk lab sliders and the three sub-tabs are gone; the risk check's findings sit under Recommended changes.
- **AI decisions retired.** With few AI trades it had nothing to say yet, and its trades already show on Your trades. Orders
  Ataria's own checks rejected now sit at the foot of Your trades, under **Orders the exchange never saw**.
- **Who placed each trade.** Your trades tags every trade **AI**, **Routine** or **Manual**, with a Placed by filter. An order
  Ataria rejected can no longer claim a manual trade on the same coin. If you run a rule-based routine (a trading plan with no
  AI steps), its orders are matched from its own run reports and its runs show as ticks on Now's scan line.
- **Skipped coins:** running positions are one line each, marked Protected, Break-even or At risk; the table moved up, with
  filters for market mood and the coin's own 4-hour trend, a By scan view, 24-hour move beside interest, the screener's
  measurements behind **Show all measurements**, and "closed early" when the guardian closed a trade near its stop.
- **Presentation mode everywhere.** **[$]** now turns every cash figure on every page into a % of the account and hides the
  account value. Before, it covered Your trades only.
- **Flight deck,** a third theme: an instrument-panel look with the **R tape** of every open position, live and in the lab,
  between its stop and target, with the ladder's rungs.
- **Corrected: the lab stopped creating new pretend positions** once enough positions were open. Updating open positions
  used the whole exchange-call budget, so new scans were never read. New scans now have calls held back for them, and a
  busy scan is finished over the next few refreshes instead of being skipped.

### Previous version (28 Nov 2026)

- **Corrected: the lab said orders were placed when it only knew the AI decided to place them.** The flag is read from the
  AI's own report text, so an order rejected by a guardrail or left unfilled downstream still counted as entered. The lab
  cannot see the trading log, so it now says what it knows: "Decided to enter" rather than "Orders placed", and the panel is
  "Entered or passed".
- **The exact Ataria version is recorded against every scan**, alongside the existing before/after-0.4 bucket. Ataria 0.4.3
  restores Coinbase and Gemini to the market-data pool, which changes the data behind roughly 30 coins a scan including BTC
  and ETH -- so positions either side of that upgrade come from a materially different screener, and the lab can now tell
  them apart.
- **Ladder detail on running positions:** each one says whether it is **Protected** (the ladder's stop has passed entry, so
  the worst case is now a profit) or **At risk**, with the amount actually locked in. The trade graph labels each ladder rung
  with the percentage of the way to target that triggers it, and reports how far a running position has travelled each way.
- **Order tickets name the first rung:** the price at which the stop first lifts, and where it lifts to.
- **Interest is no longer called "score" anywhere.** Seven places in the Skipped coins and Results views labelled the
  screener's liquidity pre-filter as "score", which is Ataria's word for the agent's conviction out of 13. Two unrelated
  scales that both sit near 10.

### Previous version (27 Nov 2026)

- **Target distance:** a new Suggested settings row replaying every finished pretend position with the target moved from 2R down
  to 0.5R, using the furthest each one actually ran. Entry, stop and direction never change, so it isolates the target alone.
  Ataria's matching settings are `scoring.min_rr_feasibility` on the screener and `min_rr_good` in the trading plan.
- **The row will say "Mixed" rather than recommend a loss.** Where every target loses money, naming the least-bad one as "worth
  testing" would be misleading, so it says so in words instead.
- **Corrected: the Settings tab counted every setting as changed.** The full settings list reported all 211 Ataria settings as
  differing from their defaults. Ainara's resolver names the layer a value came from -- "wizard default", "documented default",
  "your config" -- and the page was testing for the bare word "default", which never appears. It now counts, highlights and
  filters correctly; on a stock install that is one setting, not 211.
- **Corrected: `score_threshold` is a gate, not a dial.** The AI's score is 10 for structure, 1 for market cap and 2 for a
  catalyst, and the structure weight is all-or-nothing -- so the threshold decides which kind of setup may enter, not how many. A
  new consistency check spells out what the current value demands, and flags a threshold low enough that a coin with no clean
  setup could enter.
- **A blank forward figure now explains itself.** A gate row with no "after the block" measurement used to read as a neutral
  result. It now says the move is only measurable where the screener called a direction, and that the busiest coins are measured
  first, so a blank is neither good nor bad.
- **Where two panels disagree, they say so.** The Risk lab can recommend fewer open positions while the replay shows more doing
  better. Both are right about different questions, and the recommendation now names the conflict instead of leaving a "Change"
  badge beside a chart that contradicts it.
- **A short note for first-time readers.** Now opens with three lines: the lab only watches, results are in R, and what each
  tab is for. Dismissed with one click and remembered per browser.
- **ATR is explained where it is used.** Gate rows report moves in ATR and nothing said what that meant; the panel now says one
  ATR is how far that coin typically travels in four hours.
- **The verdict badges have a key.** Keep, Worth testing, Mixed and Too early are spelled out under Suggested settings.
- **Explanatory text is held to about 78 characters a line** instead of running to 100+, which is where the eye loses its place.
- **Panels share one surface.** Card backgrounds and shadows are defined once per theme rather than hand-written per tab, which
  also fixes a hero panel on Results that cast a dark-theme shadow in light mode.

### Previous version (25 Nov 2026)

- **Why coins don't reach the AI:** a card at the foot of Suggested settings counting where coins stop, scan by scan — stop
  hostility, an unclear regime, range walls, overextension and the rest — with the Setup Wizard setting behind each one. Most
  coins never reach a trading decision, and this says which rule is doing the stopping.
- **And whether stopping them was right:** each gate reports how far price moved in the direction the screener called, in ATR,
  over the 24 and 48 hours after the block. A negative number means the gate refused coins that went the other way; a positive
  one means it may be costing trades. Counting blocks tells you where the constraint is; this tells you whether to touch it.
- **Waiting rows say what they are waiting for:** a row counting up to 30 now shows when its newest counted position arrived, and
  warns when nothing has been added for days. In a quiet market a counter can sit still for weeks, which used to read as progress.
- **Corrected: the interest cutoff is not the plan's score threshold.** The lab was taking the plan's `score_threshold` — the AI's
  conviction score out of 13 — and using it as a cutoff on the screener's interest score, a liquidity-and-activity rank that
  happens to sit near the same number. The two are now separate, and the row is labelled for what it measures.

### Earlier (17 Nov 2026)

- **Three tabs instead of six:** **Now** (is it running and safe), **Results** (your trades, skipped coins, AI decisions) and
  **Tune** (suggested settings, Risk lab, Settings). Less to scroll, nothing removed.
- **Suggested settings:** the lab replays the finished pretend positions at several values of each setting and only suggests a
  change that did better on both the older and the newer positions. It also lists anything the Risk lab or the plan checks flag.
- **Fairer pretend positions:** they run until their stop or target (14-day safety limit, no 72-hour close), are managed with
  everything your guardian does (ladder, 48-hour break-even, early close near the stop), and also run through the ladder starting
  at 30%, 40% and 50% so the lab can tell whether a later first step would help. Results show the ladder only, as Ataria trades.
- **Indicator filters:** one quiet row that watches seven screener readings tied to Ataria settings and speaks up only when one
  is backed by enough data.
- **Trade graph:** pick any position; the chosen indicator is drawn inside the price chart, with 12 h / 3 days / whole trade views.
- **Batches:** coins picked up by the same scan, which were in profit together, and what they shared.
- **Ataria 0.4 support:** reads the new stop-hostility margin and retest labels, the 0.4 guardian's rules, and the new plan
  template (max positions now come from the wizard).
- **Team guide:** `LAB_GUIDE.md` explains every tab in plain words.

### Earlier (16 Nov 2026)

- **Watchlist tab** (now Results › Skipped coins): pretend positions for the coins the AI skipped, with the guardian ladder as the main result and a running-now list,
  results by score band and by blocking check, and an AI-filter verdict ("is the AI's filter adding value?"). It is a record of
  what would have happened, never an order.
- **Pattern search:** the lab records every screener measurement (about 28) for each followed coin and shows what the winners had in
  common. A **held-back check** picks each pattern on the older positions and tests it on the newer ones; with so many measurements some
  look good by chance, so wait for about 100 finished positions before trusting one.
- **History table** of every position: sort, filter by score, side, result or coin, and download a CSV.
- **Chat:** ask Ainara *"how is the watchlist doing?"*, *"would the skipped coins have made money?"*, *"what do the winners have in common?"*,
  or *"export the watchlist data"* (saves a CSV in your Downloads folder).
- **Radar** turns slowly and can be dragged, so small coins are easy to tap.
- **Daily backup** of the watchlist history (`paper_backups`, last 14 days).

### Earlier

- **Overview** tab with the market mood on top, a live scan bar and the coin radar.
- **Mood graph** now shows how long the mood has been the same ("bearish for 1d 20h"), what each scan did (a dot per scan: trade
  placed, AI reviewed and passed, or nothing reached the AI), the strength of the market move, and how choppy it is. When the mood
  sits at its floor in a long sell-off, these still change.
- **Clearer live trade card:** "stop not moved yet" replaces "at risk", a one-line headline (open P&L, guardian OK), a warning
  when the data is more than 5 minutes old, and a refresh note that says how often the numbers really update.
- **Live trades** redrawn as a trade path with the guardian's steps and an R scale.
- **History** shows only Ataria's own trades.
- **Learning** tab: the AI's decisions with context, results, and a check of what the plans it passed on would have done. It
  fills in as time passes: with a few trades it is a log, and it says so.
- If a guardian or scan run fails because Ainara's skill server was restarting (usually an overloaded PC), the lab now says that
  in plain words instead of showing unrelated startup messages.
- After updating, **restart Ainara** (Polaris, or `systemctl --user restart ainara-scheduler`) so it loads the new skill.

**The Watchlist fills in over time.** It follows coins from your scans, so on a new install it starts empty and walks back through the scans Bureau still has (up to 14 days), a few per visit. On a machine that runs the lab-share snapshot below it updates every 2 minutes; otherwise it updates each time you open the lab. Suggested settings need about 30 finished positions before they suggest anything, and patterns about 100.

---

## Requirements

- **Ainara** (Polaris + Orakle + Bureau) installed from source, recent `dev012` or later.
- **Ataria** nexus app installed and licensed (0.4.2 tested; 0.3.x works too).
- In Ainara's config (`~/.config/ainara/ainara.yaml`): your Hyperliquid wallet address at
  `apis.cryptoexchanges.hyperliquid.wallet_address` (Ataria's setup asks for it).
- Python packages already used by Ainara (`pyyaml`). `apscheduler` is optional (better "next run" times).
- Linux was used for testing. The status bar's process checks read `/proc`, so they are Linux-only;
  everything else works anywhere Ainara runs.

---

## Install

Paths below assume Ainara lives in `~/ainara` and user skills in `~/ainara/ainara/my_skills`
(check `user_skills.directory` in your Ainara config if yours differs).

1. Copy the skill and its card:
   ```
   cp my_skills/crypto/tradinglab.py my_skills/crypto/tradinglab.SKILL.md ~/ainara/ainara/my_skills/crypto/
   mkdir -p ~/ainara/ainara/my_skills/_components/CryptoTradinglab
   cp my_skills/_components/CryptoTradinglab/index.html ~/ainara/ainara/my_skills/_components/CryptoTradinglab/
   ```
2. Restart Ainara (close and reopen Polaris, or `systemctl --user restart ainara-scheduler` if you use the
   service below) so Orakle loads the new skill.
3. Open it:
   - **In Polaris**: ask Ainara *"open my trading lab"*. The card opens in Ainara's panel.
   - **In a browser** (e.g. a headless machine running the scheduler service): open
     `file:///home/<you>/ainara/ainara/my_skills/_components/CryptoTradinglab/index.html`
     and bookmark it. The page talks to Orakle on `http://localhost:8100`, so Ainara (or the scheduler
     service) must be running on the same machine.

Quick check from a terminal:
```
~/ainara/venv/bin/python ~/ainara/ainara/my_skills/crypto/tradinglab.py --no-live      # settings check
~/ainara/venv/bin/python ~/ainara/ainara/my_skills/crypto/tradinglab.py --status       # scheduler/guardian status
```

> Some Ainara installs put the virtual environment in `~/ainara/.venv` rather than `~/ainara/venv`. If the
> commands in this README say "No such file or directory", add the dot. The helper scripts in `extras/`
> work this out for themselves.

Things you can ask Ainara: *"open my trading lab"*, *"what if I set max leverage to 3?"*,
*"what does the circuit breaker do?"*, *"how did my trades go this month?"*,
*"is the guardian running?"*.

---

## Optional: run Sentinel 24/7 (guardian + auto-trading)

The status bar is most useful on a machine that runs Ainara's scheduler around the clock.
`extras/` has the pieces used on a headless mini PC:

| File | What it is |
|---|---|
| `ainara-scheduler.service` | systemd **user** service that runs `scripts/scheduler.py` (Orakle + Bureau + scheduled plans) and restarts it if it stops. Install steps are in the file. |
| `guardian_only.yaml` | Bureau plan that runs only the stop-loss guardian. Copy to `~/.config/ainara/bureau/`. |
| `scheduler.example.yaml` | `plans:` block: guardian every 15 min, trading plan every 4 h (disabled until you've tested it). Merge into `~/.config/ainara/scheduler.yaml`. |
| `ainara_cmds.sh` | Short terminal commands (`ainara-status`, `ainara-lab`, `ainara-last`, `ainara-watch`, …). |

Not included (they belong to Ataria, get them from your Ataria install):
- the **guardian skill** `mytradingaccount.py`: Ataria docs > Examples > *Custom deterministic routines,
  the guardian example*. Put it in `my_skills/crypto/`. Its profit ladder (`raw_levels`) sets when stops
  move into profit.
- the **Sentinel trading plan** template: `~/.local/state/ainara/nexus/.apps/khromalabs.ataria/plans/sentinel_trading_template.yaml`.
  Copy it to `~/.config/ainara/bureau/` and replace every `XXX` with your values. Notes from setting it up:
  - With Ataria 0.3.3 and Ainara dev012, change `{{current_date}}` to `{{$current_date}}` (one place), or
    Bureau silently skips the plan. Check with:
    `cd ~/ainara && venv/bin/python -c "from pathlib import Path; from ainara.bureau.plan import Plan; Plan(Path.home()/'.config/ainara/bureau/sentinel_trading_template.yaml'); print('ok')"`
  - `llm_providers` names must match the `model` names in your `llm.providers` config exactly.
  - Keep `max_open_positions` below the wizard's `max_positions`, and the risk tiers at or below the
    wizard's `max_position_risk_pct` (the lab's 2:settings tab checks this for you).
  - Do one supervised manual run before scheduling it:
    `curl -X POST http://127.0.0.1:8010/v1/conductor/plans/sentinel_trading_template/run`
- Don't run Polaris on the same machine as the scheduler service. They use the same ports.

---

## Optional: phone notifications (ntfy)

`notifier/trade_notify.py` sends a push to your phone when an entry order is placed or cancelled, a trade opens, its stop
moves, it is partly or fully closed (with net P&L after fees, time held and new balance), or the circuit breaker trips.
Read-only like the lab: it uses only your **wallet address** (from Ainara's config) and Hyperliquid's public API.
Free, no account: it uses [ntfy](https://ntfy.sh).

```
mkdir -p ~/trading-notify ~/.config/systemd/user
cp notifier/trade_notify.py ~/trading-notify/
cp notifier/trade-notify.service ~/.config/systemd/user/
~/ainara/venv/bin/python ~/trading-notify/trade_notify.py --setup    # creates a private topic, prints it
```
Install the **ntfy** app on your phone, tap **+**, subscribe to the printed topic (server ntfy.sh). Then:
```
~/ainara/venv/bin/python ~/trading-notify/trade_notify.py --test     # phone should buzz
systemctl --user daemon-reload && systemctl --user enable --now trade-notify
```
Keep the topic to yourself: anyone who knows it can read the messages (they never include your wallet address).
Logs: `journalctl --user -u trade-notify -n 20`. Pause: `systemctl --user stop trade-notify`.

---

## Optional: a second machine as a viewer (lab-share)

Run trading on one machine (e.g. a mini PC) and watch it from another (e.g. a laptop with Polaris).
On a machine without the scheduler, the lab is a **viewer**: no action buttons, a grey "viewer" line.
With lab-share it also shows everything the trading machine knows (scans, heat map, mood, guardian,
journal) and Ainara there can answer *"how's the market?"* or *"why did it take that trade?"*.

On the **trading machine** (read-only snapshot every 2 minutes, served on port 8766 of your home network):
```
mkdir -p ~/lab-share/www ~/.config/systemd/user
cp lab-share/lab_snapshot.py ~/lab-share/
cp lab-share/lab-snapshot.service lab-share/lab-snapshot.timer lab-share/lab-share-web.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now lab-snapshot.timer lab-share-web.service
```
On the **viewer machine**, create `lab_share.yaml` in Ainara's config folder with the trading machine's address:
```
echo "sentinel_url: http://<trading machine IP>:8766" > ~/.config/ainara/lab_share.yaml
```
**On a phone or any browser:** also copy the lab page into the shared folder (and again after every update, or
the browser keeps showing the old page),
`cp ~/ainara/ainara/my_skills/_components/CryptoTradinglab/index.html ~/lab-share/www/`, then open
`http://<trading machine IP>:8766/` (on an iPhone: Share > Add to Home Screen). It is read-only and
reads the snapshot; away from home use a private network such as Tailscale, never an open router port.

The snapshot shows balances and positions (never keys) to anyone on your home network who knows the address.
To limit it further, edit `--bind 0.0.0.0` in `lab-share-web.service` to this machine's Tailscale address (`tailscale ip -4`)
so only your own Tailscale devices can open it, then `systemctl --user daemon-reload && systemctl --user restart lab-share-web`.
Stop sharing any time: `systemctl --user disable --now lab-snapshot.timer lab-share-web.service`.

**The market between scans (optional).** Twice an hour this asks Ataria's screener which way the market is heading, about half a
minute each time, and the Now page shows it as "Right now". It needs a rules routine scheduled, and assumes scans at 5 and 20 past every
4 hours (0, 4, 8...); it changes nothing and trades nothing.
```
cp lab-share/market_now.py ~/lab-share/
cp lab-share/market-now.service lab-share/market-now.timer ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now market-now.timer
```

**Your picks against the market (optional).** At 09:40 and 21:40 this compares every coin the lab follows with the same trade on about
40 others, from public prices, and adds a tab to Results. The first run takes about 5 minutes.
```
cp lab-share/picks_check.py ~/lab-share/
cp lab-share/picks-check.service lab-share/picks-check.timer ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now picks-check.timer
systemctl --user start picks-check.service
```

---

## Optional: without systemd (cron)

The lab itself needs no services: it is a skill inside Ainara and works on any Linux. systemd only starts the optional
extras above — the lab-share snapshot and web server, the phone notifier and the scheduler. On a distro without systemd
(OpenRC, runit, s6 and so on), cron does the same job. Copy the files exactly as in the sections above, skip the
`systemctl` lines, then add these to `crontab -e`, keeping only the ones you use:

```
# lab-share: snapshot every 2 minutes (flock stops two runs overlapping)
*/2 * * * * cd $HOME/ainara && flock -n /tmp/lab_snapshot.lock $HOME/ainara/venv/bin/python $HOME/lab-share/lab_snapshot.py >/dev/null 2>&1

# lab-share: the web page on port 8766, restarted if it ever stops
@reboot sh -c 'while true; do $HOME/ainara/venv/bin/python -m http.server 8766 --bind 0.0.0.0 --directory $HOME/lab-share/www; sleep 30; done' >/dev/null 2>&1

# phone notifier, restarted if it ever stops
@reboot sh -c 'cd $HOME/ainara && while true; do $HOME/ainara/venv/bin/python $HOME/trading-notify/trade_notify.py; sleep 30; done' >/dev/null 2>&1

# Ainara's scheduler (guardian + trading plans), if you don't already start it another way
@reboot sh -c 'cd $HOME/ainara && while true; do $HOME/ainara/venv/bin/python -u scripts/scheduler.py --quiet; sleep 30; done' >/dev/null 2>&1
```

The `while true` loops stand in for systemd's `Restart=always`. Run each command once by hand first to check it starts.
Use your init system's own services instead if you prefer; the commands are the same as the `ExecStart=` lines in the
`.service` files. The lab finds the scheduler by its running process, not by systemd, so the status lights work either
way; it only mentions the missing `ainara-scheduler.service` when no scheduler is running at all.

To stop one, remove its line with `crontab -e` and stop the running copy (`pkill -f lab_snapshot.py`,
`pkill -f "http.server 8766"`, `pkill -f trade_notify.py` or `pkill -f scripts/scheduler.py`).

### runit or OpenRC instead of cron

The long-running three (scheduler, notifier, web page) can also be supervised services. Thanks to Rubén for these.

**runit**: one folder per service under `~/.config/runit/sv/`, each with an executable `run` file, then start
`runsvdir ~/.config/runit/sv` from your session. The scheduler:

```
#!/bin/sh
cd "$HOME/ainara" || exit 1
exec "$HOME/ainara/venv/bin/python" -u scripts/scheduler.py --quiet
```

The same pattern covers the other two: `exec "$HOME/ainara/venv/bin/python" "$HOME/trading-notify/trade_notify.py"` for
the notifier, and `exec "$HOME/ainara/venv/bin/python" -m http.server 8766 --bind 0.0.0.0 --directory "$HOME/lab-share/www"`
for the web page.

**OpenRC** user service (`~/.config/openrc/init.d/ainara-scheduler`, executable; needs OpenRC's user services):

```
#!/sbin/openrc-run
command="$HOME/ainara/venv/bin/python"
command_args="-u scripts/scheduler.py --quiet"
directory="$HOME/ainara"
supervisor=supervise-daemon
```

The scheduler runs from `~/ainara`, as the systemd unit does (`WorkingDirectory=%h/ainara`), so start it from there.
Keep the 2-minute snapshot as the cron line above either way: it is a short job, not a service.

---

## The lab's data (created automatically)

Nothing to install or set up: the lab creates its own small database the first time it runs, in
`~/.local/state/ainara/trading_lab/`. It starts empty and fills from your own scans, so nothing from anyone else is in this package.

| File | What it holds | If deleted |
|---|---|---|
| `paper_trades.json` | The pretend positions behind **Results › Skipped coins** and **Tune**: every position, its price path, its result under your ladder and the 30/40/50% ladders, and about 30 screener readings per coin | **Keep it.** Only the last 14 days of scans can be rebuilt |
| `paper_backups/` | One copy of `paper_trades.json` a day, the last 14 days | Safe to delete; it refills daily |
| `trade_journal.json` | Every AI decision with its context, and a log of settings changes (feeds the learning report and the AI tags on **Results › Your trades**) | **Keep it.** It can't be rebuilt once old reports are gone |
| `run_log.json` | A summary of each scan (heat map, batches, indicator readings over time) | Rebuilt from the reports Bureau still keeps |
| `equity_log.json` | Equity at each guardian check (account chart) | Rebuilt from the reports Bureau still keeps |
| `trade_shadow.json` | What each AI plan would have done | Rebuilt automatically |

On a new install the lab also walks back through the scans Bureau still has (up to 14 days), a few per visit, so there is
something to see within the first hour. Back up the folder now and then if you want to keep a long history.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Status bar says *unreachable* | Orakle isn't running on this machine: start Ainara or `systemctl --user start ainara-scheduler`. |
| "No wallet address configured" | Set `apis.cryptoexchanges.hyperliquid.wallet_address` in Ainara (Setup Wizard). |
| Ainara opens a different skill for "trading lab" | Say *"open my trading lab"* or *"trading lab review"*. |
| Trading plan not listed by Bureau | Run the `Plan(...)` check above. It prints the exact reason. |
| Guardian shows failed runs after an Ataria update | Ataria may need a newer Ainara: `git pull` Ainara, then restart. |

## Credits

Built on Ainara and Ataria by Khromalabs. The lab's risk model mirrors the Ataria wizard settings and its
documentation; thresholds are conservative rules of thumb, not tuned on your data.

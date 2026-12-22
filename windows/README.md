# Trading Lab for Ainara + Ataria (Windows)

A user skill for [Ainara](https://github.com/khromalabs/ainara) that checks your Ataria auto-trading settings,
shows your Hyperliquid trades, and gives you a live dashboard of the stop-loss guardian and the 4-hourly
trading scans. Plus an optional phone notifier for orders and trades.

**Safe to share, safe to run.** No API keys or account details are in this package. The lab and the
notifier only read your Hyperliquid **wallet address** from your own Ainara config and use Hyperliquid's
public data. The lab never places, edits or cancels orders; its only two buttons (run guardian now, stop AI
steps) ask before acting. Not financial advice.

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

### Previous version (16 Nov 2026)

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
- After updating, **restart Ainara** (Polaris, or the scheduler task) so it loads the new skill.

**The Watchlist fills in over time.** It follows coins from your scans, so on a new install it starts empty and walks back through the scans Bureau still has (up to 14 days), a few per visit. It updates each time you open the lab, so open the Watchlist tab now and then. Suggested settings need about 30 finished positions before they suggest anything, and patterns about 100.

---

## Requirements

- **Ainara installed from source** in `%USERPROFILE%\ainara` with its virtual environment in `ainara\.venv` or `ainara\venv` (the scripts use whichever exists)
  (recent `dev012` or later). If yours is elsewhere, edit the first line of `windows\_common.ps1`.
- **Ataria** nexus app installed and licensed, with your Hyperliquid **wallet address** set in its setup.
- Windows 10 or 11 with PowerShell (built in).

All commands below are typed in **PowerShell**, from the folder you unzipped this into. Windows blocks
scripts from the internet by default, so run each script like this (once per script):

```
powershell -ExecutionPolicy Bypass -File .\windows\<script>.ps1
```

---

## Ask Ainara about it

Once the lab is installed, Ainara can answer questions about your trading in chat (all read-only):

| Ask | What she looks at |
|---|---|
| "Why hasn't it been trading?" / "What did the last scan find?" / "Why did the scan fail?" | the last scan in detail: ok or failed and why, every candidate and the checks it fails, AI decisions, watch list, next scan |
| "How's the market?" / "Is anything close to trading?" | market mood, verdict, closest coins, open trades and the guardian's next step |
| "How's SOL looking?" / "Have I traded NEAR?" | one coin: its latest checks, watch history, recent scans, AI decisions, your trades and P&L in it |
| "Why did it take (or skip) the AVAX trade?" | the AI's full reasoning, score and planned stop for that decision |
| "What have we learned from my trades?" | win rate by long/short, coin, AI tier and score, and results between settings changes (she says when it's too early to tell) |
| "How is the watchlist doing?" / "Would the skipped coins have made money?" / "What do the winners have in common?" | the Watchlist's pretend positions: totals with the ladder, by coin and side, best and worst, what is running, and the patterns (she says when there are too few finished positions) |
| "Export the watchlist data" | saves the full table as a CSV in your Downloads folder |
| "What does the heat map / choppiness / live now / R multiple mean?" | the lab's built-in guide to every panel and term |
| "Are my settings OK?" / "What if I use 3x leverage?" | the settings check and what-if in **0:lab** |

If a scan fails, the lab finds the reason by itself (from the scan's report and Ainara's logs) and shows it as one
line under **last scan**; the market pulse keeps showing the last good scan meanwhile.

## 1. Install the lab (2 minutes)

```
powershell -ExecutionPolicy Bypass -File .\windows\install-lab.ps1
```
Restart Ainara (close and reopen Polaris). Then ask Ainara **"open my trading lab"**.

It also installs the **Ataria Trading dashboard** in `%USERPROFILE%\Ataria Dashboard` with an **Ataria Trading**
shortcut on your desktop: a radar of the coins by how close each is to a trade (tap one to see which checks it
passes), the market mood in plain words (today, the bigger trend, choppiness and what it means for Ataria), live
BTC/ETH/SOL prices, open trades with the guardian's ladder, recent scans, and results of the trades Ataria opened
(your manual trades are left out). It reads Ainara on this PC, so keep **Polaris** (or the scheduler task from step 4)
running while it's open. "Open the full lab" at the bottom opens the lab in the browser.

That's all you need to look at your settings and trade history. Steps 2-4 are for running the
guardian and automatic trading 24/7.

## 2. Find your Ainara folders

```
powershell -ExecutionPolicy Bypass -File .\windows\show-paths.ps1
```
It prints your **Config folder**, **Bureau plans** folder and **scheduler.yaml** path. You need them next.

## 3. Set up the guardian and the trading plan

1. Copy `plans\guardian_only.yaml` into your **Bureau plans** folder. It needs Ataria's guardian skill
   `mytradingaccount.py` in `ainara\ainara\my_skills\crypto\` (Ataria docs > Examples > the guardian example).
2. Copy Ataria's Sentinel plan template into the **Bureau plans** folder too:
   `%USERPROFILE%\.local\state\ainara\nexus\.apps\khromalabs.ataria\plans\sentinel_trading_template.yaml`
   (or wherever Ataria is installed on your PC), and replace every `XXX` with your values:
   - change `{{current_date}}` to `{{$current_date}}` if Bureau ignores the plan;
   - `llm_providers` names must match the model names in your Ainara LLM settings exactly;
   - keep `max_open_positions` below the wizard's `max_positions`, and risk % at or below the wizard's max.
   The lab's **2:settings** tab checks these for you.
3. Open **scheduler.yaml** (path from step 2) in Notepad and add the `plans:` block from
   `plans\scheduler.example.yaml`. Leave the trading plan `enabled: false` until you've watched one manual run.

## 4. Run it 24/7 in the background

```
powershell -ExecutionPolicy Bypass -File .\windows\install-scheduler-task.ps1
```
This creates a **Task Scheduler** task, "Ainara Scheduler", that starts Ainara's scheduler (Orakle +
Bureau + your scheduled plans) when you log on and restarts it if it stops. Then:

- **Keep the PC awake.** Settings > System > Power > Screen and sleep: set **sleep to Never** (plugged in).
  A sleeping PC doesn't move stops.
- **Stay logged on.** The task runs while you are logged on (locking the screen is fine).
- **Don't open Polaris on this PC while the task runs**: both use ports 8100 and 8010. To use Polaris,
  stop the task first and start it again afterwards (the lab's `[cmds]` panel has both commands).
- Test one supervised trading scan before enabling the schedule:
  `Invoke-RestMethod -Method Post http://127.0.0.1:8010/v1/conductor/plans/sentinel_trading_template/run`
  then set `enabled: true` in scheduler.yaml and restart the task.

Open the lab in a browser any time (it talks to Ainara on this PC):
`ainara\ainara\my_skills\_components\CryptoTradinglab\index.html`. Bookmark it.

## 5. Optional: phone notifications (free, ntfy)

Get a push on your phone when an order is placed or cancelled, a trade opens, its stop moves, or it
closes (with profit/loss after fees). Install the **ntfy** app on your phone first, then:
```
powershell -ExecutionPolicy Bypass -File .\windows\install-notifier-task.ps1
```
It creates your private topic, waits while you subscribe to it in the app, sends a test message, and
starts the notifier in the background. Keep the topic to yourself: anyone who knows it can read the
messages (they never include your wallet address). Log: `%USERPROFILE%\trading-notify\notify.log`.

## Short commands (optional)

Load handy commands into every PowerShell window:
```
Add-Content $PROFILE ". '$PWD\windows\ainara_cmds.ps1'"
```
Open a new PowerShell window, then: `ainara-status`, `ainara-start`, `ainara-stop`, `ainara-restart`,
`ainara-guard` (run the guardian now), `ainara-full` (full status), `ainara-lab`, `ainara-notify-test`,
`ainara-notify-log`.

To remove the background tasks: `powershell -ExecutionPolicy Bypass -File .\windows\uninstall-tasks.ps1`.

---

## The lab's data (created automatically)

Nothing to install or set up: the lab creates its own small database the first time it runs, in
`Ainara's data folder, under trading_lab\ (run windows\show-paths.ps1 to see where that is)`. It starts empty and fills from your own scans, so nothing from anyone else is in this package.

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
| Status bar says *unreachable* | The scheduler isn't running: `Start-ScheduledTask -TaskName 'Ainara Scheduler'`. |
| Status bar: *not installed* | Run `windows\install-scheduler-task.ps1`. Using only Polaris (no 24/7)? Then this is expected. |
| A script "cannot be loaded because running scripts is disabled" | Run it with `powershell -ExecutionPolicy Bypass -File ...` as shown. |
| "Ainara's Python not found" | Ainara isn't in `%USERPROFILE%\ainara`: edit the first line of `windows\_common.ps1`. |
| Console windows flash every 15 minutes | Your Ainara version starts helper processes with `python.exe`; harmless. |
| Trading plan not listed | Check it with: `& "$HOME\ainara\.venv\Scripts\python.exe"  # or venv\ if that is your layout -c "from pathlib import Path; from ainara.bureau.plan import Plan; Plan(Path(r'<Bureau plans folder>\sentinel_trading_template.yaml')); print('ok')"` |
| No phone messages | `ainara-notify-log`; resend a test with `ainara-notify-test`; check the topic in the ntfy app. |

**Tested on Linux; the Windows scripts are new.** If something doesn't work, the error text from
PowerShell is usually enough to fix it.

Built on Ainara and Ataria by Khromalabs.

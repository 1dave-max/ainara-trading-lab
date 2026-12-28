# Changelog

What changed in the trading lab, and why. Newest first.

The lab is read-only: nothing here places, edits or cancels an order, and nothing changes an Ataria setting.

---

## 28 December 2026 — what happened in the last 24 hours

- **A Last 24 hours card at the top of the Now page.** Each round of scans with its market label, the coins that came closest and
  why they didn't trade, in plain words, and any orders placed.
- **A circle for every scan.** One row for the AI scan and one for the rules routine. A circle lights up with the number of trades if
  that scan traded. Hover over it, or tap it, for the reason if it didn't.
- **A light that says whether everything is working.** It warns when a scan fails or never runs, the guardian or scheduler stops,
  BTC or ETH goes missing from the market read, the market's drive stops changing, or the AI scan and the rules routine
  disagree about the market. Faults that have cleared are still listed for 24 hours.
- **A switch on Results: All, or Since 27 Dec.** Ataria 0.4.10 fixed the choppiness reading behind the market label on 27 December.
  Before that some scans had the wrong label. The switch shows Your trades, Your 20-past routine and Skipped coins from then on. It
  is kept in your browser. Against the market already counts from its own start date.
- **Your trades no longer keeps old totals on screen** when the chosen period has no trades.

## 26 December 2026 — is it the picking, or the market?

- **Against the market, a new tab beside Skipped coins.** Every short and long the lab follows that fits the rules is compared with the
  same trade on about 40 other coins, at the same moment and with the same exits. The difference is what the picking added. The
  verdict waits for 100 new picks on each side. Optional: the tab appears once `linux/lab-share/picks_check.py` has run. It uses public
  prices only, twice a day, and places nothing.

## 25 December 2026 — how far the coin had already moved

- **Skipped coins has a 24-hour move table.** Every finished position, longs and shorts, grouped by how far the coin had moved in
  the 24 hours before its scan: how many finished, how many won, and the result in R. A switch counts only the interest your longs need.
  Rows with fewer than 5 finished are greyed.
- **The lab reads a routine's own limits on longs, if it has them.** The lowest interest (`ENTRY_MIN_INTEREST`) and the 24-hour move
  (`ENTRY_LONG_MAX_CHG24`) come from your guardian file, so the longs chart, the rule filter and the strip on the Now page match what is really traded. Without
  them nothing changes.
- **Bitcoin's bigger picture on the Now page.** Whether its last daily close was above or below its 200-day average, and for how
  long. The optional market check (`linux/lab-share/market_now.py`) looks once a day. Information only: nothing trades on it.

## 23 December 2026 — a scan bar you won't miss

- **The progress bar shows for every scan.** The snapshot was written every 2 minutes and the page checked every minute, so a
  scan of a minute or two could start and finish unseen. While a scan or the rules routine runs, or is about to, both now
  happen every 15 seconds. The exchange is asked for nothing extra.
- **Quick scans no longer slip past the bar.** Around a scan the snapshot follows the scan first and leaves its slower refreshes
  until afterwards, and it keeps watching through the seconds between a scan being due and being marked as running.
- **The market label beside each coin.** Skipped coins, Your 20-past routine and the Now page show what the market was called at each
  coin's scan (RISK_OFF, RANGING, STALLING or RISK_ON), past coins included, with a short key to what each one means.
  Results > Recent trades has it too, for the moment each real trade opened.
- **The market right now.** An optional check asks the screener for the market direction at 20 and 50 minutes past, between scans, and the
  Now page shows it beside the last scan. Information only: a rules routine still decides from its own scan. Files: `linux/lab-share/market*`.
- **Today's scans** shows the routine's own time under each AI scan, with bigger ticks, and marks the one running now.
- **Point at a scan to see what it found.** Hover over a scan on the Now page's timeline, or tap it on a phone, for the AI scan and
  the routine's run after it: the market, coins passed, what was scored or placed, and every coin skipped with the reason.
- **Can shorts trade right now?** With a rules routine scheduled, the Now page says whether it can trade shorts and longs, from the
  market its own last scan saw, and says so when a newer AI scan sees something different.
  Click to keep the card open.
- **Your 20-past routine:** long reasons in the Why column wrap instead of running over the next columns.
- With lab-share: copy the new `lab_snapshot.py` to `~/lab-share/` as well as the page.

## 22 December 2026 — a Premium theme

- **Premium,** a fourth theme beside dark, light and Flight deck: a plain dark look with larger text. Green means profit, red
  means loss or risk, and amber appears only when something needs a look.
- **Its own Now page:** the account value with its real change today and over 7 days, then one row per live trade on a shared
  R scale, what every stop being hit now would come to, today's scans, the market, and the coins closest to a trade. The mood
  dial and coin radar are behind a button.
- The other three themes look exactly as before.

## 22 December 2026 — six display fixes

- **Balance:** pretend dollars now use today's balance. They were using the balance saved with the last coin rated 10 or
  higher, which could be days old. R results don't change.
- **Skipped coins:** Running now also names the shorts rated under 10 that are running. The shorts chart already counted them.
- **How it works:** the ladder animation uses your own ladder, and the page explains the shorts' rule (fixed 2R target, stop
  to entry at +1R).
- **Tune, risk check:** once eight trades have been stopped, it uses what they really cost instead of the most your settings
  allow, so a smaller position cap no longer triggers advice to cut your open positions.
- **Your trades:** a trade the guardian closed keeps its reason, such as circuit breaker, after three days.
- **Your 20-past routine:** wins are counted one way throughout, with closes at entry shown on their own.

## 21 December 2026 — Your 20-past routine shows the real result first

- **What you actually made** now leads the tab: the routine's own closed trades, after fees and funding, including any
  closed early by hand or by the circuit breaker.
- **How the rules are doing** sits below it. The Longs and Shorts totals and charts are in **R**, not dollars. They follow
  every order to its own stop or target at a pretend size, so a dollar figure there was easy to mistake for money lost.
- **Skipped coins** is unchanged: it still shows what an account would have made.

## 18 December 2026 — shorts move their stop to entry at +1R

- **Shorts** (Skipped coins and Your 20-past routine) are now judged with one protection step: once a 15-minute close is
  1R in profit, the stop moves to entry, less the guardian's 0.1% break-even buffer. The 2R target stays and there is no
  ladder. Closed at says **break-even** when a short ends there. This matches a routine change made the same day, so
  live and lab stay comparable. Longs are unchanged.
- Why: replaying the 37 finished shorts that pass the short rule, this kept all 24 winners, turned two −1R losers into
  break-even (+37R against +35R), and cut the time a short is at risk from about 26 to about 15 hours. The guardian's
  full ladder on the same shorts made +17.7R.
- The rules version moves to 4, so every position is re-judged once, a few at a time.
- The **Every position, with the data** table now opens on **Each side's rule** (longs on the ladder, shorts on fixed 2R
  with the +1R step), so its totals match how you trade; **Every position** is one click away.
- **Live cards and the R scale** show the routine shorts' one step: a single rung at +1R ("To entry at +1R", then
  "Protected at the next check" once reached, then "At entry"), and a +1R tick on the R scale. Lab shorts on the R
  scale now follow the short rule too (stop at −1R until +1R, then at entry) instead of the ladder.
- Checked separately the same day: replaying 117 positions on 5-minute candles matched the lab's 15-minute results
  exactly, so stops hit between checks are not being missed.

---

## 17 December 2026, afternoon — a stale position no longer blocks a new one

**Fix:** the test keeps one pretend position per coin and side, but it judged "still open" from its last price check,
and positions with a low interest score are checked last, so that check can be hours old. On 17 Dec the 10 Dec HYPE short
had hit its stop at 01:45, the lab still had it as open, and the 04:05 scan's HYPE short was skipped. Now a blocking
position is brought up to date from prices before the lab decides, and the last three days of scans are looked at again
once, so anything missed this way is added (marked as from a past scan).

**Fix:** since this morning's update the 20-past routine's work ran before the new-scan step and used up the calls held
back for new scans, so Skipped coins stopped adding positions. It now runs after the new scans.

---

## 17 December 2026, afternoon — hover a dot to see the position

Every dot on the Longs and Shorts charts (Skipped coins and Your 20-past routine) now shows what finished there when you
hover it, focus it with the keyboard, or tap it on a phone: the coin and side, when it was scanned, its interest, the
result in R and how it closed, whether the routine traded it, and the running total at that point.

---

## 17 December 2026, later — your 20-past routine gets its own section

- **Fix:** a coin your routine skipped for having **no direction** is no longer followed as a long or short (the lab had
  been borrowing a direction from elsewhere, inventing a trade the routine never had). Those move to the "looked at but
  not followed" list. Orders from the routine's dry-run days say so, and the tab shows how far it has got through
  the routine's earlier runs while it catches up.
- **Its own tab:** Results now has three tabs, **Your trades · Your 20-past routine · Skipped coins**. The routine's charts and
  table moved off Skipped coins, which is back to the 5-past test alone.
- **Charts for the routine:** the section opens with Longs and Shorts charts like the test's above it. The main line is
  what the routine traded live (longs on the ladder, shorts on the fixed 2R rule), the dashed line every coin it looked at,
  so you can see whether its filters help. Sized like the test so the two compare like for like; match live orders on R,
  since they are smaller while the notional cap applies.

- **Your 20-past routine (live)**, a new section. Every coin your rules
  routine looked at in each run, from its own scan, is followed like the 5-past test (next 15-minute open, one position per
  coin and side at a time), whether it was traded or not. Each row is marked **Traded** (placed live, with the routine's own
  stop and target), **Qualified, not placed** (passed every rule but the account stopped it: already open, no free slot,
  or the order failed) or **Didn't qualify** (a rule turned it away), with the reason. Results use each side's live rule:
  shorts on the fixed stop and 2R target, longs on the guardian ladder. The summary totals each group and runs the pump-rule
  check on the traded shorts; coins with no direction or score are listed underneath.
- The **Every position** table goes back to the 5-past test only (the Your routine switch from this morning moves into the
  new section). The orders already followed carry over.

---

## 17 December 2026 — the lab follows your routine's own orders

- **Results › Skipped coins › Every position, with the data:** a new **Your routine** switch lists every order your rules
  routine (a deterministic plan) placed live, read from its reports, each followed as its own pretend position from the
  next 15-minute open with the routine's own stop and target. A short on the fixed rule shows no ladder, as live.
- **Pump rule check:** for each of the routine's orders the lab works out the coin's 24-hour rise when the routine
  placed it (shown in 24h %), and the summary says whether every short was up less than 20%, as the lab's short rule
  needs, or names any that weren't.
  Before, a live trade only got a lab result if the 5-past scan happened to give that coin a direction and a score, and
  the lab had no position open on it already, so most of the routine's shorts had none.
- These positions are kept apart from the scan positions: none of the scan figures, charts or Tune suggestions change.
  **Scan positions** (the default) is the table as before.
- **Fix:** the equity history stopped saving after the 16 December update (two functions shared a name). It catches up
  by itself.

---

## 16 December 2026 — what happened to each order, and how each trade ended

- **Now › Today's scans:** a 20-past tick turns amber when your routine placed an order, and its tooltip names it.
- **Now › last decision:** after "reached the exchange" the lab now says what happened next: filled and open, still
  waiting to fill (and at what price), or cancelled or closed by the guardian, with its rule and reason.
- **Results › Your trades:** each trade says how it ended: stop, raised stop, target, liquidated, closed at market, or
  "guardian: <rule>" with the guardian's reason on hover.

The lab reads the guardian's actions from the plan reports of the last three days, and asks Hyperliquid which order
closed each trade. Display only.

---

## 15 December 2026, night — the positions table can count each side's rule

**Every position, with the data** (Results › Skipped coins) gains a **Fixed 2R (R)** column next to Result, and a filter,
**Every position / Each side's rule**. With *Each side's rule* on, the table keeps what the Longs and Shorts charts count
(longs at the lab's interest line, shorts that hadn't just pumped) and totals the shorts on fixed 2R, so the table and the
charts agree. Before, the table showed every short on the ladder, which made shorts look much weaker there than in the
chart above it. Display only.

---

## 15 December 2026, evening — what the circuit breaker really does

**Corrected: a tripped circuit breaker also closes trades.** The lab said it only stops new trades. Ataria's guardian
also closes, at market, every open trade whose stop isn't yet at or past entry. That includes a routine short on a
fixed stop, which never moves past entry. The risk warnings, the setting's description on Tune, Ainara's guide and
the skill notes and the breaker tile on Tune now say so, and suggest setting the breaker wider than a normal bad day so it works as a safety net
rather than cutting trades before their own stops. Text only: nothing about trading or the numbers changed.

---

## 15 December 2026, later — fixed-rule shorts on the live cards

**A short the routine placed on its fixed rule now shows as one.** Some routines leave their shorts to the original stop and
a 2R target, and tell the guardian to leave them alone. The lab used to draw the guardian's ladder on every live position,
so such a short showed rungs and a "next step" that would never come, and an amber "moves at the next check" that would
never move. Now, for a short listed in the routine's book (`~/.local/state/ainara/trading_lab/routine_fixed_shorts.json`):

- the live trades card has a **Fixed rule** badge in place of "At risk", no rungs on its track, a line saying its stop and
  target stay where the routine placed them, and **Leaves it alone** under Guardian;
- the Flight deck R tape tags it **fixed** and draws no rung ticks;
- a viewer machine takes the mark from the trading machine's snapshot, since only that machine has the book.

Every other position looks as before, and without the book nothing changes. The lab only reads the book; the routine writes
it. Ainara's guide explains the badge under live trades.

---

## 15 December 2026 — Skipped coins splits longs and shorts

**Longs and shorts are now shown separately, each under its own rule.** The single headline added every skipped coin rated
10 or more for interest, long or short, managed by the guardian ladder. Looking at the two sides apart showed they need
different rules, so the top of Results › Skipped coins now has:

- **Longs:** interest 10 or more, managed by the guardian ladder (the old rule, for longs only).
- **Shorts:** any interest, skipping coins up more than 20% in the last 24 hours, judged on a **fixed 2R target**, with the
  ladder drawn on the same chart for comparison.
- **Both together:** the two added up, with how many were open at once at most.

The rule is written under each heading, and every figure is built from the rows in *Every position, with the data*, so it
can be checked there with the filters.

**Why shorts changed.** Across 39 finished pretend shorts, all taken in a risk-off market between mid-November and
mid-December:

- Held to a fixed 2R target they made **+33R**; managed by the ladder, **+13R**. The ladder's first rung closed 8 of the 24
  winners at about break-even. It did better than a fixed target in both the older and the newer half of the period.
- Every short at interest 11 or more was on a coin that had just pumped 13 to 94% in 24 hours. Interest is 30% the 24-hour
  move, so on a short a high score usually means fading a fresh pump. Those 6 came to **0R**; the other 33 made **+33R**.

Several finer filters were tried on the same shorts (score bands, a "dead zone", stop-hostility and chop combinations) and
left out: each was found in groups of one to eight trades and none was tested on positions it hadn't seen. The two rules
kept each have a reason behind them as well as a number.

It is still one kind of market. The lab keeps following shorts in every market, so the comparison updates as it turns.

**Ainara's guide** has a new topic for the split; asking her about "skipped coins" now finds it rather than the AI's
workbook watch list.

---

## 13 December 2026, evening — Linux without systemd

**The Linux README has a "without systemd" section.** The lab itself never needed systemd: it is a skill inside Ainara.
Only the optional extras — the lab-share snapshot and web server, the phone notifier and the scheduler — were set up as
systemd units. The new section gives the same four as cron lines, for distros using OpenRC, runit or s6. It also has runit and
OpenRC versions of the long-running services, from Rubén.

**Corrected: a scheduler started without systemd no longer draws a warning.** The status lights find the scheduler by its
running process, but the lab still said `ainara-scheduler.service` was not installed, and that it would not start after a
reboot, even while a scheduler started by cron was running fine. It now says so only when no scheduler is running.

**Updating the page for phones** now reminds you to copy it into `~/lab-share/www/` again after every update; otherwise the
browser keeps showing the old page while Ainara shows the new one.

---

## 13 December 2026 — less on every page, Tune on one page, who placed each trade, presentation mode everywhere, and a Flight deck theme

**Every page was decluttered.** The lab had grown a card for every question anyone had asked of it, and the answers were
getting lost. Each page was gone through on its own: a number said once instead of four times, long cards turned into
one-line rows that open, and anything consulted rarely folded one click away. Nothing that informs a decision was removed.

**Tune is one page.** Three sub-tabs became four sections, top to bottom: *Your settings now* (eight tiles, each marked
Keep, Worth testing or See note), *Tested: keep* (one line per setting your results back, opening to its chart),
*Recommended changes* (what your results say to change, the risk check's notes, and what is still measuring), and *All
settings*, every setting in one searchable list with your change history and "Why coins don't reach the AI" folded
underneath. The Risk lab sliders are gone; the risk check's findings are kept, under Recommended changes, and still say
when they disagree with your results.

**AI decisions is retired.** With a handful of AI trades it had nothing to say yet, and those trades already show on Your
trades. Its one live part moved there: *Orders the exchange never saw*, folded at the foot of Your trades, lists orders the
AI decided to place that Ataria's own checks rejected, with the date and Ataria's reason. It only appears when there is one.

**Every trade says who placed it.** Your trades tags each trade **AI**, **Routine** or **Manual**, with a *Placed by*
filter. Two corrections came with it. A decision whose order Ataria rejected no longer claims a trade: before, a manual trade
on the same coin soon after was credited to the AI. And if you run a rule-based routine — a trading plan with no AI steps —
its orders are matched from its own run reports, its runs show as small ticks on Now's scan line, and it is kept out of the
AI scan counts so the pretend positions' population does not change underneath you.

**Skipped coins.** The headline says each number once. Running positions are one line each, marked **Protected** (the stop is
past entry), **Break-even** or **At risk**. The table of every position moved up under them and gained filters for market
mood and the coin's own 4-hour trend, a *By scan* view that groups positions by the scan that found them, the 24-hour move
beside interest, and *Show all measurements* for the screener's readings; the CSV still has every column. "Closed at" says
**closed early** when the guardian closed a trade near its stop, rather than "stop" — which is why those trades end at
−0.87R or −0.93R instead of −1R.

**Presentation mode covers every page.** The **[$]** button turned only Your trades into percentages; the account tile, the
Skipped coins headline, its chart, table and tickets, and the open-trade lines still showed dollars. Every cash figure now
follows it, and the account value shows as dots. Use it before any screenshot, screen share or video.

**Flight deck,** a third theme beside dark and light: an instrument-panel look with the **R tape** under the header on every
page — each open position, live (solid) or in the lab (hollow), between its stop and target, with the ladder's rungs and what
a raised stop has locked in.

**Corrected: the lab could stop opening pretend positions.** Each refresh has a budget of exchange calls. Updating the open
positions came first and could spend all of it, so the pass that reads new scans broke off before recording where it had got
to, and nothing new was followed until the book thinned out — four days of scans in one case. Four calls are now held back
for new scans, a busy scan is finished over the next few refreshes rather than skipped, and the watermark only moves once a
scan is fully read.

**Ainara's guide** — what she answers from when asked about the lab — describes the new layout, with new topics for
presentation mode and Flight deck.

---

## 7 December 2026 — two sizes on every ticket, tickets on your phone, every coin followed again, the last of the "score" labels, and a third Windows layout

**Every ticket now offers two sizes.** A ticket has always been sized at the plan's GOOD band, because a coin
the AI passed on has no conviction score to put it in the outstanding band. That is the right default, but it
left you doing arithmetic to take one at the larger size. The card now shows both as copyable chips —
`2%  0.500  risks $7.22` beside `2.49%  0.622  risks $8.99` — and the phone message carries both.

The larger size is **floored** to the coin's decimals rather than rounded. That is the ZEC lesson from
6 December: an exact size of 25.0667 rounded up to 25.07 came to 2.5003% against a 2.50% cap and the order was
rejected outright. Flooring cannot creep over. It respects the same margin ceiling as the standard size too.

The lab keeps sizing its own pretend positions at the GOOD band whichever you place, so the evidence stays
measured against one consistent rule. The second size is an option on the card, not a change to anything.

**Two buttons that ask Ainara, one per risk level.** Each copies the whole order with a single size in it —
"at 2%" or "at 2.49%" — so there is nothing to disambiguate, and the text says plainly when the larger size
was chosen over the lab's own. Beside them the size chips still copy the bare number for typing into
Hyperliquid directly. What lands on the clipboard opens by asking for the ticket to be checked against
current price action before it is placed.

The reason is a real case from 6 December: a ticket at the top of the interest range was pasted into Ainara,
who reported four-hour RSI near 82, ADX over 52 with the daily regime flipped bullish, stop hostility hard,
and warned that fading a vertical trend carries blowout wick risk. Two hours later she recommended cancelling
it, and that was right. A ticket is a mechanical entry — a stop at 1.5x the four-hour ATR and a target at 2R —
that knows nothing about trend, regime, or where the stop sits against recent wicks. Aiming the paste straight
at execution would skip the step that did the work. The copied text also carries the scan time, and says in
your own words when the price has moved more than 0.3R since.


**The notifier now tells you about order tickets.** When the lab finds a fresh coin at your interest cutoff
that the AI passed on, `trade_notify.py` pushes it to your phone: coin, side, interest, the limit price, size,
margin and leverage, take profit, stop loss, and what it risks to make what. One message per position, never
repeated. It reads the lab's published `watch.json` and sends text — it places no orders, cancels nothing, and
changes no setting, which is the same line the lab itself holds.

The notifier polls every sixty seconds, so a ticket reaches you about a minute after the publisher writes it,
rather than whenever a scheduled job happens to fire. Three new keys in `~/.config/ainara/notify.yaml`:
`ticket_alerts` to turn it off, `ticket_min_interest` to be told about fewer, and `ticket_quiet_hours`,
defaulting to 23:00–07:00 — tickets found inside that window are held and sent when it ends, not dropped,
which matters because scans run at 00:05 and 04:05. At most three messages per check, with the rest noted as
waiting, so a busy scan cannot flood you.

A ticket carries the scan time, and says so when the price has moved more than 0.3R since — an entry from
three hours ago may not be an entry any more. The first time the ticket check runs on a machine it records
what is already there rather than sending it, so adding this to a notifier that has been running for weeks
does not deliver the whole backlog at once. It reads the publisher's wrapped file and a bare skill result
alike — the published `watch.json` is `{written_at, data}`, and reading `items` from the top level of that
finds nothing, which is how this shipped first time round. `--once` previews
exactly what would be sent, ignoring quiet hours, and sends and saves nothing.

**Smaller fix.** The full positions table counted "56 of 167 positions" whichever filters were on, which
read as though the filter had failed — the second number is everything followed, and it does not move. It now
says "167 positions followed" with nothing filtered, and "56 of 167 followed positions match these filters"
when something is.

**Five long tails now fold away.** The lab had grown busy, so the lists you read occasionally rather than
daily sit behind a heading you click: on Tune, *Every setting*, *What you've changed* and *Why coins don't
reach the AI*; on Results, *Decisions* and *Settings changes*. Each uses the same disclosure the Skipped coins
tab already had, and each summary carries its headline — the gates one still shows "1 reached it in 90 scans"
while closed, so folding it costs you no information at a glance.

Whether each is open is remembered in your browser alone and never reaches the mini PC; if storage is
unavailable they simply start closed. A jump from the Now tab to the gates card opens it on the way, so the
shortcuts still land somewhere readable. Nothing moved out of the main view: the headline numbers, the
tickets and the warnings are exactly where they were.

**What this is not.** A ticket is the lab's mechanical rule: a stop at 1.5x the four-hour ATR and a target at
2R. It knows nothing about the trend, the regime or where the stop sits relative to recent wicks. It is a
prompt to go and look, not a trade to place — the judgement still happens after the message arrives.


**The installer no longer assumes the virtual environment is called `venv`.** Reported by Louis, who hit it
after removing the junction that was working around the previous two layout bugs: his Ainara keeps its
environment in `.venv`, so `install-lab.ps1` failed on a hardcoded `venv\Scripts\python.exe`. He supplied the
fix himself. `_common.ps1` now tries `.venv` first and falls back to `venv`, using whichever actually holds a
Python — the same approach already used for the skills folder two lines below — and the error message names
both layouts instead of one path. Every other PowerShell script sources `_common.ps1`, so they all inherit it.

The same assumption was in the documentation and in the Linux helpers. `extras/ainara_cmds.sh` now resolves
the environment once at the top and uses that, both READMEs describe the two layouts, and the Linux README
says to add the dot if a command reports a missing file.

That is three Windows layout assumptions in four days, all found by someone actually running it there:
the config folder, the skills folder, and now the virtual environment. The pattern in each case was code
that assumed one of several valid install shapes instead of looking to see which was present.


**The tracking floor is back to 0.** Yesterday it was raised to the Watchlist cutoff, on the reasoning that
following every analysed coin made replays slow and left the coins that matter queued behind coins that would
never be traded. That reasoning was wrong. The replay queue already sorts positions needing work first, then
`interest >= PAPER_MIN_INTEREST` ahead of everything else, then newest — so the coins above the cutoff are
never waiting on the ones below it. Raising the floor shortened the tail of a queue nothing depends on, and
cost the one thing that makes the cutoff checkable.

That matters because a threshold can only be judged against observations on the other side of it. With the
floor and the cutoff equal, "is 10 the right line?" stops being answerable rather than merely unanswered. The
comparison it buys is worth having: across every coin the screener gave a direction to, 41% finished in profit;
at interest 10 and above, 71%. That gap is the clearest evidence the cutoff earns its place, and it is also the
most robust thing in the data, because it compares two populations over the same period rather than resting on
a dollar total from one.

**Interest is no longer called "score" anywhere.** Yesterday's pass renamed the headline copy and the band card
but missed the full positions table — its filter chips, its column header, the indicator picker and the
workbook columns all still said Score. They now read Interest. Interest is the screener's liveliness measure;
score is the AI's conviction, 0 to `score_max`. They are unrelated and both top out near 13, which is exactly
why one must not be labelled with the other's name.

---

## 6 December 2026 — order tickets you can act on, a narrower tracking floor, and a ladder change replays everything

**The lab now follows only coins at the interest cutoff and above.** It used to follow every coin the screener
gave a direction to, from interest 0 up, which fed the pattern search and meant the cutoff could be tested from
below. That turned out to cost real time: every followed position competes for the same candle-fetch budget when
a replay runs, so a ladder change that needed 35 results re-judged spent hours working through 145, most of them
coins that would never be traded. The floor is now the cutoff itself. Positions already followed below it stay in
the file and stay readable — only new ones are skipped — so the evidence collected so far is not lost, it simply
stops growing. Lower `PAPER_TRACK_MIN` again if you ever want fresh evidence about where the cutoff belongs, and
allow weeks to rebuild it.

Worth knowing before you make that choice: data from just below the cutoff is the only thing that can tell you
whether the cutoff is in the right place. With the floor and the cutoff equal, "should this be lower?" stops
being answerable rather than merely unanswered.

**Interest is no longer called "score".** The lab had been using the two words interchangeably — "every coin the
screener scored 10 or higher", "Does the score matter?", bands labelled "Score 10 to 11" — for a number that is
not the AI's score at all. Interest is the screener's liveliness measure, roughly volume and recent movement.
Score is the AI's conviction, 0 to `score_max`. They are unrelated, and in practice both run to about 13, which
is precisely why they get confused. The page now says interest throughout, and the band card explains the
difference in a line.


**The order tickets now lead the Skipped coins tab, and announce themselves from every tab.** When the
screener scores a coin at the interest cutoff or above and the AI passes on it, the lab works out the order
you would place by hand. That has always been there, but it sat below the running positions, so acting on a
fresh scan meant knowing to go and look. A line now appears under the header on every tab: how many tickets
are waiting, which coins, and from which scan, with a badge for any you have not seen and a button that jumps
to them. The page checks every five minutes while it is the tab you are looking at, which matches how often
the publisher refreshes the watchlist.

Each ticket gained two buttons under the ten numbered fields. One opens that coin's market on Hyperliquid. The
other copies the whole order — side, margin, leverage, order type, price, size, take profit, stop loss, and
what it risks to make what — as a single block of text. The per-field copy buttons are unchanged.

**What this deliberately does not do is place the order.** A button that placed trades would need a Hyperliquid
signing key wherever it runs, and a key that can place an order can also move the money out. This is a
dashboard that gets distributed and run on other people's machines, which makes it the wrong home for one.
Ataria already holds the credentials, the position sizing and the guardrails, and the lab's job is to tell you
the truth about Ataria — which it cannot do honestly if it is also a participant. So the lab prepares the
order and the confirmation stays on the exchange's own screen, where the margin and liquidation price are in
front of you before you commit.

A ticket stays up for eight hours while its position is open, so the list can span two scans. Each card
carries its own scan time, and the existing warning still fires when the price has moved more than 0.3R since
the scan.

**The ladder lives in your guardian file, not in the lab.** So when Ataria 0.4.7 shipped new rungs, nothing
in the lab's own versioning moved: finished positions kept results computed under the old ladder while new
ones used the new one, and the Skipped coins totals quietly became a blend of two ladders with nothing on the
page saying so.

The lab now takes a signature of the ladder in force. When it changes, every finished position goes back in
the replay queue and is re-judged a batch at a time, so the figures always describe one ladder — the one you
are actually running. The previous store is copied aside first. The first run after this check existed cannot
prove the ladder is unchanged, so it replays too rather than trusting results of unknown provenance.

## 4 December 2026 — what the status bar claims, and finding settings that exist

**The status bar said "pending limit" for an order that was never placed.** The AI's decision text is its
stated intent; whether an order reached the exchange is a different question, and the top-level status line
was answering the first while looking like it answered the second. It now cross-checks Ataria's trading log,
the same way the AI decisions tab does: *rejected, no order placed* with the guardrail's reason, *reached the
exchange*, or the intent alone for decisions predating the log repair, where absence proves nothing.

**"Every setting" was missing the fifteen settings the lab scores.** They appear in their own table above the
list, so the list skipped them — which was reasonable when it was called "All other Ataria settings" and
wrong once it had a search box and a name promising everything. They are in the list now, marked *scored
above*.

**And it was missing one that exists in neither Ataria's docs nor your config:** the stop-hostility deep gate.
The lab reads it, reasons about it, and shows a whole tuning row for it, but a search for it found nothing.
Settings the lab relies on are now listed with their effective value, marked as undocumented defaults.

**Plan values that point at other settings now resolve.** A plan can set one value to another —
`{{$market_analysis.stop_hostility.deep_gate_margin_pct}}` means "whatever that setting is". The lab showed
the placeholder, which tells you nothing about what is in force. It now resolves against the live config,
matching on trailing path segments since the alias a plan uses need not spell the config path. A reference
that matches nothing stays visible rather than being silently blanked.

---

## 3 December 2026 — Windows paths

Reported by Louis, who installed from this repo on Windows and found the lab showing autotrading as disabled
with no scheduled scans. Nothing was wrong with his setup: the lab was looking in the wrong folder.

**Ainara's files are not in the same place on both platforms.** Windows keeps them under
`%USERPROFILE%\Saved Games\Ainara`, with `Config` and `Bureau` as sibling folders. Linux keeps the config in
`~/.config/ainara` with `bureau` inside it. The lab asked the running framework first and then fell back to
the Linux path, so on Windows it read a folder that did not exist — and an absent config reads exactly like
autotrading being switched off.

It now looks for a directory that actually holds a config, trying the data folder's neighbours and both
platform conventions, and only falls back to the platform default when nothing is found. `AINARA_CONFIG_DIR`
overrides it for an unusual install. The same fix covers the Bureau folder, which was the next thing that
would have broken on Windows: the lab assumed it sits inside the config folder, which is true only on Linux.
The run-reports folder had the same Linux-only assumption.

**The installer assumed one of two layouts.** `windows\_common.ps1` set the skills folder to
`ainara\ainara\my_skills`, which is right for a repo checkout and wrong for a plain install
(`ainara\my_skills`). It now uses whichever exists. `show-paths.ps1` also prints the data folder now, and
asks the lab for the Bureau path rather than assuming it.

No behaviour changes on Linux: the same folders resolve as before.

---

## 2 December 2026 — keeping up with Ataria 0.4.6

Ataria 0.4.6 splits the Sentinel plan in two: the plan body, which Ataria updates, and a companion `.inc`
file holding the values you personalise, which it never overwrites. The lab read plans by parsing the plan
file as YAML, so without this release it would have **stopped seeing your plan the moment you migrated** —
either reporting it as invalid or silently dropping every variable.

**The lab now reads plans the way Ataria's own loader does.** Ataria substitutes each `!include <path>` line
with that file's contents *before* parsing the YAML, so the directive is not valid YAML on its own and the
line sits in the middle of the plan. The lab does the same substitution, which means all three layouts work:

- the one-line app-linked wrapper, `!include @khromalabs.ataria/plans/...`, resolved into the installed app
- a standalone plan body with the `.inc` beside it
- a pre-0.4.6 plan with its values still inline

A plain include path resolves next to your plan first and the app's copy second, so your values win over
Ataria's shipped reference — the precedence the migration guide describes. If the Ataria app is missing, the
lab says "include not found" rather than claiming you have no trading plan.

**Your values are read from the `.inc`,** and the Trading plan panel names whichever file they are in, so it
points you at the file to edit rather than the plan.

**A new check catches a migration that half-worked.** Ataria ships its `.inc` full of `XXX` placeholders. If
any survive, the plan is running on the shipped reference instead of your values — usually a missing or
misnamed `.inc`. Plan vs wizard now says so, instead of showing `XXX` as though it were a setting.

### Worth knowing after you migrate

`top_n` lives in the plan **body**, not in your `.inc`. A template update replaces the body, so `top_n: 100`
has to be re-added each time or the scan universe drops back to Ataria's default of 60. The lab makes this
visible: its plan settings count falls by one. That is how it was caught here.

---

## 1 December 2026 — the trading log, one settings list, version-aware advice

**What actually reached the exchange** (Results → AI decisions). The lab used to say "entered" when the AI
*decided* to enter, because the AI's own reports were all it could read — an order rejected downstream still
counted as entered. Ataria 0.4.5 repaired its trading log, so the lab now reads that log and matches each
decision to the order attempt that followed, by coin and time. You can see how many filled, how many a
guardrail rejected, and why, in Ataria's own words.

Decisions older than the log repair are marked as having no record either way rather than assumed good,
because the old log kept rejections but dropped every execution silently. The repair date is read off your
own log — the first entry carrying an environment marker — rather than hardcoded, so it is right on any
machine whenever it was upgraded.

**Every setting in one search box** (Tune → Settings). Settings were spread across several files and only one
of them was searchable. The list now covers Ataria's documented settings, anything in your config Ataria does
not document, your trading plan including its step parameters, and your guardian's ladder and timing rules.
Each row says which of the four it came from. Only the Ataria section of the config is read, and anything
whose name looks like a credential is listed without its value.

**Changes are recorded wherever you make them.** The change log watched two places and silently missed edits
made anywhere else, including the coin blacklist. It now watches all four.

**Advice that knows when Ataria changed** (Tune → Suggested settings). Every row judges a setting by whether
it also held on the newer positions, which assumes both halves were screened the same way. An Ataria upgrade
breaks that assumption — 0.4.3 put about thirty coins a scan back into the pool. The card now says when an
upgrade falls inside the window, or when nearly every position predates the version you are running, which
means the rows describe a screener you have replaced.

**Smaller fixes.** Blacklisted coins are named in the gate panel, since they are excluded before every gate
and would otherwise just disappear. The funnel reports the newest scan's universe when it differs from the
average, so a `top_n` change shows up straight away instead of being buried in weeks of older scans. Market
mood says "of the 60 most-traded" rather than "of 60", which read as the screener's universe size. Two CSS
variables that do not exist on the page were falling back to an inherited colour.

# Ataria Trading Lab: guide to each tab

The Trading Lab is a read-only companion to Ataria's auto-trading on Hyperliquid. It shows what Ataria is doing, how it has done,
and which settings the evidence says to change. It never places, edits or cancels orders, and never changes a setting: every
change is made by a person, in the Ainara Setup Wizard or the trading plan.

It runs inside Ainara as a skill. The always-on machine that runs the scheduler can also publish a copy for phones and other
computers, so every device reads the same data.

| Tab | Question it answers | Sections |
|---|---|---|
| Now | Is everything running and safe? | One page, with market, radar and scans folded away |
| Results | How are we doing? | Your trades, Skipped coins, AI decisions |
| Tune | What should we change? | Suggested settings, Risk lab, Settings |
| How it works | What is this thing doing? | The ladder animation, the rules, questions to ask Ainara |

The refresh button reloads the data (it also refreshes by itself every 15 minutes); the theme button switches light and dark.

## Now: is it running and safe?

Now is the daily check: everything needed to answer "is Ataria working right now?" on one screen.

- **Headline:** one sentence on what Ataria is doing, for example "In one trade, guarding it", with the open trade's profit and
  whether it is still at risk.
- **Today's scans:** a strip showing when today's scans ran and where "now" sits.
- **Status tiles:** the account (open trades, 24-hour change), the guardian (scheduled or not, last run), auto-trading (on or off)
  and the last scan (when, and whether it worked).
- **Live trades:** each open position with its entry, stop, target and how far the guardian ladder has moved the stop.
- **Status bar:** the scheduler, guardian and auto-trading services, with terminal commands to copy.

Folded under **Market, radar and recent scans** (the lab remembers if you leave it open):

- **Market mood:** a gauge of the bigger trend and today's live move.
- **Coins on the radar:** the latest scan's coins by how close each is to a trade, shorts left and longs right. It turns slowly;
  drag it or tap a coin for details.
- **Recent scans:** the last few scans and what each found.

**Machine details, buttons and commands** holds the technical details of the machine running the scheduler.

## Results: how are we doing?

### Your trades

The AI's real closed trades on Hyperliquid (manual trades are left out on purpose).

- **Filters:** period (7, 30, 90 days, all) and side (long, short, all).
- **Equity curve:** the running result over the period.
- **Heat map:** results by coin and side.
- **Trade list:** each trade with entry, exit, result and fees.

### Skipped coins

What the coins the AI analysed but did not trade would have made, each followed as a pretend position managed with the guardian
ladder exactly as Ataria would (see "How pretend positions work").

- **Headline:** what an account of today's size would be up or down from every skipped coin scoring 10 or more, with a chart.
- **AI filter verdict:** after 30 finished positions, whether skipping these coins cost money or saved it.
- **Running now:** pretend positions still open, from stop to target, with the ladder's progress.
- **Order tickets:** the latest scan's coins as they would go into Hyperliquid's order panel.

Under **Details**:

- **What the results say:** results by the check that held each coin back, and by score band.
- **Trade graph:** pick a coin and position to see its price path in R and dollars, the stop, the target and the ladder's stop.
  One screener reading (score, RSI, trend strength, choppiness, efficiency, volume, or more) is drawn inside the chart at each scan;
  views for the first 12 hours, 3 days or the whole trade. Below it, each reading at entry and whether it sat on the side that has
  done better.
- **Batches:** coins picked up by the same scan, which were in profit together, and which readings they shared.
- **What the winners had in common:** about 30 screener readings compared between winners and losers, with a held-back check.
- **Every position, with the data:** a sortable, filterable table with a CSV download.
- **Finished:** finished positions, newest first.

### AI decisions

How the AI's own trade plans would have played out, including those it planned but never placed: win rates by side, coin, AI
tier and score, and how they changed between settings changes.

**Entered or passed** compares the plans the AI decided to enter against the ones it passed on, to show whether its filter earns
its keep. "Entered" means it decided to enter, which is not the same as an order existing.

**What actually reached the exchange** answers that second question. It reads Ataria's own trading log and matches each decision
to the order attempt that followed, by coin and time, so you can see how many filled, how many a guardrail rejected, and in
Ataria's own words why. Two things to hold on to:

- A rejected order never existed, but the pretend position above still followed the plan. That is deliberate: the panel above
  measures the AI's judgement, this one measures whether it was acted on.
- Ataria's trading log only began recording executions when it was repaired (Ataria 0.4.5). Decisions older than that are marked
  as having no record either way, because the old log kept rejections but dropped every execution silently. The lab works out
  that date from your own log rather than assuming it.

## Tune: what should we change?

Nothing here changes Ataria: each change is made by hand.

### Suggested settings

The first card replays the finished pretend positions at a few values of each setting. Each row ends in **Keep**,
**Worth testing**, **Mixed** or **Too early**.

Every row only suggests a change when the alternative also won on the newer half of the positions, which assumes both halves were
screened the same way. An Ataria upgrade breaks that assumption, so the card warns when one falls inside the window — or when
almost every position predates the version you are running now, which means the rows describe a screener you have replaced.

| Row | Ataria setting | What the replay compares |
|---|---|---|
| Screener interest cutoff | none: the lab's own | total result at 8+, 9+, 10+, 10.5+ and higher |
| Max open positions | Setup Wizard: Crypto/Screener, max positions | taking the best 1 to N coins from each scan |
| Stop-hostility gate | Setup Wizard: market analysis, stop hostility | leaving out hostile coins deeper than each margin (Ataria 0.4+) |
| Guardian ladder | guardian: ladder levels | your ladder against the same ladder starting at 30%, 40% and 50% of the way to the target |
| Target distance | Setup Wizard: Crypto/Screener, scoring.min_rr_feasibility (and min_rr_good in the plan) | the same positions with the target moved to 0.5R, 0.75R, 1R, 1.25R, 1.5R and 2R |
| Indicator filters | the setting each reading maps to | stays on "Watching" until a reading qualifies |

A change is only suggested when it did better on both the older positions and the newer ones it never saw, with at least 30
finished positions. Indicator filters watches seven readings (choppiness, efficiency, range to ATR, overextension, volume, room to
target, market direction) and needs 30 positions on each side of a split.

Three things are easy to misread here. The **interest score** is the screener's pre-filter, trading volume plus the 24-hour
move: it ranks how liquid and busy a coin is, not how good the setup is. It is *not* the plan's `score_threshold`, and the two
sitting near 10 is a coincidence between unrelated scales.

**The plan's score is a gate, not a gradient.** It is calculated by the AI agent, out of 13, from weights of 10 for structure, 1
for market cap and 2 for a catalyst. The structure weight is awarded only when a fresh aligned setup and a valid stop both pass,
so a setup that fails it can reach 3 at most, and one that passes starts at 10. `score_threshold` therefore chooses which kind of
setup may enter rather than how many: at 10 a clean setup is enough on its own, at 11 it also needs an established coin or a
catalyst, at 12 a catalyst, at 13 all three. The Settings tab spells out what the current value demands.

That score also **cannot exist for skipped coins**. The agent only scores coins the screener hands it as actionable setups, so a
coin the AI never traded has no score and never had one. Everything the lab says about which coins were worth taking rests on
interest, a liquidity measure, and not on Ataria's own judgement of the setup.

And a row counting up to 30 is not always making progress: each waiting row shows when its newest counted position arrived, and
says so plainly when nothing has been added for days. In a quiet market a row can sit still for weeks because the coins it counts
have stopped appearing.

The second card, **From the risk and settings checks**, lists anything the Risk lab and the Settings checks flag, using the live
wizard values, each with a link to the detail.

### Why coins don't reach the AI

Most coins never get as far as a trading decision. This card counts where they stop, scan by scan, and whether stopping them was
right.

The opening line is the funnel: how many coins reached the shortlist over the recent scans, how many became actionable, and when
the last actionable setup was. It reports the newest scan's universe size when that differs from the average, so a change to the
screener's `top_n` shows up straight away instead of being buried in weeks of older scans. Any coins you have blacklisted are
named on their own line, because they are excluded before every gate below and would otherwise just vanish. Below it, each gate gets a row with how often it fired, how many coins it touched, and the Setup
Wizard setting that controls it where there is one.

Where the screener prints a reason, the lab quotes it. Where it does not, the lab falls back on the section the coin was filed
under, and the row says so: the actionable section is headed "Triggered Evaluation", so a coin left among the candidates has not
triggered, and the "Needs Review" section is headed "no tradeable edge detected".

Each row then measures what happened next. The lab fetches hourly candles and reports how far price moved **in the direction the
screener called**, in ATR, over the following 24 and 48 hours:

- a **negative** number means those coins went the other way, so the gate was right to refuse them
- a **positive** number means they ran the way the screener expected, so the gate may be costing trades

Where a row shows no forward figure at all, that is not a result either. The move can only be measured where the screener called
a direction and recorded an ATR, and the coins with the most blocks are measured first, so a blank means either not measurable or
not measured yet. The row says which applies.

This is the part that turns a count into a decision. A gate firing on a third of your coins is not a problem if the coins behind
it go nowhere. Two limits worth holding on to: a move in the called direction does not mean the trade would have won, because the
stop could have been hit first on the way; and only scans older than 50 hours are measured, so the last two days never count.

### Risk lab

The live wizard risk settings on sliders: risk per trade, leverage, margin per position, max open positions and circuit breaker.
Move one and the lab re-checks at once. A grey tick marks the current value, an amber marker the value being tried, a green band
the suggested range.

- **Recommendations:** suggested changes, why, and what they do to trading.
- **Score and issues:** a grade for the settings and the problems found.
- **Position size and margin:** what each trade would size to.
- **What a losing run costs:** the account left after a losing streak.
- **To apply in the Setup Wizard:** the moved settings as a list to copy, or as a question for Ainara.

### Settings

- **Settings the lab scores:** each value, where it lives, and whether it is yours or Ataria's default.
- **Trading plan:** its variables, AI models and schedule, with consistency checks against the wizard. From
  Ataria 0.4.6 your values live in a companion `.inc` file beside the plan rather than inside it, so a template
  update no longer overwrites them; the panel names whichever file yours are in. If any value is still Ataria's
  `XXX` placeholder, the checks say so — that means your `.inc` is not being picked up.
- **Hyperliquid right now:** equity, margin used, positions and open risk to stops.
- **Every setting:** one searchable list of everything that decides a trade, whatever file it lives in — Ataria's documented
  settings, anything in your config that Ataria does not document, your trading plan including its step parameters (the
  screener's `top_n` is one), and your guardian's ladder and timing rules. Each row says which of the four it came from. They
  are listed for reference, not scored, because only backtesting can judge them. Anything whose name looks like a credential is
  listed without its value, and only the Ataria section of your config is ever read.

**What you've changed** records edits to all four of those places, so a wizard change no longer disappears silently. It notices
changes from when it starts watching, not retrospectively.

## How pretend positions work

There is no separate scan: the lab rides on Ataria's own scheduled scan, every 4 hours.

1. Ataria's screener analyses a shortlist of coins in depth and gives each a score and a direction.
2. A few minutes later the lab reads that scan's report. For every shortlisted coin with a direction that the AI did not trade,
   whatever its score, it opens a pretend position.
3. Entry is the next 15-minute open after the scan; the stop is 1.5x the 4-hour ATR away; the target is twice that (2R). Size is
   2% of the latest balance at risk; fees of 0.045% each way are taken off.
4. The lab records about 30 readings the screener measured for the coin, plus the market's state at the scan.
5. It follows the position on real Hyperliquid prices every 15 minutes, managed by the guardian's rules: the ladder levels,
   break-even after 48 hours in profit, and an early close at 85% of the way to a loss-side stop. The same position also runs
   through the ladder starting at 30%, 40% and 50%.
6. The position runs until it hits its stop or target, with a 14-day safety limit.

The headline and settings use coins scoring 10 or more; the pattern search uses every followed coin, for more data.

### Rules that keep the numbers honest

- **Held-back check:** a pattern is found on the older 60% of finished positions and must also hold on the newer 40%.
- **Sample sizes:** settings need 30 finished positions before any suggestion; indicator filters need 30 on each side.
- **Like for like:** every comparison uses the same positions under each version.
- **Market conditions:** a pattern from one kind of market may not hold in another; let the lab run through more than one.
- **Past, not future:** results describe what the rules would have done. They are not a forecast or financial advice.

## Asking Ainara, and good habits

| Ask Ainara | What comes back |
|---|---|
| "How is the watchlist doing?" | the skipped coins' results with the ladder, by coin and side, best and worst, what is running |
| "What do the winners have in common?" | the strongest patterns, with how few positions there are when it is early |
| "Which coins were in profit together?" | the latest batches and the readings they shared |
| "What settings should I change?" | the Suggested settings rows and their verdicts |
| "Export the watchlist data" | the full table saved as a CSV in the Downloads folder |

If any part of the lab is unclear, ask Ainara to explain it rather than guessing — "explain suggested settings", "what does Too
early mean", "why isn't it trading", "what is the interest cutoff", "what have I changed". Ainara answers from the lab's own
guide, which covers every card and the terms on them, and it will list the topics if you just ask what it can explain.

- Check **Now** daily: the guardian and last scan should be fine.
- Look at **Tune** every few days. Act only on **Worth testing**, one change at a time, and note the date of the change.
- Give each change a few weeks before judging it, and let the lab see more than one kind of market.
- Never share API keys, wallet addresses or account screenshots; results in R (multiples of the amount risked) are safe to share.

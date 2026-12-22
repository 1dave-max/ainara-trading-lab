# Ataria Trading Lab: guide to each tab

The Trading Lab is a read-only companion to Ataria's auto-trading on Hyperliquid. It shows what Ataria is doing, how it has done,
and which settings your own results say to change. It never places, edits or cancels orders, and never changes a setting: every
change is made by a person, in the Ainara Setup Wizard or the trading plan.

It runs inside Ainara as a skill. The always-on machine that runs the scheduler can also publish a copy for phones and other
computers, so every device reads the same data.

| Tab | Question it answers | What is on it |
|---|---|---|
| Now | Is everything running and safe? | The headline, today's scans, four status lights, market mood, coins on the radar |
| Results | How are we doing? | Your trades, Skipped coins |
| Tune | What should we change? | One page: your settings now, tested settings to keep, recommended changes, every setting to search |
| How it works | What is this thing doing? | The ladder animation, the rules, what the numbers mean, questions to ask Ainara |

Three buttons sit beside the tabs:

- **[⟳] Refresh** reloads the data. It also refreshes by itself.
- **[◐] Theme** steps through dark, light, **Flight deck** and **Premium**. The lab remembers your choice on each device.
- **[$] Presentation mode** turns every cash figure on every page into a % of the account, and hides the account value. Use it
  before any screenshot, screen share or video. Press it again ([%]) to go back to dollars.

## Flight deck and the R tape

Flight deck is the third theme: an instrument-panel look with the **R tape** under the header on every page. Each open position,
live or in the lab, sits on one line between its stop (−1R) and its target:

- a **solid** diamond is a live position on Hyperliquid; a **hollow** one tagged *lab* is a pretend position
- the faint amber ticks are the guardian ladder's rungs
- a green bar back to a green mark means the stop has moved past entry, and shows what it has **locked in**; a red mark means the
  stop is still on the loss side

Dark and light show the same pages without the tape.

## Premium

Premium is the fourth theme: a plain dark look with larger text. Green means profit, red means loss or risk, and amber appears
only when something needs a look, such as a trade with no stop. The other pages keep their layout; the **Now** page has its own:

- the account value, with its real change today and over 7 days
- one row per live trade, all on the same R scale: the **white bar** is the stop, the **dot** is the price now, the **ring** is the
  target, and a **red band** is what's still at risk. Choose a row for its prices, stop and target in money, and next step
- what the open trades would come to together if every stop were hit now, before fees
- today's scans, the market, and the coins closest to a trade

The mood dial and the coin radar are behind the button at the bottom of the page.

## Now: is it running and safe?

Now is the daily check: everything needed to answer "is Ataria working right now?" on one screen.

- **Headline:** one sentence on what Ataria is doing, for example "Waiting for a clean short", and why.
- **Today's scans:** when today's scans ran, where "now" sits, and a countdown to the next one. Circles are the AI's scans at five
  past the hour. If you run your own rule-based routine (for example at twenty past), its runs show as small ticks.
- **Status lights:** the account, the guardian (last check and next), auto-trading (on or off) and the last scan (when, and how
  many coins passed).
- **Live trades:** each open position with its entry, stop, target and what the stop now locks in. A short the routine placed on its fixed rule is marked *Fixed rule* and shows no guardian rungs, since the guardian leaves it alone.
- **Market mood:** the bigger trend from BTC, ETH and the market as a whole, as a gauge and a 7-day line, with what each scan did,
  how strong the move is, and how choppy the market is.
- **Coins on the radar:** the latest scan's coins, nearer the middle when closer to a trade. Tap one to see exactly what is
  holding it back.

**Machine details, buttons and commands** holds the technical details of the machine running the scheduler.

## Results: how are we doing?

### Your trades

Your real closed trades on Hyperliquid.

- **Filters:** period (7, 30, 90 days, all), side (long, short, all) and **placed by**: Ataria (the AI and your routine), Manual
  (trades you placed by hand) or All.
- **Net profit and loss** after fees and funding, with your account value over the last 7 days in the same card; win rate, profit
  factor, win vs loss size, worst drawdown, fees and funding.
- **Cumulative net P&L:** the running total over the period.
- **Recent trades:** each trade tagged with who placed it: **AI**, **Routine** or **Manual**. An order Ataria's own checks
  rejected is never counted as a trade.
- **Watch history:** every coin the screener has watched, how often, and how far it got.
- **Coin heat map:** how close each coin came to a trade, scan by scan.
- **Orders the exchange never saw** (folded, at the bottom, only when there is one): orders the AI decided to place that Ataria's
  own safety checks stopped before they reached Hyperliquid, each with its reason in Ataria's words.

### Skipped coins

What the coins the AI analysed but did not trade would have made, each followed as a **pretend position** managed by the guardian
ladder exactly as Ataria would (see "How pretend positions work").

- **Longs and shorts, each under its own rule.** Longs: interest 10 or more, managed by the guardian ladder. Shorts: any
  interest, skipping coins up more than 20% in the last 24 hours, judged on a fixed 2R target with the ladder drawn on the
  same chart for comparison. Each shows what an account of today's size would be up or down, how many finished in profit,
  and what is still running; the rule is written under each heading.
- **Both together:** the two added up, with how many were open at once at most. That is usually far more than an account's
  position limit, so read it as a ceiling, not a forecast.
- **Order tickets** (when the latest scan left one): the coin as it would go into Hyperliquid's order panel, at two sizes, with a
  button that asks Ainara to check it against current price action first.
- **Running now:** one line per open pretend position, marked **Protected** (the stop is past entry), **Break-even** or
  **At risk**. Tap a line for the order and the track.
- **Every position, with the data:** the table most people use. Filter by interest, side, result, coin, **market mood** and the
  **coin's own 4-hour trend**; group rows **by scan** to see which coins arrived together. The default columns are the ones that
  matter most (interest, 24-hour move, market, 4-hour bias, result, how it closed, best and worst); **Show all measurements** adds
  every screener reading. "Closed at" says **closed early** when the guardian closed a trade near its stop. **Download CSV**
  always holds every column.

Folded underneath: **Finished** (each finished position), **What the results say** (results by what held coins back and by
interest), **Trade graph** (one position's price, stop, target and ladder), **What the winners had in common** (screener readings
that separate winners from losers, with a held-back check) and **How this works**.

## Tune: what should we change?

One page, top to bottom. Nothing here changes Ataria: each change is made by hand.

**Your settings now.** Eight tiles: risk per trade, max open positions, the AI's score to enter, the target, the stop-hostility
gate, the guardian ladder, leverage and the circuit breaker. Where the lab has a verdict the tile says **Keep**, **Worth testing**
or **See note**.

**Tested: keep.** The lab replays every finished pretend position at other values of each setting. One line per setting your
results back, with the running total at your value. Open a line for the full verdict and a chart of the running total at each
value (yours is the bright line).

| Row | Ataria setting | What the replay compares |
|---|---|---|
| Screener interest cutoff | none: the lab's own | total result at 8+, 9+, 10+, 10.5+ and higher |
| Max open positions | Setup Wizard: Crypto/Screener, max positions | taking the best 1 to N coins from each scan |
| Stop-hostility gate | Setup Wizard: market analysis, stop hostility | leaving out hostile coins deeper than each margin (Ataria 0.4+) |
| Guardian ladder | guardian: ladder levels | your ladder against the same ladder starting at 30%, 40% and 50% of the way to the target |
| Target distance | Setup Wizard: Crypto/Screener, scoring.min_rr_feasibility (and min_rr_good in the plan) | the same positions with the target moved to 0.5R, 0.75R, 1R, 1.25R, 1.5R and 2R |
| Indicator filters | the setting each reading maps to | stays on "Watching" until a reading qualifies |

**Recommended changes.** What your results say to change. A change is only suggested when it did better on both the older
positions and the newer ones it never saw, with at least 30 finished positions. Under it:

- **From the risk check:** worked out from your settings rather than from results, so it can disagree with them. One measures
  what made money, the other what a single bad day could cost; the lab shows both and leaves the choice to you.
- **Still measuring:** rows waiting for enough positions, with how far along they are and when the newest one arrived. In a quiet
  market a row can sit still for weeks because the coins it counts have stopped appearing.

**All settings.** One searchable list of everything that decides a trade, wherever it is written down: Ataria's documented
settings, anything in your config that Ataria does not document (the screener's `top_n` is one), your trading plan and your
guardian's ladder and timing rules. Tick **only what's mine** to see what differs from Ataria's defaults. Anything whose name looks
like a credential is listed without its value, and only the Ataria section of your config is ever read. Folded underneath:

- **What you've changed:** every edit to those places, newest first, from when the lab started watching.
- **Why coins don't reach the AI:** where coins stop, scan by scan, and what they did next. For each gate the lab reports how far
  price moved **in the direction the screener called**, in ATR, over the following 24 and 48 hours. A negative number means the
  gate was right to refuse them; a positive one means it may be costing trades. A blank is not a result: the move was not
  measurable or has not been measured yet. Coins you have blacklisted are named on their own line.

Three things are easy to misread. The **interest score** is the screener's pre-filter, trading volume plus the 24-hour move: it
ranks how liquid and busy a coin is, not how good the setup is. It is *not* the plan's `score_threshold`; the two sitting near 10
is a coincidence between unrelated scales. **The plan's score is a gate, not a gradient**: the AI scores out of 13 with weights of
10 for structure, 1 for market cap and 2 for a catalyst, so `score_threshold` chooses which kind of setup may enter rather than how
many. And that score **cannot exist for skipped coins**: the AI only scores coins handed to it as actionable setups, so everything
the lab says about skipped coins rests on interest, not on Ataria's judgement of the setup.

An Ataria upgrade inside the window breaks the assumption that older and newer positions were screened the same way, so the page
says when most positions predate the version you run now.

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

### Why longs and shorts follow different rules

Across 39 finished pretend shorts (all taken in a risk-off market, mid-November to mid-December 2026):

- Held to a fixed 2R target they made **+33R**; managed by the guardian ladder, **+13R**. The ladder's first rung closed 8 of
  the 24 winners at about break-even. Longs keep the ladder.
- Every short at interest 11 or more was on a coin that had just pumped 13 to 94% in 24 hours, because interest rewards a big
  24-hour move. Those came to **0R**; the other shorts made **+33R**. A high interest score on a short usually means fading a
  fresh pump.

It is one kind of market so far. The lab keeps following shorts in every market, so the comparison updates as it turns.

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
| "What settings should I change?" | the Tune page's verdicts |
| "Export the watchlist data" | the full table saved as a CSV in the Downloads folder |

If any part of the lab is unclear, ask Ainara to explain it rather than guessing — "explain target distance", "what does Too
early mean", "why isn't it trading", "what is the interest cutoff", "what have I changed". Ainara answers from the lab's own
guide, which covers every card and the terms on them, and it will list the topics if you just ask what it can explain.

- Check **Now** daily: the guardian and last scan should be fine.
- Look at **Tune** every few days. Act only on a **recommended change**, one at a time, and note the date of the change.
- Give each change a few weeks before judging it, and let the lab see more than one kind of market.
- Never share API keys, wallet addresses or account screenshots. Turn on **[$] presentation mode** before showing the lab to
  anyone; results in R (multiples of the amount risked) are safe to share.

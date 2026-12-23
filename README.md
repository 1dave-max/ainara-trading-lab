# Ainara Trading Lab

A user skill for [Ainara](https://github.com/khromalabs/ainara) that watches your **Ataria** auto-trading on Hyperliquid: what
it is doing right now, how your real trades have done, what the coins the AI passed on would have made, and which settings your
own results say to keep or change. Read-only, with no API keys or account details in this package.

Not financial advice. The lab describes what your settings and rules would have done; it can't predict the market.

![The Now page in the Flight deck theme, with the R tape of open positions](./docs/flight-deck.png)

Pick your platform for install instructions:

- **[Linux](./linux/README.md)** — systemd services, `lab-share` snapshot server, shell helper commands.
- **[Windows](./windows/README.md)** — PowerShell install scripts, Scheduled Tasks, desktop dashboard shortcut.

Both folders ship the same core skill (`my_skills/crypto/tradinglab.py`), the same page, and the same `LAB_GUIDE.md`
walkthrough of every tab. Only the install method and a couple of platform extras differ.

## A quick tour

Every screenshot here is in **presentation mode** (the **[$]** button): cash figures show as a % of the account, so nothing
discloses a balance (in one, the balance is covered instead). Results are in **R**, multiples of the amount risked.

**Now: is it running and safe?** One sentence on what Ataria is doing, today's scans, and four status lights.

![Now: headline, today's scans and status lights](./docs/now.png)

**Point at a scan to see what it found.** Hover over any scan on the timeline, or tap it on a phone, for the market, how many
coins passed, what was scored or placed, and every coin skipped with the reason.

![A scan's card: the AI scan at 08:05 and the routine's run at 08:20, with the reason each coin was skipped](./docs/scan-card.png)

**Can shorts trade right now?** With a rules routine scheduled, a strip under the headline says whether it can trade shorts and
longs, from the market its own last scan saw, and when it looks next.

**Market mood** reads the bigger trend from BTC, ETH and the whole market. **Coins on the radar** shows every coin being
watched, nearer the middle when closer to a trade; tap one to see what is holding it back.

![Market mood: gauge, 7-day mood, strength and choppiness](./docs/market-mood.png)

![Coins on the radar, with what is holding LTC back](./docs/radar.png)

**Results › Your trades.** Your real trades, tagged by who placed them: the AI, your own routine, or you by hand.

![Your trades: net result, win rate, cumulative P&L and recent trades](./docs/your-trades.png)

**Results › Skipped coins.** Every coin the AI passed on is followed as a pretend position, on real prices with fees. Longs and
shorts are shown separately, each under the rule the evidence points to: longs at interest 10+ with your guardian's ladder;
shorts at any interest, skipping coins that just pumped, on a fixed 2R target with the ladder drawn alongside. Then both
together.

![Skipped coins: what those coins would have made](./docs/skipped-coins.png)

The table under it holds every position with the screener's measurements: filter by side, result, market mood and the coin's own
4-hour trend, group by scan, and download it all as CSV. If you run a rules routine (a deterministic plan), Results has a tab of its own for it, **Your 20-past routine**:
what it really made (its own closed trades, after fees), Longs and Shorts charts in R of how its rules are doing, then every coin the routine looked at, followed the same way, marked Traded, Qualified (passed the rules but the
account stopped it) or Didn't qualify, with each side's live rule. It is kept apart from the 5-past test figures.

![Every position, with the data](./docs/every-position.png)

**Tune.** Your settings at a glance, which ones your results back, and what (if anything) to change. A change is only suggested
when it did better on both older positions and newer ones it never saw.

![Tune: your settings now and the tested settings to keep](./docs/tune.png)

**How it works** explains the rules in plain words, and Ainara can answer questions about any part of the lab.

![How it works](./docs/how-it-works.png)

See **`linux/LAB_GUIDE.md`** or **`windows/LAB_GUIDE.md`** (identical) for a plain-words guide to every tab, and
**[`CHANGELOG.md`](./CHANGELOG.md)** for what changed in each update and why.

---

Part of **Ainara In Action** — skills built on top of [Ainara](https://github.com/khromalabs/ainara),
a local-first AI assistant. <!-- add your YouTube channel link here -->

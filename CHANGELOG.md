# Changelog

What changed in the trading lab, and why. Newest first.

The lab is read-only: nothing here places, edits or cancels an order, and nothing changes an Ataria setting.

---

## 3 December 2026 — Windows paths

*Updated later the same day after Louis confirmed the fix on a real Windows install: the Bureau folder now
prefers whichever candidate actually holds plan files, and `show-paths.ps1` marks any path that is not there.*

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

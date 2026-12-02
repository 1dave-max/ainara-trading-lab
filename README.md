# Ainara Trading Lab

A user skill for [Ainara](https://github.com/khromalabs/ainara) that checks your **Ataria** auto-trading
settings, shows your Hyperliquid trade history, and gives you a live dashboard for the stop-loss guardian
and auto-trading — read-only, with no API keys or account details in this package.

Not financial advice. The lab measures how much your settings allow auto-trading to risk; it can't
predict the market.

![Ataria Trading Lab — Results tab, order ticket for a skipped coin](./docs/screenshot-results.png)

Pick your platform for install instructions:

- **[Linux](./linux/README.md)** — systemd services, `lab-share` snapshot server, shell helper commands.
- **[Windows](./windows/README.md)** — PowerShell install scripts, Scheduled Tasks, desktop dashboard shortcut.

Both folders ship the same core skill (`my_skills/crypto/tradinglab.py`) and the same `LAB_GUIDE.md`
walkthrough of every tab — only the install method and a couple of platform extras differ.

See **`linux/LAB_GUIDE.md`** or **`windows/LAB_GUIDE.md`** (identical) for a plain-words guide to every tab,
and **[`CHANGELOG.md`](./CHANGELOG.md)** for what changed in each update and why.

---

Part of **Ainara In Action** — skills built on top of [Ainara](https://github.com/khromalabs/ainara),
a local-first AI assistant. <!-- add your YouTube channel link here -->


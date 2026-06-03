# ticket-watcher

A personal **"tickets just went on sale"** drop-watcher. It watches one public
ticket page and pushes an alert to **your phone** the moment it looks like
tickets are live — so you can open the page and buy your own seats fast.

It is the legal version of "be first in line": it **monitors and notifies**.
You still buy through the normal checkout, like everyone else.

## Where the legal line is

- ✅ **This tool:** politely checks a public page on an interval and pings you.
  No buying, no carts, no CAPTCHA-solving, no bypassing purchase limits or
  queues, no bulk anything.
- ❌ **What to never add:** automatic purchasing, anything that defeats a
  purchase limit / queue / CAPTCHA, or buying in bulk to resell. In the U.S.
  that's the territory of the **BOTS Act** (and the sites' terms of service).
  Keep this tool as a notifier and you're fine.

## Requirements

- Python 3.7+ (standard library only — nothing to `pip install`).
- The free **ntfy** app on your phone (iOS / Android).
- A machine that stays awake and online while it watches (your laptop with
  sleep disabled is fine for a one-morning drop).

## One-time setup (do this the night before)

1. Install **ntfy** from the App Store / Play Store, open it, tap
   **Subscribe to topic**, and enter a long, private topic name. Treat it like
   a password — anyone who knows it can read your alerts. Example:
   `josh-odyssey-7f3k9q2p`.
2. Confirm push works end-to-end:
   ```bash
   python3 watch.py --topic josh-odyssey-7f3k9q2p --test
   ```
   You should get a notification on your phone within a second or two.
3. Open the **real** Odyssey ticket page in your browser and look at how it
   says tickets aren't on sale yet (e.g. "Coming Soon"). Copy that exact text —
   it's your most reliable "it changed!" signal.

## Run it the morning of the drop

```bash
python3 watch.py \
  --url "https://www.fandango.com/THE-REAL-ODYSSEY-PAGE" \
  --topic josh-odyssey-7f3k9q2p \
  --disappear "coming soon" \
  --appear "buy tickets" --appear "get tickets" --appear "showtimes" \
  --interval 20
```

When it detects a change it sends an **urgent** push (tapping it opens the
ticket page), repeats a few times so you don't miss it, then exits.

## How detection works

Each check, the page is reduced to plain visible text (lowercased), then:

1. **`--appear` phrases** — if any show up, that's a hit ("Buy Tickets" appeared).
2. **`--disappear` phrases** — if one that was there at startup is now gone,
   that's a hit ("Coming Soon" disappeared). This is usually the best signal.
3. **`--notify-on-change`** (optional) — a catch-all: alert if the visible text
   changes at all. Handy when you're not sure what to match, noisier otherwise.

If you pass no `--appear`/`--disappear`, it falls back to a built-in list of
common ticketing phrases — workable, but setting the real "not on sale" text
with `--disappear` is much more reliable.

## Options

| Flag | Default | What it does |
|------|---------|--------------|
| `--url` | — | Page to watch (required unless `--test`). |
| `--topic` | — | Your ntfy topic (required). |
| `--ntfy-server` | `https://ntfy.sh` | Use a self-hosted ntfy if you have one. |
| `--appear PHRASE` | built-in list | Alert when text appears (repeatable). |
| `--disappear PHRASE` | built-in list | Alert when text disappears (repeatable). |
| `--notify-on-change` | off | Also alert on any visible-text change. |
| `--interval` | `20` | Seconds between checks (floored at 10 to stay polite). |
| `--max-runtime` | `21600` | Auto-stop after this many seconds (6h). |
| `--max-alerts` | `5` | Re-push this many times after a hit, then exit. |
| `--request-timeout` | `15` | Per-request timeout (seconds). |
| `--test` | — | Send a test push and exit. |

## Good-citizen notes

- The default 20s interval is gentle. Don't crank it down — a faster poll won't
  beat a sellout by a meaningful margin and just loads someone's server.
- It backs off automatically on errors and on HTTP 429/503 (respecting
  `Retry-After`), and identifies itself honestly in its User-Agent.
- Keep your topic name private; rotate it if you ever shared it.

## Want it to run while you're away?

This script is built for running on your own machine during the drop. If you
want an always-on version, a small scheduled job (e.g. a GitHub Actions cron)
can run the same check every few minutes and push via ntfy — slower and
coarser than running it live, but it works when your laptop is closed. Ask and
I'll wire that up too.

#!/usr/bin/env python3
"""
ticket-watcher — a personal "tickets just went on sale" drop-watcher.

What it does (and only this):
  * Politely GETs a public ticket page on an interval.
  * Detects when the page changes from "not on sale" to "on sale" — either by
    watching for phrases that should APPEAR (e.g. "Buy Tickets") or DISAPPEAR
    (e.g. "Coming Soon"), or by a normalized-text change as a fallback.
  * Pushes an alert to YOUR phone via ntfy so you can open the page and buy
    your own tickets through the normal checkout, fast.

What it deliberately does NOT do:
  * It does not buy anything, fill carts, solve CAPTCHAs, evade purchase
    limits/queues, or hammer the server. It just watches and tells you.
    Keeping it that way is what keeps it on the right side of the BOTS Act
    and the sites' terms of service. Don't bolt auto-purchase onto it.

Zero dependencies — standard library only. Needs Python 3.7+.

Quick start:
  1. Install the "ntfy" app on your phone (iOS/Android), open it, and
     "Subscribe to topic". Pick a long, private topic name (treat it like a
     password — anyone who knows it can read your alerts), e.g.
     josh-odyssey-7f3k9q2p.
  2. Confirm push works:
       python3 watch.py --topic josh-odyssey-7f3k9q2p --test
  3. The night before, open the real ticket page and copy a chunk of the
     "not on sale yet" text, then run:
       python3 watch.py \
         --url "https://www.fandango.com/THE-REAL-ODYSSEY-PAGE" \
         --topic josh-odyssey-7f3k9q2p \
         --disappear "coming soon" \
         --appear "buy tickets" --appear "get tickets" --appear "showtimes"
"""

from __future__ import annotations

import argparse
import hashlib
import html
import random
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

# Sensible defaults that cover common ticketing phrasings. Tune with --appear /
# --disappear once you've seen the actual page; precise phrases beat these.
DEFAULT_APPEAR = [
    "buy tickets",
    "get tickets",
    "select a showtime",
    "select seats",
    "showtimes",
    "on sale now",
]
DEFAULT_DISAPPEAR = [
    "coming soon",
    "not yet available",
    "tickets are not on sale",
    "no showtimes",
    "check back",
]

USER_AGENT = (
    "ticket-watcher/1.0 (personal on-sale notifier; monitors one page, "
    "does not purchase; +https://github.com/jglass12)"
)

_SCRIPT_STYLE_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def normalize_html(raw: str) -> str:
    """Reduce HTML to lowercased visible-ish text so matching/hashing is stable."""
    text = _SCRIPT_STYLE_RE.sub(" ", raw)
    text = _TAG_RE.sub(" ", text)
    text = html.unescape(text)
    text = _WS_RE.sub(" ", text)
    return text.strip().lower()


def fetch(url: str, timeout: int) -> tuple[str, int]:
    """GET the page. Returns (normalized_text, http_status). Raises on failure."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        raw = resp.read().decode(charset, errors="replace")
        return normalize_html(raw), resp.status


def send_push(
    server: str,
    topic: str,
    message: str,
    title: str,
    priority: str = "default",
    tags: str | None = None,
    click: str | None = None,
    timeout: int = 15,
) -> bool:
    """Send a push via ntfy. Returns True on success."""
    url = f"{server.rstrip('/')}/{topic}"
    req = urllib.request.Request(url, data=message.encode("utf-8"), method="POST")
    req.add_header("Title", title)
    req.add_header("Priority", priority)
    if tags:
        req.add_header("Tags", tags)
    if click:
        req.add_header("Click", click)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.URLError, OSError) as exc:
        log(f"!! push failed: {exc}")
        return False


def present(phrases: list[str], text: str) -> list[str]:
    return [p for p in phrases if p.lower() in text]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Watch a ticket page and push a phone alert when tickets go on sale.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--url", help="The public ticket page to watch.")
    p.add_argument("--topic", required=True, help="Your private ntfy topic name.")
    p.add_argument(
        "--ntfy-server",
        default="https://ntfy.sh",
        help="ntfy server (default: https://ntfy.sh).",
    )
    p.add_argument(
        "--appear",
        action="append",
        default=[],
        metavar="PHRASE",
        help="Alert when this text appears (repeatable). Defaults used if none given.",
    )
    p.add_argument(
        "--disappear",
        action="append",
        default=[],
        metavar="PHRASE",
        help="Alert when this text disappears (repeatable). Defaults used if none given.",
    )
    p.add_argument(
        "--notify-on-change",
        action="store_true",
        help="Fallback: also alert if the page's visible text changes at all.",
    )
    p.add_argument(
        "--interval",
        type=float,
        default=20.0,
        help="Seconds between checks (default 20). Be polite; not below ~10.",
    )
    p.add_argument(
        "--max-runtime",
        type=float,
        default=6 * 3600,
        help="Stop after this many seconds (default 6h).",
    )
    p.add_argument(
        "--max-alerts",
        type=int,
        default=5,
        help="How many times to re-push after a hit, then exit (default 5).",
    )
    p.add_argument(
        "--request-timeout",
        type=int,
        default=15,
        help="Per-request timeout in seconds (default 15).",
    )
    p.add_argument("--test", action="store_true", help="Send a test push and exit.")
    return p


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)

    if args.test:
        ok = send_push(
            args.ntfy_server,
            args.topic,
            "If you can read this on your phone, ntfy is set up correctly. "
            "You're ready for the drop.",
            title="ticket-watcher test",
            priority="default",
            tags="white_check_mark",
            timeout=args.request_timeout,
        )
        log("test push sent — check your phone." if ok else "test push FAILED.")
        return 0 if ok else 1

    if not args.url:
        log("!! --url is required (except with --test).")
        return 2

    appear = [a.lower() for a in (args.appear or DEFAULT_APPEAR)]
    disappear = [d.lower() for d in (args.disappear or DEFAULT_DISAPPEAR)]
    used_defaults = not args.appear and not args.disappear

    if args.interval < 10:
        log(f"!! interval {args.interval}s is aggressive; bumping to 10s to stay polite.")
        args.interval = 10.0

    log(f"watching: {args.url}")
    log(f"appear  : {appear}")
    log(f"disappear: {disappear}")
    if used_defaults:
        log("note: using default phrases — set --disappear to the real "
            "'not on sale' text for the most reliable signal.")
    log(f"alerts -> ntfy topic '{args.topic}' on {args.ntfy_server}")
    log(f"interval {args.interval:.0f}s, max runtime {args.max_runtime/3600:.1f}h")

    # Establish a baseline from the first successful fetch.
    baseline_hash: str | None = None
    baseline_disappear_present: list[str] = []
    deadline = time.monotonic() + args.max_runtime
    backoff = args.interval

    while time.monotonic() < deadline:
        try:
            text, status = fetch(args.url, args.request_timeout)
            backoff = args.interval  # reset on success
        except urllib.error.HTTPError as exc:
            # Respect the server: back off harder on rate-limit / unavailable.
            wait = backoff
            if exc.code in (429, 503):
                retry_after = exc.headers.get("Retry-After")
                if retry_after and retry_after.isdigit():
                    wait = max(wait, int(retry_after))
                else:
                    wait = min(backoff * 2, 300)
                backoff = wait
            log(f"!! HTTP {exc.code}; backing off {wait:.0f}s")
            time.sleep(wait + random.uniform(0, 2))
            continue
        except (urllib.error.URLError, OSError, ValueError) as exc:
            wait = min(backoff * 2, 300)
            backoff = wait
            log(f"!! fetch error: {exc}; retrying in {wait:.0f}s")
            time.sleep(wait + random.uniform(0, 2))
            continue

        cur_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        appear_now = present(appear, text)
        disappear_now = present(disappear, text)

        if baseline_hash is None:
            baseline_hash = cur_hash
            baseline_disappear_present = disappear_now
            log(f"baseline set (HTTP {status}). "
                f"on-sale phrases present now: {appear_now or 'none'}; "
                f"not-on-sale phrases present now: {disappear_now or 'none'}.")
            if appear_now and not disappear_now:
                log("!! heads up: page already looks on-sale. "
                    "Double-check it's the right URL/state before relying on alerts.")
            time.sleep(args.interval + random.uniform(0, 2))
            continue

        # Decide whether this is a real "on sale" signal.
        reason = None
        if appear_now:
            reason = f"on-sale text appeared: {appear_now}"
        else:
            gone = [d for d in baseline_disappear_present if d not in disappear_now]
            if gone:
                reason = f"not-on-sale text disappeared: {gone}"
            elif args.notify_on_change and cur_hash != baseline_hash:
                reason = "page content changed (fallback signal)"

        if reason:
            log(f"*** TRIGGER: {reason}")
            for i in range(1, args.max_alerts + 1):
                send_push(
                    args.ntfy_server,
                    args.topic,
                    f"{reason}\nOpen now and buy: {args.url}",
                    title="🎟️ TICKETS MAY BE LIVE",
                    priority="urgent",
                    tags="tada,rotating_light",
                    click=args.url,
                    timeout=args.request_timeout,
                )
                log(f"alert {i}/{args.max_alerts} pushed.")
                if i < args.max_alerts:
                    time.sleep(args.interval)
            log("done — go get your tickets. Exiting.")
            return 0

        time.sleep(args.interval + random.uniform(0, 2))

    log("max runtime reached without a trigger. Exiting.")
    send_push(
        args.ntfy_server,
        args.topic,
        f"Watcher stopped after its time limit with no on-sale change detected for {args.url}",
        title="ticket-watcher stopped",
        priority="low",
        tags="hourglass",
        timeout=args.request_timeout,
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        log("interrupted — exiting.")
        sys.exit(130)

#!/usr/bin/env python3
"""Update lottery.json from the lotteryresults.lk homepage latest-result cards.

Robust by design: if the fetch fails or too few cards parse, the existing
lottery.json is left untouched (exit 0) so the site keeps showing the last
good results. Only writes when the parsed draws actually changed.
"""
import html
import json
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

URL = "https://lotteryresults.lk/"
OUT = Path(__file__).resolve().parent.parent / "lottery.json"
COLOMBO = timezone(timedelta(hours=5, minutes=30))

# Known lottery names -> board. Used as a fallback when the section heading
# (Latest DLB/NLB Results) is not seen before a card.
KNOWN = {
    "Ada Kotipathi": "DLB", "Jaya Sampatha": "DLB", "Kapruka": "DLB",
    "Kotipathi Kapruka": "DLB", "Lagna Wasana": "DLB", "Sasiri": "DLB",
    "Shanida": "DLB", "Super Ball": "DLB", "Supiri Dhana Sampatha": "DLB",
    "Waasi": "DLB", "Raja Waasi": "DLB", "Dhana Sampatha": "DLB",
    "Mahajana Sampatha": "NLB", "Govisetha": "NLB", "Mega Power": "NLB",
    "Dhana Nidhanaya": "NLB", "Handahana": "NLB", "Ayubo": "NLB",
    "Ada Sampatha": "NLB", "Lagna Waasi": "NLB", "NLB Jaya": "NLB",
    "Suba-dawasak": "NLB", "Suba Dawasak": "NLB", "Jathika Sampatha": "NLB",
    "Sevana": "NLB", "Daruna": "NLB",
}
ZODIAC = {
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra",
    "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
}
MONTHS = {m: i + 1 for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
     "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}

DRAW_RE = re.compile(
    r"Draw\s*#?\s*(\d+)\s*[-–—·,]?\s*"
    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+"
    r"(\d{1,2}),?\s+(\d{4})", re.I)
DATE_RE = re.compile(
    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+"
    r"(\d{1,2}),?\s+(\d{4})", re.I)


def html_to_lines(page):
    # Keep image alt text (lottery names live there: alt="Ada Kotipathi logo").
    page = re.sub(r"<img[^>]*\balt=\"([^\"]*)\"[^>]*>", r"\n\1\n", page, flags=re.I)
    page = re.sub(r"<(script|style)\b.*?</\1>", "\n", page, flags=re.I | re.S)
    # Inline tags become spaces so "Draw <b>3219</b> Jan 1, 2027" stays one line.
    page = re.sub(r"</?(b|strong|span|a|em|i|small|sup|sub)\b[^>]*>", " ", page, flags=re.I)
    page = re.sub(r"<[^>]+>", "\n", page)
    page = html.unescape(page)
    lines = []
    for raw in page.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if line:
            lines.append(line)
    return lines


def clean_name(line):
    line = re.sub(r"\s+logo$", "", line.strip(), flags=re.I)
    return line.strip(" -–—·|")


def is_name_candidate(line):
    if not (2 <= len(line) <= 40):
        return False
    if re.search(r"\d", line):
        return False
    low = line.lower()
    bad = ("latest", "result", "winning", "draw", "watch", "search",
           "official", "source", "about", "replay", "stream", "covered",
           "updated", "independent", "verification", "details", "home")
    return not any(b in low for b in bad)


def parse(page):
    lines = html_to_lines(page)
    draws = []
    board = None
    i = 0
    while i < len(lines):
        line = lines[i]
        low = line.lower()
        if "latest dlb" in low or low == "dlb":
            board = "DLB"
        elif "latest nlb" in low or low == "nlb":
            board = "NLB"

        m = DRAW_RE.search(line)
        if not m:
            i += 1
            continue

        # Name: nearest candidate line above the Draw line.
        name = None
        for j in range(i - 1, max(-1, i - 5), -1):
            cand = clean_name(lines[j])
            if cand in KNOWN or is_name_candidate(cand):
                name = cand
                break
        if not name:
            i += 1
            continue

        draw_no = m.group(1)
        month = MONTHS[m.group(2).title()[:3]]
        date = "%04d-%02d-%02d" % (int(m.group(4)), month, int(m.group(3)))

        # Numbers/symbol: scan the next few lines until the next card starts.
        symbol = None
        numbers = []
        k = i + 1
        while k < len(lines) and k <= i + 7:
            nxt = lines[k]
            if DRAW_RE.search(nxt) or clean_name(nxt) in KNOWN:
                break
            if "latest dlb" in nxt.lower() or "latest nlb" in nxt.lower():
                break
            if re.search(r"(winning result|about this|additional details)", nxt, re.I):
                k += 1
                continue
            tokens = nxt.replace(",", " ").split()
            got = False
            for tok in tokens:
                tok = tok.strip("·|")
                if tok in ZODIAC:
                    symbol = tok
                    got = True
                elif re.fullmatch(r"[A-Z]", tok) and symbol is None and not numbers:
                    symbol = tok
                    got = True
                elif re.fullmatch(r"\d{1,2}", tok):
                    numbers.append(tok)
                    got = True
                elif re.fullmatch(r"[A-Z]", tok) and symbol is None:
                    symbol = tok
                    got = True
            if not got and numbers:
                break
            k += 1

        if numbers:
            draws.append({
                "board": KNOWN.get(name, board or ""),
                "name": name,
                "draw": draw_no,
                "date": date,
                "symbol": symbol,
                "numbers": numbers,
            })
        i = max(k, i + 1)

    # De-duplicate by board+name, keep first (latest) occurrence.
    seen, out = set(), []
    for d in draws:
        key = (d["board"], d["name"].lower())
        if key not in seen:
            seen.add(key)
            out.append(d)
    # DLB first, then NLB, preserving page order inside each board.
    out.sort(key=lambda d: 0 if d["board"] == "DLB" else 1)
    return out


def main():
    try:
        req = urllib.request.Request(URL, headers={
            "User-Agent": "lookads.lk lottery updater (+https://www.lookads.lk)"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            page = resp.read().decode("utf-8", "replace")
    except Exception as e:  # keep old data on any fetch failure
        print(f"fetch failed, keeping existing lottery.json: {e}")
        return 0

    draws = parse(page)
    if len(draws) < 8:
        print(f"only {len(draws)} draws parsed, keeping existing lottery.json")
        return 0

    old = {}
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:
            old = {}
    if old.get("draws") == draws:
        print(f"no change ({len(draws)} draws), lottery.json untouched")
        return 0

    data = {
        "updated_at": datetime.now(COLOMBO).isoformat(timespec="seconds"),
        "draw_date": max(d["date"] for d in draws),
        "source": URL,
        "official": {"DLB": "https://www.dlb.lk", "NLB": "https://www.nlb.lk"},
        "draws": draws,
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    print(f"wrote {len(draws)} draws to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

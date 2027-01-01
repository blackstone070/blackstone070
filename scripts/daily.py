"""Add today's market close and LeetCode progress to data/daily.csv and refresh the README."""

import csv
import json
import math
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "data" / "daily.csv"
README = ROOT / "README.md"
INDIA = timezone(timedelta(hours=5, minutes=30))
COLUMNS = ["date", "nifty50", "nifty50_change_pct", "nifty50_volatility_20d_pct", "sp500", "sp500_change_pct",
           "leetcode_solved", "leetcode_rating"]
QUERY = """query($u: String!) {
  matchedUser(username: $u) { contestBadge { name } submitStatsGlobal { acSubmissionNum { difficulty count } } }
  userContestRanking(username: $u) { rating topPercentage }
}"""


def index(symbol):
    """Last close, change from the day before, and yearly volatility from the last 20 daily moves."""
    import yfinance

    prices = yfinance.Ticker(symbol).history(period="3mo")["Close"].dropna()
    now = datetime.now(prices.index[-1].tzinfo)
    if prices.index[-1].date() == now.date() and now.hour < 17:
        prices = prices.iloc[:-1]  # the market may still be open, so this is not a close yet
    closes = [float(value) for value in prices]
    if len(closes) < 22:
        raise ValueError(f"not enough prices for {symbol}")
    moves = [math.log(b / a) for a, b in zip(closes[-21:], closes[-20:])]
    mean = sum(moves) / len(moves)
    spread = math.sqrt(sum((move - mean) ** 2 for move in moves) / (len(moves) - 1))
    return round(closes[-1], 2), round((closes[-1] / closes[-2] - 1) * 100, 2), round(spread * math.sqrt(252) * 100, 1)


def leetcode(user):
    request = urllib.request.Request(
        "https://leetcode.com/graphql", json.dumps({"query": QUERY, "variables": {"u": user}}).encode(),
        {"Content-Type": "application/json", "Referer": f"https://leetcode.com/u/{user}/", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)["data"]
    counts = {row["difficulty"]: row["count"] for row in data["matchedUser"]["submitStatsGlobal"]["acSubmissionNum"]}
    contest = data["userContestRanking"]
    return {"solved": counts["All"], "rating": round(contest["rating"]), "top": contest["topPercentage"],
            "badge": (data["matchedUser"]["contestBadge"] or {}).get("name")}


def attempt(job, *args):
    try:
        return job(*args)
    except Exception as error:  # one source being down must not stop the others
        print(f"{job.__name__}{args} is unavailable: {error!r}")
        return None


def long_date(day):
    return f"{day.day} {day:%B %Y}"


def refresh_readme(text, day, nifty, sp500, profile):
    if profile:
        badge = f'{profile["badge"]} badge earned, ' if profile["badge"] else ""
        line = (f'{badge}contest rating {profile["rating"]:,} (top {profile["top"]:g}%), '
                f'{profile["solved"]:,} problems solved')
        text = re.sub(r"(\[LeetCode\]\([^)]*\):\*\* ).*", lambda match: match[1] + line, text, count=1)
        text = re.sub(r"<sub>LeetCode figures as of .*?</sub>",
                      f"<sub>LeetCode figures as of {long_date(day)}.</sub>", text, count=1)
    parts = [f"{name} {value[0]:,.2f} ({value[1]:+.2f}%)" for name, value in (("Nifty 50", nifty), ("S&P 500", sp500))
             if value]
    if parts:
        volatility = f" Nifty 20-day volatility: {nifty[2]}%." if nifty else ""
        line = (f"<!-- daily --><sub>Latest market closes as of {long_date(day)}: {', '.join(parts)}.{volatility} "
                'Updated automatically, <a href="https://github.com/blackstone070/blackstone070/blob/main/data/daily.csv">'
                "history</a>.</sub><!-- /daily -->")
        block = re.compile(r"<!-- daily -->.*?<!-- /daily -->", re.S)
        text = block.sub(lambda _: line, text) if block.search(text) else text.rstrip("\n") + "\n\n" + line + "\n"
    return text


def save(day, nifty, sp500, profile):
    rows = []
    if LOG.exists():
        with LOG.open(newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
    values = [day.isoformat(), *(nifty or ("", "", "")), *((sp500 or ("", ""))[:2]),
              *((profile["solved"], profile["rating"]) if profile else ("", ""))]
    today = dict(zip(COLUMNS, values))
    if rows and rows[-1]["date"] == today["date"]:
        # A later run only fills what the first one could not get.
        rows[-1] = {key: rows[-1][key] or today[key] for key in COLUMNS}
    else:
        rows.append(today)
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    day = datetime.now(INDIA).date()
    nifty, sp500, profile = attempt(index, "^NSEI"), attempt(index, "^GSPC"), attempt(leetcode, "blackrock07")
    save(day, nifty, sp500, profile)
    README.write_text(refresh_readme(README.read_text("utf-8"), day, nifty, sp500, profile), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Is it time for another search? GitHub often skips or delays planned starts, so many are planned and the extra ones stop here."""
import json, os
from datetime import datetime
from zoneinfo import ZoneInfo


def due(now, last, event):
    """Searches started by hand always run. Planned ones: about every half hour by day, every hour at night."""
    if event != "schedule" or not last:
        return True
    return (now - datetime.strptime(last, "%Y-%m-%d %H:%M")).total_seconds() >= (20 if 7 <= now.hour else 50) * 60


if __name__ == "__main__":
    last = json.load(open("data/run.json")).get("finished") if os.path.exists("data/run.json") else None
    go = due(datetime.now(ZoneInfo("Europe/Madrid")).replace(tzinfo=None), last, os.environ.get("GITHUB_EVENT_NAME"))
    print("Last search:", last, "- start now:", go)
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        f.write(f"go={'yes' if go else 'no'}\n")

"""Instant phone alerts through the free ntfy app. Only public job details are sent."""
import os
from datetime import datetime
from zoneinfo import ZoneInfo
import requests


def send(topic, jobs):
    """One alert per new job (a single summary if there are many). Returns True when delivered."""
    if len(jobs) > 8:
        alerts = [dict(title=f"{len(jobs)} new jobs", message="\n".join(f"{j['title']} ({j['company']}, {j['city']})" for j in jobs[:15]))]
    else:
        alerts = [dict(title=("Best match: " if j["group"] == 1 else "New job: ") + j["title"], click=j["url"], priority=5 if j["group"] == 1 else 3,
                       message=" · ".join(filter(None, [j.get("place"), j["company"], j["city"], j["department"]])) + ("\nJobs by Adzuna" if "adzuna" in j["url"] else "")) for j in jobs]
    if datetime.now(ZoneInfo("Europe/Madrid")).hour < 7:      # at night: no sound, waiting on the screen in the morning
        alerts = [dict(a, priority=2) for a in alerts]
    try:
        for a in alerts:
            requests.post("https://ntfy.sh/", json=dict(topic=topic, **a), timeout=20).raise_for_status()
        return True
    except requests.RequestException as x:
        print("Alert not delivered, will try again next run:", type(x).__name__)      # never print the private topic name
        return False


def deliver(jobs):
    waiting = [j for j in jobs if j.get("alert")]
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if waiting and (not topic or send(topic, [j for j in waiting if j["status"] != "Closed"])):
        for j in waiting:
            del j["alert"]


def private(count):
    """New jobs from alert emails: only the number is sent, the details stay locked in the app."""
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if count and topic:
        send(topic, [dict(title=f"{count} from your job alerts", company="Open the app to see them", city="", department="", group=2, url="https://armenia110011.github.io/Spain-Jobs/")])


if __name__ == "__main__":      # test alert, started by hand
    t = os.environ.get("NTFY_TOPIC", "").strip()
    if not t:
        raise SystemExit("NTFY_TOPIC is not saved in GitHub Secrets yet")
    r = requests.post("https://ntfy.sh/", json=dict(topic=t, title="Your job alerts work", message="You will get a message like this when a new job is posted.", click="https://armenia110011.github.io/Spain-Jobs/"), timeout=20)
    print("ntfy answered", r.status_code)
    raise SystemExit(0 if r.ok else 1)

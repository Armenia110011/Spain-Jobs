"""Instant phone alerts through the free ntfy app. Only public job details are sent."""
import os
import requests


def send(topic, jobs):
    """One alert per new job (a single summary if there are many). Returns True when delivered."""
    if len(jobs) > 8:
        alerts = [dict(title=f"{len(jobs)} new jobs", message="\n".join(f"{j['title']} ({j['company']}, {j['city']})" for j in jobs[:15]))]
    else:
        alerts = [dict(title=("Best match: " if j["group"] == 1 else "New job: ") + j["title"], click=j["url"], priority=5 if j["group"] == 1 else 3,
                       message=" · ".join(filter(None, [j.get("place"), j["company"], j["city"], j["department"]])) + ("\nJobs by Adzuna" if "adzuna" in j["url"] else "")) for j in jobs]
    try:
        for a in alerts:
            requests.post("https://ntfy.sh/", json=dict(topic=topic, **a), timeout=20).raise_for_status()
        return True
    except requests.RequestException as x:
        print("Alert not delivered, will try again next run:", type(x).__name__)      # never print the private topic name
        return False


def deliver(jobs):
    waiting = [j for j in jobs if j.get("alert")]
    topic = os.environ.get("NTFY_TOPIC")
    if waiting and (not topic or send(topic, [j for j in waiting if j["status"] != "Closed"])):
        for j in waiting:
            del j["alert"]

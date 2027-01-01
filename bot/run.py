"""The daily run: collect, filter, merge, compare with yesterday, save."""
import json, os, re, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo
import yaml
from . import sources
from .net import Blocked
from .rules import norm, city, level, department, group

GROUPS = {1: "Best match", 2: "Other F&B management", 3: "All other departments", 4: "To review"}


def read(e, cfg):
    try:
        return e, sources.READERS[e["read"]](e["id"], {**cfg, "employer": e}), None, False
    except Blocked as x:
        return e, [], str(x), True
    except sources.net.requests.RequestException as x:
        code = getattr(x.response, "status_code", None)
        return e, [], f"site answered with error {code}" if code else "site could not be reached", False
    except Exception as x:
        return e, [], f"{type(x).__name__}: {str(x)[:160]}", False


def key(employer, title, c):
    return f"{norm(employer)}|{norm(title)}|{c}"


def place(r, e):
    """The hotel or restaurant name, when the page gives one and the title does not already say it."""
    m = re.search(r"-in-(.+?)-(?:madrid|barcelona)-spain-jid", r["url"])     # Accor puts the hotel in the address
    p = m.group(1).replace("-", " ").title() if m else r.get("place") or ""
    return "" if not p or len(p) > 60 or norm(p) in norm(r["title"] + " " + e["name"]) else p


def merge(old, results, cfg, today):
    """old: {key: job}. Returns the new {key: job} and the list of sources that failed."""
    found, ok, failed = {}, set(), []
    for e, raw, err, blocked in results:
        sid = f"{e['read']}:{e['id']}"
        had = sum(1 for j in old.values() if j["status"] != "Closed" and sid in j["sources"])
        if not err and not raw and had >= 3:
            err = "suddenly empty; jobs kept open until checked again"
        if err:
            failed.append(dict(name=e["name"], source=sid, error=err, blocked=blocked))
            continue
        ok.add(sid)
        for r in raw:
            c = city(r["location"], cfg)
            lvl = level(r["title"], cfg) if c else None
            if not lvl:
                continue
            emp = r["employer"] or e["name"]
            k = key(emp, r["title"], c)
            kind = e.get("type", "")
            dep = department(r["title"], cfg, kind)
            if dep in cfg["hide_departments"]:
                continue
            j = found.setdefault(k, dict(title=r["title"], company=emp, group_name=e["name"], city=c, level=lvl, department=dep,
                 employer_type=e.get("type", "not confirmed"), stars=e.get("stars", "not confirmed"), michelin=e.get("michelin", "not confirmed"),
                 luxury=bool(e.get("luxury")), group=group(r["title"], lvl, dep, cfg, kind), posted=r["posted"], place=place(r, e), url=r["url"], sources=[], links=[]))
            if r["url"] not in j["links"]:
                j["links"].append(r["url"])
            if sid not in j["sources"]:
                j["sources"].append(sid)
            if j["url"].find("adzuna") >= 0 and "adzuna" not in r["url"]:
                j["url"] = r["url"]          # prefer the official page
    out = {}
    for k, j in found.items():
        o = old.get(k)
        fresh = not o or o["status"] == "Closed"
        j["first_seen"] = today if fresh else o["first_seen"]
        j["last_seen"] = today
        j["status"] = "New" if j["first_seen"] == today else "Open"
        out[k] = j
    for k, o in old.items():
        if k in out:
            continue
        if not level(o["title"], cfg) or department(o["title"], cfg, o["employer_type"]) in cfg["hide_departments"]:
            continue        # the settings changed and no longer want this job: remove it, do not call it closed
        o = dict(o)
        if o["status"] != "Closed":
            days = (datetime.fromisoformat(today) - datetime.fromisoformat(o["last_seen"])).days
            # close only if every source that showed it was read fine today (Adzuna: after 3 missed days)
            if all(s in ok and (not s.startswith("adzuna") or days >= 3) for s in o["sources"]):
                o["status"], o["closed_on"] = "Closed", today
            elif o["first_seen"] != today:
                o["status"] = "Open"
        out[k] = o
    return out, failed


def order(j):
    return (j["group"], not j["luxury"], j["first_seen"] != j["last_seen"], j["company"].lower(), j["title"])


def listing(jobs, run):
    esc = lambda s: re.sub(r"([|\[\]<>*_`])", r"\\\1", str(s))
    live = sorted((j for j in jobs if j["status"] != "Closed"), key=order)
    out = ["# Hospitality management jobs: Madrid and Barcelona", "",
           f"Last run: {run['finished']} (Madrid time). **{len(live)} open jobs**, {run['new']} new today. "
           f"Employers connected: {run['connected']}. Failed today: {len(run['failed'])}. Check yourself: {len(run['check_yourself'])}.", "",
           "Tap a title to open the page where you apply. Stars and Michelin: not confirmed unless shown.", ""]
    for g, name in GROUPS.items():
        js = [j for j in live if j["group"] == g]
        out += [f"## {name} ({len(js)})", ""]
        for j in js:
            bits = [esc(j["company"]), j["city"], j["level"], j["department"]] + (["**NEW**"] if j["status"] == "New" else []) + (["Jobs by Adzuna"] if "adzuna" in j["url"] else [])
            out.append(f"- [{esc(j['title'])}]({j['url']})  \n  {' · '.join(bits)}")
        out.append("" if js else "None open today.\n")
    if run["failed"]:
        out += ["## Failed today (their jobs are not closed)", ""] + [f"- {esc(f['name'])}: {esc(f['error'])}" for f in run["failed"]]
    out += ["", "## Check yourself", ""] + [f"- [{esc(e['name'])}]({e['check_yourself']}): {esc(e['why'])}" for e in run["check_yourself"]]
    return "\n".join(out) + "\n"


def page(jobs, run, market):
    """The phone page. Everything it needs is inside one file."""
    keep = ("title", "place", "company", "city", "level", "department", "group", "url", "status", "first_seen")
    data = dict(jobs=[{k: j.get(k, "") for k in keep} for j in sorted(jobs, key=order) if j["status"] != "Closed"], finished=run["finished"],
                check=[dict(name=e["name"], url=e["check_yourself"], why=e["why"]) for e in run["check_yourself"]]
                + [dict(name=f["name"], url="https://" + f["source"].split(":", 1)[1], why="could not be read today: " + f["error"]) for f in run["failed"] if f["blocked"]], missing=market, groups=GROUPS)
    return open("bot/page.html").read().replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))


def main():
    cfg = yaml.safe_load(open("settings.yml"))
    employers = yaml.safe_load(open("employers.yml"))
    if os.environ.get("ADZUNA_APP_ID") and os.environ.get("ADZUNA_APP_KEY"):
        employers.append(dict(name="Adzuna", type="not confirmed", read="adzuna", id="es"))
    manual = [e for e in employers if "check_yourself" in e]
    employers = [e for e in employers if "read" in e]
    now = datetime.now(ZoneInfo("Europe/Madrid"))
    today = now.date().isoformat()
    old = {}
    if os.path.exists("data/jobs.json"):
        old = {key(j["company"], j["title"], j["city"]): j for j in json.load(open("data/jobs.json"))}
    with ThreadPoolExecutor(12) as ex:
        results = list(ex.map(lambda e: read(e, cfg), employers))
    for e, raw, err, _ in results:
        print(f"{e['name']:<36}{err or str(len(raw)) + ' jobs read'}")
    merged, failed = merge(old, results, cfg, today)
    jobs = sorted(merged.values(), key=order)
    run = dict(finished=datetime.now(ZoneInfo("Europe/Madrid")).strftime("%Y-%m-%d %H:%M"), started_by=os.environ.get("GITHUB_EVENT_NAME", "manual"),
               connected=len(employers) - len(failed), failed=failed, check_yourself=manual, read={f"{e['read']}:{e['id']}": len(r) for e, r, x, _ in results if not x},
               open=sum(j["status"] != "Closed" for j in jobs), new=sum(j["status"] == "New" for j in jobs),
               closed_today=sum(j.get("closed_on") == today and j["status"] == "Closed" for j in jobs),
               groups={GROUPS[g]: sum(j["group"] == g and j["status"] != "Closed" for j in jobs) for g in GROUPS})
    os.makedirs("data", exist_ok=True)
    json.dump(jobs, open("data/jobs.json", "w"), ensure_ascii=False, indent=1)
    json.dump(run, open("data/run.json", "w"), ensure_ascii=False, indent=1)
    with open("data/history.csv", "a") as f:
        f.write(f"{run['finished']},{run['started_by']},{run['connected']},{len(failed)},{run['open']},{run['new']},{run['closed_today']}\n")
    os.makedirs("docs", exist_ok=True)
    open("docs/index.html", "w").write(page(jobs, run, yaml.safe_load(open("market.yml"))))
    open("JOBS.md", "w").write(listing(jobs, run))
    print(json.dumps({k: run[k] for k in ("connected", "open", "new", "closed_today", "groups")}))
    if not run["connected"]:
        sys.exit("No source could be read")


if __name__ == "__main__":
    main()

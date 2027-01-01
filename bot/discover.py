"""Used when growing the list: visits each candidate's official site, finds its careers page,
and detects which job system it uses. Writes data/discovery.json. Not part of the daily run."""
import csv, glob, html, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor, wait
from urllib.parse import urljoin, urlsplit
import yaml
from . import net
from .rules import level

CFG = yaml.safe_load(open("settings.yml"))

SYSTEMS = {
    "teamtailor": r"([\w-]+)\.teamtailor\.com", "factorial": r"([\w-]+)\.factorial(?:hr)?\.(?:es|com)", "viterbit": r"([\w-]+)\.viterbit\.site", "smartrecruiters": r"(?:jobs|careers)\.smartrecruiters\.com/(?:\?company=)?([\w-]+)",
    "greenhouse": r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board(?:/js)?\?for=)?([\w-]+)", "workable": r"apply\.workable\.com/([\w-]+)", "recruitee": r"([\w-]+)\.recruitee\.com",
    "personio": r"([\w-]+)\.jobs\.personio\.\w+", "lever": r"jobs\.(?:eu\.)?lever\.co/([\w-]+)", "join": r"join\.com/companies/([\w-]+)", "careerspage": r"careers-page\.com/([\w-]+)", "harri": r"(harri\.com/[\w-]+)", "ashby": r"jobs\.ashbyhq\.com/([\w-]+)", "bamboo": r"([\w-]+)\.bamboohr\.com", "pinpoint": r"([\w-]+)\.pinpointhq\.com",
    "bizneo": r"([\w-]+\.(?:careers\.ats\.bizneo\.cloud|bizneohr\.com|jobs\.bizneo\.com))", "talentclue": r"([\w-]+)\.talentclue\.com", "epreselec": r"([\w-]+)\.epreselec\.com", "workday": r"([\w-]+\.wd\d+\.myworkdayjobs\.com/[\w/-]+)",
    "successfactors": r"([\w.-]+\.successfactors\.\w+)", "oracle": r"([\w.-]+\.oraclecloud\.com)", "icims": r"([\w-]+\.icims\.com)", "sesame": r"([\w.-]+\.sesametime\.com/[\w/-]+)", "kenjo": r"([\w-]+\.kenjo\.io)", "infojobs": r"(infojobs\.net/[\w/.-]+)", "hosco": r"(hosco\.com/[\w/.-]+)", "turijobs": r"(turijobs\.com/[\w/.-]+)", "jobtoday": r"(jobtoday\.com/[\w/.-]+)"}
IGNORE = {"www", "api", "app", "cdn", "assets", "assets-aws", "careers-analytics", "scripts", "career", "careers", "help", "blog", "images", "scripts", "tt", "embed", "static", "jobs", "support", "j", "js"}
WORDS = r"trabaja|empleo|career|jobs?\b|talent|join|unete|únete|work.with|vacan|equipo|recruit|people|treballa"


def detect(text):
    text = LONG.sub(" ", text)
    hits = {"teamtailor-own-domain": "yes"} if "teamtailor-cdn.com" in text else {"viterbit-own-domain": "yes"} if "viterbit" in text and "vb-job" in text else {"bizneo-own-domain": "yes"} if "assets.bizneo.com" in text else {}
    for s, p in SYSTEMS.items():
        ids = [x for x in re.findall(p, text, re.I) if x.lower() not in IGNORE]
        if ids:
            hits[s] = max(set(ids), key=ids.count)
    return hits


LONG = re.compile(r"[\w+/=%-]{200,}")       # embedded pictures and code: slow to search and useless here
BOX = {"Madrid": (40.33, -3.84, 40.52, -3.55), "Barcelona": (41.32, 2.05, 41.47, 2.23)}
AREAS = {"Madrid": "madrid", "Barcelona": "cataluna"}


def places(city):
    """Hotels, restaurants, bars, clubs and caterers with a website, from the OpenStreetMap download by Geofabrik."""
    raw, small, out = f"{city}.osm.pbf", f"{city}-small.osm.pbf", f"{city}.geojsonseq"
    subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", raw, f"https://download.geofabrik.de/europe/spain/{AREAS[city]}-latest.osm.pbf"], check=True)
    subprocess.run(["osmium", "tags-filter", "-O", "-o", small, raw, "nwr/tourism=hotel,apartment,hostel,guest_house", "nwr/amenity=restaurant,bar,nightclub,casino,events_venue", "nwr/craft=caterer"], check=True)
    subprocess.run(["osmium", "export", "-O", "-f", "geojsonseq", "-o", out, small], check=True)
    for line in open(out, encoding="utf-8"):
        f = json.loads(line.strip("\x1e\n"))
        t, c = f["properties"], f["geometry"]["coordinates"]
        while isinstance(c[0], list):
            c = c[0]
        s, w, n, e = BOX[city]
        if s < c[1] < n and w < c[0] < e and (t.get("website") or t.get("contact:website")):
            yield t


def from_map():
    sites = {}
    for city in BOX:
        for t in places(city):
            u = (t.get("website") or t.get("contact:website")).split(";")[0].strip()
            u = u if u.startswith("http") else "https://" + u
            try:
                host = urlsplit(u).netloc.lower().removeprefix("www.")
            except ValueError:
                continue
            if "." not in host or re.search(r"facebook|instagram|google|booking|tripadvisor|thefork|eltenedor|linktr|whatsapp|twitter|airbnb", host):
                continue
            kind = "Hotel" if t.get("tourism") in ("hotel", "apartment", "hostel", "guest_house") else "Restaurant" if t.get("amenity") == "restaurant" else "Catering" if t.get("craft") else "Bar or club"
            s = sites.setdefault(host, dict(name=t.get("name", host), type=kind, site=f"{urlsplit(u).scheme}://{urlsplit(u).netloc}/", city=set(), places=0, stars=""))
            s["city"].add(city); s["places"] += 1; s["stars"] = s["stars"] or t.get("stars", "")
    for s in sites.values():
        s["city"] = " + ".join(sorted(s["city"]))
    return list(sites.values())


def manager_titles(text, cfg):
    """Link texts and headings that look like a management job."""
    text = LONG.sub(" ", text)
    found = {html.unescape(re.sub(r"\s+", " ", re.sub("<.*?>", " ", x))).strip() for _, x in re.findall(r"<(a|h[1-5]|strong|summary)\b[^>]*>(.*?)</\1>", text, re.S)}
    return sorted(x for x in found if 5 < len(x) < 90 and level(x, cfg) not in (None, "To review"))[:12]


def check(c):
    out = dict(c)
    try:
        r = net.get(c["site"])
        r_text = LONG.sub(" ", r.text)
        t = re.search(r"<title[^>]*>(.*?)</title>", r_text, re.S | re.I)
        out.update(final=r.url, title=html.unescape(t.group(1)).strip()[:90] if t else "", systems=detect(r.text + r.url))
        links = []
        for h, label in re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', r_text, re.S | re.I):
            u = urljoin(r.url, html.unescape(h)).split("#")[0]
            score = len(re.findall(WORDS, h + " " + re.sub("<.*?>", "", label), re.I))
            if score and u.startswith("http") and not re.search(r"linkedin|facebook|instagram|\.pdf", u):
                links.append((-score, u))
        links = list(dict.fromkeys(u for _, u in sorted(links)))[:3]
        out["careers"] = links
        for u in links:
            try:
                p = net.get(u)
                out["systems"] |= detect(p.text + p.url)
                if "JobPosting" in p.text:
                    out["jsonld"] = u
                out["titles"] = sorted(set(out.get("titles", []) + manager_titles(p.text, CFG)))[:15]
                n = len(set(re.findall(r'href=["\']([^"\']*(?:/job|/oferta|/empleo|/vacan|/position)[^"\']*)', p.text, re.I)))
                out.setdefault("job_links", {})[p.url] = n
            except Exception as x:
                out.setdefault("errors", []).append(f"{u}: {str(x)[:100]}")
    except Exception as x:
        out["error"] = f"{type(x).__name__}: {str(x)[:140]}"
    return out


def safe(c):
    try:
        return check(c)
    except Exception as x:          # one odd website must not stop the whole check
        return dict(c, error=type(x).__name__)


def everything():
    todo = from_map()
    hosts = {urlsplit(t["site"]).netloc.removeprefix("www.") for t in todo}
    return todo + [dict(c) for c in csv.DictReader(open("candidates.csv"), delimiter="|") if urlsplit(c["site"]).netloc.removeprefix("www.") not in hosts]


def part(k, of, minutes=14):
    """Check one share of the sites. Whatever is done when the time is up gets saved."""
    net.TIMEOUT, net.LIMIT = 10, 1_500_000
    todo = json.load(open("places.json"))[k::of]
    ex = ThreadPoolExecutor(40)
    jobs = {ex.submit(safe, c): c for c in todo}
    done, late = wait(jobs, timeout=minutes * 60)
    res = [f.result() for f in done] + [dict(jobs[f], error="no time") for f in late]
    json.dump(res, open(f"part-{k}.json", "w"), ensure_ascii=False)
    print(len(todo), "sites,", len(late), "not finished in time", flush=True)
    os._exit(0)          # do not wait for sites that hang


def join():
    res = [r for f in sorted(glob.glob("parts/**/part-*.json", recursive=True)) for r in json.load(open(f))]
    useful = [r for r in res if r.get("systems") or r.get("jsonld") or r.get("titles")]
    slim = lambda r: {k: r[k] for k in ("name", "type", "city", "places", "stars", "site", "systems", "careers", "jsonld", "titles") if r.get(k)}
    json.dump([slim(r) for r in useful], open("data/discovery.json", "w"), ensure_ascii=False, indent=1)
    json.dump([[r["name"], r["type"], r.get("city", ""), r.get("places", 1), r.get("stars", ""), r["site"], (r.get("careers") or [""])[0], "error" in r] for r in res], open("data/all_sites.json", "w"), ensure_ascii=False, indent=0)
    print(len(res), "sites,", sum("error" in r for r in res), "not reachable or closed to bots,", len(useful), "with a job system or job titles")


if __name__ == "__main__":
    if sys.argv[1] == "list":
        todo = everything()
        json.dump(todo, open("places.json", "w"), ensure_ascii=False)
        print(len(todo), "official sites to check")
    elif sys.argv[1] == "join":
        join()
    else:
        part(int(sys.argv[1]), int(sys.argv[2]))

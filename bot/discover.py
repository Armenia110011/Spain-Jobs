"""Used when growing the list: visits each candidate's official site, finds its careers page,
and detects which job system it uses. Writes data/discovery.json. Not part of the daily run."""
import csv, html, json, re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit
from . import net

SYSTEMS = {
    "teamtailor": r"([\w-]+)\.teamtailor\.com", "factorial": r"([\w-]+)\.factorial(?:hr)?\.(?:es|com)", "smartrecruiters": r"(?:jobs|careers)\.smartrecruiters\.com/(?:\?company=)?([\w-]+)",
    "greenhouse": r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board(?:/js)?\?for=)?([\w-]+)", "workable": r"apply\.workable\.com/([\w-]+)", "recruitee": r"([\w-]+)\.recruitee\.com",
    "personio": r"([\w-]+)\.jobs\.personio\.\w+", "lever": r"jobs\.(?:eu\.)?lever\.co/([\w-]+)", "join": r"join\.com/companies/([\w-]+)",
    "bizneo": r"([\w.-]+\.bizneo(?:hr)?\.com|[\w-]+\.jobs\.bizneo\.com)", "talentclue": r"([\w-]+)\.talentclue\.com", "epreselec": r"([\w-]+)\.epreselec\.com", "workday": r"([\w-]+\.wd\d+\.myworkdayjobs\.com/[\w/-]+)",
    "successfactors": r"([\w.-]+\.successfactors\.\w+)", "oracle": r"([\w.-]+\.oraclecloud\.com)", "icims": r"([\w-]+\.icims\.com)", "infojobs": r"(infojobs\.net/[\w/.-]+)", "hosco": r"(hosco\.com/[\w/.-]+)", "turijobs": r"(turijobs\.com/[\w/.-]+)", "linkedin": r"(linkedin\.com/company/[\w%-]+/jobs)"}
IGNORE = {"www", "api", "app", "cdn", "assets", "career", "careers", "help", "blog", "images", "scripts", "tt", "embed", "static", "jobs", "support", "j", "js"}
WORDS = r"trabaja|empleo|career|jobs?\b|talent|join|unete|únete|work.with|vacan|equipo|recruit|people|treballa"


def detect(text):
    hits = {}
    for s, p in SYSTEMS.items():
        ids = [x for x in re.findall(p, text, re.I) if x.lower() not in IGNORE]
        if ids:
            hits[s] = max(set(ids), key=ids.count)
    return hits


def check(c):
    out = dict(name=c["name"], type=c["type"], site=c["site"])
    try:
        r = net.get(c["site"])
        t = re.search(r"<title[^>]*>(.*?)</title>", r.text, re.S | re.I)
        out.update(final=r.url, title=html.unescape(t.group(1)).strip()[:90] if t else "", systems=detect(r.text + r.url))
        links = []
        for h, label in re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', r.text, re.S | re.I):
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
                n = len(set(re.findall(r'href=["\']([^"\']*(?:/job|/oferta|/empleo|/vacan|/position)[^"\']*)', p.text, re.I)))
                out.setdefault("job_links", {})[p.url] = n
            except Exception as x:
                out.setdefault("errors", []).append(f"{u}: {str(x)[:100]}")
    except Exception as x:
        out["error"] = f"{type(x).__name__}: {str(x)[:140]}"
    return out


if __name__ == "__main__":
    with ThreadPoolExecutor(24) as ex:
        res = list(ex.map(check, csv.DictReader(open("candidates.csv"), delimiter="|")))
    json.dump(res, open("data/discovery.json", "w"), ensure_ascii=False, indent=1)
    print(len(res), "checked;", sum("error" in r for r in res), "sites not reachable")

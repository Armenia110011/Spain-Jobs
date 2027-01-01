"""One small reader per type of careers page. Each returns a list of raw jobs:
{title, location, url, posted, employer?}. Any problem raises, so jobs are never wrongly closed."""
import gzip, html, json, os, re
import xml.etree.ElementTree as ET
from datetime import date
from urllib.parse import urljoin, urlsplit, unquote
from . import net
from .rules import level, norm

MAX_PAGES = 120     # most new job pages opened for one employer in one run
PAGES = {}          # job pages already read, so they are not opened again on every run
TODAY = date.today()


def clean(t):
    t = re.sub("[\u200d\ufe0f\u2600-\u27bf\U0001f000-\U0001faff]", "", html.unescape(t or ""))     # no emojis
    return re.sub(r"\s+", " ", re.sub(r"\|\s*(?=\|)", "", t)).strip(" |-")


def job(title, location, url, posted="", employer=None, place=""):
    return dict(title=clean(title), location=(location or "").strip(),
                url=url, posted=(posted or "")[:25], employer=employer, place=clean(place))


def greenhouse(i, _):
    d = net.get(f"https://boards-api.greenhouse.io/v1/boards/{i}/jobs").json()
    return [job(j["title"], j["location"]["name"], j["absolute_url"], j.get("first_published") or "") for j in d["jobs"]]


def smartrecruiters(i, _):
    out, off = [], 0
    while True:
        d = net.get(f"https://api.smartrecruiters.com/v1/companies/{i}/postings?country=es&limit=100&offset={off}").json()
        for j in d["content"]:
            l = j.get("location") or {}
            out.append(job(j["name"], ", ".join(filter(None, [l.get("city"), l.get("region"), l.get("country")])),
                           f"https://jobs.smartrecruiters.com/{i}/{j['id']}", j.get("releasedDate")))
        off += 100
        if off >= d["totalFound"]:
            return out


def teamtailor(i, _):
    out, seen, off = [], set(), 0
    host = i if "." in i else i + ".teamtailor.com"
    while True:
        text = net.get(f"https://{host}/jobs.rss?per_page=100&offset={off}").text
        if "<!ENTITY" in text:
            raise ValueError("unexpected feed")
        new = 0
        for it in ET.fromstring(text).iter("item"):
            link = it.findtext("link")
            if link in seen:
                continue
            seen.add(link); new += 1
            loc = [e.text.strip() for e in it.iter() if e.tag.split("}")[-1] in ("city", "country") and e.text and e.text.strip()]
            out.append(job(it.findtext("title"), ", ".join(loc), link, it.findtext("pubDate")))
        off += 100
        if new < 100:
            return out


def recruitee(i, _):
    d = net.get(f"https://{i}.recruitee.com/api/offers/").json()
    return [job(j["title"], j.get("location") or f"{j.get('city')}, {j.get('country')}", j["careers_url"], j.get("published_at") or j.get("created_at")) for j in d["offers"]]


def workable(i, _):
    d = net.get(f"https://apply.workable.com/api/v1/widget/accounts/{i}").json()
    return [job(j["title"], f"{j.get('city')}, {j.get('country')}", j.get("url") or j["shortlink"], j.get("published_on")) for j in d["jobs"]]


def personio(i, _):
    base = f"https://{i}.jobs.personio.com"
    root = ET.fromstring(net.get(base + "/xml").content)
    return [job(p.findtext("name"), ", ".join(o.text or "" for o in p.iter("office")), f"{base}/job/{p.findtext('id')}", p.findtext("createdAt")) for p in root.iter("position")]


def lever(i, _):
    d = net.get(f"https://api.lever.co/v0/postings/{i}?mode=json").json()
    return [job(j["text"], (j.get("categories") or {}).get("location"), j["hostedUrl"]) for j in d]


# ---- pages that describe each job with the standard "JobPosting" label ----
def postings(text):
    for m in re.finditer(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', text, re.S | re.I):
        try:
            d = json.loads(m.group(1).strip(), strict=False)
        except ValueError:
            continue
        stack = [d]
        while stack:
            x = stack.pop()
            if isinstance(x, list):
                stack += x
            elif isinstance(x, dict):
                t = x.get("@type")
                if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
                    yield x
                elif "@graph" in x:
                    stack.append(x["@graph"])


def where(p):
    ls = p.get("jobLocation") or []
    out = []
    for l in ls if isinstance(ls, list) else [ls]:
        a = l.get("address") if isinstance(l, dict) else l
        if isinstance(a, dict):
            c = a.get("addressCountry")
            out += [a.get("addressLocality"), a.get("addressRegion"), c.get("name") if isinstance(c, dict) else c]
        elif a:
            out.append(str(a))
    return ", ".join(str(x) for x in out if x)


def understand(u, text, simple):
    """Turn one job page into a job. simple: plain sites with no JobPosting label, so use the page heading."""
    p = next(postings(text), None)
    if p:
        org = p.get("hiringOrganization")
        return job(p.get("title"), where(p), u, str(p.get("datePosted") or ""), place=str(org.get("name") or "") if isinstance(org, dict) else "")
    path = unquote(urlsplit(u).path).replace("-", " ")
    t = re.search(r'itemprop="title"[^>]*>([^<]+)', text)
    if t:                       # older label style: the city is in the page address
        return job(t.group(1), path, u)
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", text, re.S) or re.search(r"<title>[^<|]*\|([^<]+)</title>", text)
    if simple and h1:
        city = re.findall(r">\s*(Madrid|Barcelona)\s*<", text)[:1]
        return job(re.sub("<.*?>", " ", h1.group(1)), ", ".join([path] + city), u)


def details(urls, simple=False):
    """Read every job page not already remembered."""
    known = {u: PAGES[u] for u in urls if u in PAGES and (TODAY - date.fromisoformat(PAGES[u]["read"])).days < 7}
    if len(urls) - len(known) > MAX_PAGES:
        raise ValueError(f"{len(urls)} job pages, more than the safety limit")
    out, missing = [known[u]["job"] for u in urls if u in known], 0
    for u in urls:
        if u in known:
            continue
        try:
            text = net.get(u).text
        except net.requests.HTTPError as e:
            if e.response.status_code in (404, 410):
                continue
            raise
        j = understand(u, text, simple)
        if not j:
            missing += 1
            continue
        PAGES[u] = dict(read=TODAY.isoformat(), job=j)
        out.append(j)
    if missing:
        raise ValueError(f"{missing} of {len(urls)} job pages could not be understood")
    return out


def linked(page, pattern, cfg=None):
    text = net.get(page).text
    urls = {urljoin(page, html.unescape(h)).split("#")[0].split("?")[0] for h in re.findall(r'href=["\']([^"\']+)', text)}
    urls = sorted(u for u in urls if re.search(pattern, u))
    if not urls and not re.search(r"no (hay|tenemos|open|current)|sin ofertas|0 (jobs|ofertas)|no jobs|próximamente|actualmente no", text, re.I):
        raise ValueError("no job links found on the careers page")
    return details(not_junior(urls, cfg) if cfg else urls, bool(cfg and cfg["employer"].get("simple")))


def links(i, cfg):
    """A careers page that links to one page per job. pages: how many list pages to follow."""
    e, out = cfg["employer"], {}
    for n in range(1, e.get("pages", 1) + 1):
        found = linked(e["page"] + (f"?page={n}" if n > 1 else ""), e["pattern"], cfg)
        new = [j for j in found if j["url"] not in out]
        out.update((j["url"], j) for j in new)
        if not new:
            break
    return list(out.values())


def factorial(i, _):
    """Title and city are both on the list page, so one visit is enough."""
    text = net.get(f"https://{i}.factorial.es/").text
    out = []
    for block in re.findall(r"<li class=['\"]job-offer-item.*?</li>", text, re.S):
        u = re.search(r"data-job-postings-url=['\"]([^'\"]+)", block)
        loc = re.search(r"data-location-key=['\"]([^'\"]*)", block)
        t = re.search(r"factorial__headingFontFamily[^>]*>(.*?)<", block, re.S)
        if not u:
            continue        # "send us your CV" box, not a real job
        if not (loc and t):
            raise ValueError("the page layout changed")
        out.append(job(t.group(1), loc.group(1).replace("city:", ""), u.group(1)))
    if not out and "/job_posting/" in text:
        raise ValueError("the page layout changed")
    return out


def join(i, _):
    return linked(f"https://join.com/companies/{i}", rf"/companies/{i}/\d+-")


def read_maps(todo, only=""):
    """All page addresses listed in a site map (and the maps it points to)."""
    urls, read, todo = set(), 0, list(todo)
    while todo:
        read += 1
        if read > 60:
            raise ValueError("site map too large")
        r = net.get(todo.pop(0))
        root = ET.fromstring(gzip.decompress(r.content) if r.content[:2] == b"\x1f\x8b" else r.content)
        locs = [e.text.strip() for e in root.iter() if e.tag.split("}")[-1] == "loc" and e.text]
        if root.tag.endswith("sitemapindex"):
            todo += [l for l in locs if re.search(only, l)]
        else:
            urls |= set(locs)
    return urls


def not_junior(urls, cfg):
    return [u for u in sorted(urls) if level(re.sub(r"[-_/]+", " ", unquote(urlsplit(u).path)), cfg)]


def one_language(urls):
    """Big chains list each job once per language. Keep one: English or Spanish first."""
    rank = lambda u: (not re.search(r"://[^/]+/(global/en/|us/en/)?jobs?/|://[^/]+/[^/]+/job/", u), "/es/" not in u, len(u), u)
    best = {}
    for u in sorted(urls, key=rank):
        ids = re.findall(r"\d{5,}", u)
        best.setdefault(ids[-1] if ids else u, u)
    return set(best.values())


def sitemap(i, cfg):
    """Big careers sites: read the site's own map, open only Madrid/Barcelona pages that are not junior jobs."""
    start = cfg["employer"].get("map")
    todo = [start] if start else [t for t in (net.robots(f"https://{i}/").site_maps() or [f"https://{i}/sitemap.xml"]) if urlsplit(t).netloc == i]
    urls = {u for u in read_maps(todo, cfg["employer"].get("only", "")) if re.search(r"/jobs?/|/oferta/", u) and re.search("madrid|barcelona" + cfg["employer"].get("also", ""), norm(unquote(u)))}
    if not urls:
        raise ValueError("site map lists no Madrid or Barcelona job pages the bot can recognise")
    return details(not_junior(one_language(urls), cfg), cfg["employer"].get("simple"))


def viterbit(i, cfg):
    base = f"https://{i}/" if "." in i else f"https://{i}.viterbit.site/"
    urls = {u for u in read_maps([base + "sitemap.xml"]) if re.search(r"-[\w-]{12}/$", u)}
    if "agency" in cfg["employer"].get("type", ""):         # agencies fill every kind of job: open only the hospitality ones
        urls = {u for u in urls if re.search(r"maitre|sala\b|sala-|restaura|hotel|f-?b-|food|\bbar-|evento|banquet|recepci|catering|hostel|sumiller", u)}
    return details(not_junior(urls, cfg))


def pinpoint(i, _):
    out = []
    for p in net.get(f"https://{i}.pinpointhq.com/postings.json").json()["data"]:
        l = p.get("location") or {}
        out.append(job(p["title"], ", ".join(str(l[k]) for k in ("city", "name", "province") if l.get(k)), p["url"]))
    return out


def adzuna(_, cfg):
    """Every hour: just the newest hospitality ads. Once a day: the full list of searches."""
    c, out = cfg["adzuna"], {}
    if cfg["adzuna_full"]:
        plan = [(city, dict(what=q, max_days_old=c["days_old"]), c["pages_per_search"]) for city in cfg["cities"] for q in c["searches"]]
    else:
        plan = [(city, dict(category="hospitality-catering-jobs", max_days_old=2, sort_by="date"), 1) for city in cfg["cities"]]
    for city, extra, pages in plan:
        for page in range(1, pages + 1):
            try:
                r = net.requests.get(f"https://api.adzuna.com/v1/api/jobs/es/search/{page}", timeout=30, params=dict(
                    app_id=os.environ["ADZUNA_APP_ID"], app_key=os.environ["ADZUNA_APP_KEY"], where=city, distance=10, results_per_page=50, **extra))
            except net.requests.RequestException as e:
                raise ValueError(f"Adzuna: {type(e).__name__}") from None   # never print the address: it holds the key
            if r.status_code != 200:
                raise ValueError(f"Adzuna answered {r.status_code}")
            net.time.sleep(2.5)
            res = r.json()["results"]
            for j in res:
                out[j["id"]] = job(re.sub("<.*?>", "", j["title"]), ", ".join(j["location"]["area"][::-1]), j["redirect_url"], j["created"], j["company"].get("display_name"))
            if len(res) < 50:
                break
    return list(out.values())


READERS = {f.__name__: f for f in (greenhouse, smartrecruiters, teamtailor, recruitee, workable, personio, lever, factorial, join, links, sitemap, viterbit, pinpoint, adzuna)}

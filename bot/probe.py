"""Building tool: shows how a careers site can be read. Not part of the daily run."""
import csv, json, re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit
from . import net, sources
from .discover import detect


def one(c):
    o, p = dict(name=c["name"], page=c["page"]), c["page"]
    base = "{0.scheme}://{0.netloc}".format(urlsplit(p))
    try:
        r = net.get(p)
        o.update(final=r.url, size=len(r.text), systems=detect(r.text + r.url), ld=sum(1 for _ in sources.postings(r.text)))
        base = "{0.scheme}://{0.netloc}".format(urlsplit(r.url))
        links = list(dict.fromkeys(urljoin(r.url, h) for h in re.findall(r'href=["\']([^"\'#]+)', r.text)))
        o["links"] = [u for u in links if re.search(r"job|ofert|empleo|vacan|position|puesto|career", u, re.I) and not re.search(r"\.(css|js|png|svg|ico)", u)][:25]
    except Exception as x:
        o["error"] = str(x)[:150]
    try:
        o["rss"] = net.get(base + "/jobs.rss").text[:80]
    except Exception as x:
        o["rss"] = "no: " + str(x)[:60]
    try:
        start = [t for t in (net.robots(base + "/").site_maps() or [])] or [base + "/sitemap.xml"]
        o["maps"] = start[:6]
        urls = sources.read_maps(start[:3])
        hit = [u for u in urls if re.search("madrid|barcelona", u, re.I) and re.search("job|ofert|empleo|vacan", u, re.I)]
        o["map_total"], o["map_city"], o["map_sample"] = len(urls), len(hit), (hit or sorted(urls))[:4]
        if hit:
            o["sample_ld"] = [(j.get("title"), sources.where(j)) for j in sources.postings(net.get(hit[0]).text)][:1]
    except Exception as x:
        o["map_error"] = str(x)[:100]
    if c["name"] in ("Tragaluz", "Evenia", "Yurbban"):
        u = [x for x in o["links"] if re.search(r"/jobs?/[\w-]{6,}", x)][0]
        t = net.get(u).text
        o = dict(name=c["name"], u=u, ld=[(j.get("title"), sources.where(j)) for j in sources.postings(t)], text=re.sub(r"\s+", " ", re.sub("<[^>]+>", "|", re.sub(r"<(script|style|svg).*?</\1>", "", t, flags=re.S)))[:900])
    return o


if __name__ == "__main__":
    with ThreadPoolExecutor(16) as ex:
        res = list(ex.map(one, csv.DictReader(open("probe.csv"), delimiter="|")))
    json.dump(res, open("data/probe.json", "w"), ensure_ascii=False, indent=1)

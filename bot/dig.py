"""Second search for employers' public job pages: job subdomains, unlinked job pages, sites that did not answer before, more job systems. Not part of the daily run."""
import glob, json, os, re, socket, sys
from concurrent.futures import ThreadPoolExecutor, wait
from urllib.parse import urlsplit
import yaml
from . import net, discover
from .rules import norm

SUBS = ("empleo", "careers", "jobs", "trabaja", "talento", "career", "trabajaconnosotros", "unete", "work", "people")
PATHS = ("/trabaja-con-nosotros/", "/empleo/", "/careers/")
SYSTEMS = {"talentclue": "https://{}.talentclue.com/", "bizneo": "https://{}.careers.ats.bizneo.cloud/jobs", "bizneohr": "https://{}.bizneohr.com/jobs", "personio-es": "https://{}.jobs.personio.es/", "personio-com": "https://{}.jobs.personio.com/", "pinpoint": "https://{}.pinpointhq.com/", "homerun": "https://{}.homerun.co/", "breezy": "https://{}.breezy.hr/"}
ONE_HOST = {"join": "https://join.com/companies/{}", "careers-page": "https://www.careers-page.com/{}", "workable": "https://apply.workable.com/api/v1/widget/accounts/{}"}


def ip(h):
    try:
        return socket.gethostbyname(h)
    except OSError:
        return None


def seen(url, name, kind):
    try:
        r = net.get(url)
        t = re.sub(r"[\w+/=%-]{200,}", " ", r.text)
        title = re.search(r"<title[^>]*>(.*?)</title>", t, re.S | re.I)
        return dict(kind=kind, n=name, asked=url, url=r.url, title=title.group(1).strip()[:70] if title else "", systems=discover.detect(t + r.url), titles=discover.manager_titles(t, discover.CFG),
                    words=len(re.findall(r"(?i)oferta|vacante|job|empleo", t)), city=[c for c in ("Madrid", "Barcelona") if c in t], size=len(t), body=t[:150] if kind == "workable" else "")
    except Exception as x:
        return dict(kind=kind, n=name, asked=url, error=str(x)[:60])


def site(row):
    n, t, c, places, stars, url, careers, err = row
    d = urlsplit(url).netloc.lower().removeprefix("www.")
    out = []
    if d.count(".") <= 2 and not re.search(r"blogspot|wordpress|wix|google|facebook|instagram|business\.site|negocio|squarespace|webnode|eatbu|makro", d):
        wild = ip("zq7x1." + d)
        out += [seen(f"https://{s}.{d}/", n, "sub") for s in SUBS if (i := ip(f"{s}.{d}")) and i != wild]
    if err:
        r = discover.safe(dict(name=n, type=t, city=c, site=url))
        if not r.get("error"):
            out.append(dict(kind="again", n=n, url=r.get("final"), careers=r.get("careers"), systems=r.get("systems"), titles=r.get("titles", []), city=[c]))
    elif not careers:
        for p in PATHS:
            r = seen(f"{urlsplit(url).scheme}://{urlsplit(url).netloc}{p}", n, "path")
            if "error" not in r and urlsplit(r["url"]).path.rstrip("/") not in ("", "/es", "/en"):
                out.append(dict(r, type=t, where=c))
                break
    return out


def names():
    out = {}
    for n, t, c, places, stars, url, careers, err in json.load(open("data/all_sites.json")):
        d = urlsplit(url).netloc.lower().removeprefix("www.").split(".")
        if t.startswith(("Hotel", "5-star", "Catering", "Restaurant group")) or places > 1:
            out.setdefault(d[-2] if len(d) > 1 else d[0], n)
    for g in yaml.safe_load(open("market.yml")).values():
        for n in sum(g.values(), []):
            w = norm(n).replace("&", " ").split()
            out.setdefault("".join(w), n); out.setdefault("-".join(w), n)
    return [(k, v) for k, v in out.items() if len(k) > 3 and re.fullmatch(r"[a-z0-9-]+", k)]


if __name__ == "__main__":
    k, of = int(sys.argv[1]), int(sys.argv[2])
    net.TIMEOUT, net.LIMIT, net.DELAY = 10, 800_000, 0.4
    rows, ns = json.load(open("data/all_sites.json"))[k::of], names()[k::of]
    ex, slow = ThreadPoolExecutor(40), ThreadPoolExecutor(8)
    fs = [ex.submit(site, r) for r in rows]
    fs += [ex.submit(lambda a=a, n=n, s=s, u=u: [seen(u.format(a), n, s)]) for a, n in ns for s, u in SYSTEMS.items()]
    fs += [slow.submit(lambda a=a, n=n, s=s, u=u: [seen(u.format(a), n, s)]) for a, n in ns for s, u in ONE_HOST.items()]
    done, late = wait(fs, timeout=14 * 60)
    res = [x for f in done if not f.exception() for x in f.result() if "error" not in x]
    json.dump(res, open(f"part-{k}.json", "w"), ensure_ascii=False)
    print(len(rows), "sites,", len(ns), "names,", len(res), "pages found,", len(late), "not tried,", sum(bool(f.exception()) for f in done), "problems", flush=True)
    os._exit(0)

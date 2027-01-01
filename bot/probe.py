import json, re
from . import net, sources
out = {}
def strip(t): return re.sub(r"\s+", " ", re.sub("<[^>]+>", " | ", re.sub(r"(?is)<(script|style|svg)\b.*?</\1>", " ", t)))
def first(page, pat):
    t = net.get(page).text
    return next(iter(re.findall(pat, t)), None)
def go(k, f):
    try: out[k] = f()
    except Exception as x: out[k] = str(x)[:200]
for n, p in {"h10": "https://jobs.h10hotels.com/jobs?page=3", "areas": "https://trabaja.areas.com/jobs", "princess": "https://jobs.princess-hotels.com/jobs"}.items():
    def f(p=p):
        t = net.get(p).text
        u = re.findall(r'href="(https?://[^"]+/jobs/[a-z0-9-]+)"', t)
        j = net.get(u[0]).text
        i = t.find(u[0])
        return dict(last=re.findall(r"page=(\d+)", t)[-3:], n=len(set(u)), url=u[0], ld=[str(x)[:600] for x in sources.postings(j)], job=strip(j)[:900], item=re.sub(r"\s+", " ", t[i - 300:i + 1200]))
    go(n, f)
for u in ["https://empleo.grupodanigarcia.com/", "https://empleo.grupodanigarcia.com/jobs", "https://careers.honestgreens.com/", "https://jobs.gohire.io/honest-greens", "https://jobs.palladiumhotelgroup.com/job/Heroes-de-Espana-Only-YOU-Atocha-Restaurant-Supervisor-Madr/1377646157/"]:
    def f(u=u):
        t = net.get(u).text
        return dict(t=strip(t)[:500], links=sorted(set(re.findall(r'(?:href|src)="([^"]+)"', t)), key=lambda x: not re.search("job|ofert|emple|gohire", x))[:14], scripts=re.findall(r"(?is)<script[^>]*>((?:(?!</script>).)*gohire.*?)</script>", t)[:2], ld=[str(x)[:400] for x in sources.postings(t)])
    go(u, f)
json.dump(out, open("data/probe.json", "w"), ensure_ascii=False, indent=1)

"""One-off look at how two allowed sites are built."""
import json, re
from . import net
out = {}
def look(u, n=1500):
    try:
        r = net.get(u); t = r.text
        out[u] = dict(final=r.url, size=len(t), links=sorted(set(re.findall(r'href="([^"]+)"', t)))[:45], scripts=re.findall(r'<script[^>]+src="([^"]+)"', t)[:15], ld=t.count("JobPosting"), start=re.sub(r"\s+", " ", t)[:n])
        return t
    except Exception as x:
        out[u] = str(x)[:200]; return ""
m = look("https://feinaactiva.gencat.cat/sitemap.xml", 2500)
look("https://feinaactiva.gencat.cat/robots.txt")
h = look("https://feinaactiva.gencat.cat/", 2500)
look("https://feinaactiva.gencat.cat/search/offers/list", 2500)
for s in re.findall(r'src="([^"]*main[^"]*\.js)"', h)[:1]:
    from urllib.parse import urljoin
    js = net.get(urljoin("https://feinaactiva.gencat.cat/", s)).text
    out["api"] = sorted(set(re.findall(r'["\'`](/?[\w/.-]*(?:api|offer|ofert|search)[\w/.?=&${}-]*)["\'`]', js)))[:150]
    out["hosts"] = sorted(set(re.findall(r'https?://[\w.-]+[\w/.-]*', js)))[:60]
look("https://ofertas.gruposagardi.com/")
look("https://ofertas.gruposagardi.com/jobs")
json.dump(out, open("data/boards.json", "w"), ensure_ascii=False, indent=1)

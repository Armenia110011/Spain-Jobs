import json, re
from . import net
out = {}
for u in ["https://careers.honestgreens.com/", "https://jobs.hotel-bb.com/", "https://careers.newrest.eu/en", "https://careers.honestgreens.com/sitemap.xml", "https://jobs.hotel-bb.com/sitemap.xml", "https://careers.newrest.eu/sitemap.xml", "https://jobs.palladiumhotelgroup.com/sitemap.xml", "https://jobs.h10hotels.com/jobs", "https://join.com/companies/tseyang", "https://room-matehotels.com/es/trabaja-con-nosotros/", "https://grupodanigarcia.com/empleo/"]:
    try:
        t = net.get(u).text
        L = re.findall(r'href="([^"]+)"|<loc>([^<]+)', t)
        out[u] = dict(size=len(t), hosts=sorted(set(re.findall(r"https?://([\w.-]+)", t)))[:25], links=sorted({a or b for a, b in L if re.search(r"(?i)job|oferta|vacan|position|/o/|empleo", a or b)})[:12], ld="JobPosting" in t)
    except Exception as x:
        out[u] = str(x)[:160]
json.dump(out, open("data/probe.json", "w"), ensure_ascii=False, indent=1)

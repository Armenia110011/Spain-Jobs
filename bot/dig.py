"""One-time rules check of new sources. Not part of the daily run."""
import json, re
from urllib.parse import urljoin
from . import net
net.TIMEOUT = 15
out = {}
for n, u in {"Gastroempleo": "https://www.gastroempleo.com", "Catenon": "https://www.catenon.com/jobs", "Michael Page": "https://www.michaelpage.es/jobs/turismo-y-hosteleria", "Page Executive": "https://www.pageexecutive.com/jobs/travel-leisure-hospitality/spain", "AEDH": "https://www.aedh.es/category/bolsa-de-empleo/"}.items():
    d = out[n] = {}
    try:
        r = net.get(u); t = r.text
        links = {html for html in re.findall(r'href="([^"]+)"', t)}
        d["jobs"] = sorted(x for x in links if re.search(r"/oferta/|/job-detail/|/jobs/\w|empleo", x))[:12]
        d["robots"] = net._raw(urljoin(u, "/robots.txt")).text[:600]
        for h in [x for x in links if re.search(r"(?i)aviso|legal|terminos|t%C3%A9rminos|terms|condicion|conditions", x)][:4]:
            x = re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", net.get(urljoin(r.url, h)).text)))
            d.setdefault("terms", {})[h] = [m.group(0) for m in re.finditer(r"(?i).{200}(prohib|reproduc|robot|scrap|extra[ck]t|automat|uso personal|personal use|framing|enlace).{300}", x)][:7]
        if n == "Gastroempleo":
            j = next(x for x in d["jobs"] if "/oferta/" in x)
            p = net.get(urljoin(u, j)).text
            d["page"] = re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", p)))[:900]; d["ld"] = "JobPosting" in p
            d["search"] = sorted(x for x in links if re.search("madrid|barcelona", x, re.I))[:10]
    except Exception as x:
        d["error"] = str(x)[:200]
json.dump(out, open("data/dig.json", "w"), ensure_ascii=False, indent=1)

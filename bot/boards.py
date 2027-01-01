"""One-off check: what do job boards' own rules say about bots? Reads robots.txt and the terms page only."""
import html, json, re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser
import requests
from . import net

BOARDS = {
    "Hosteleo": ("https://hosteleo.com/es/trabajo-madrid", ""), "Hosteleo legal": ("https://hosteleo.com/", ""), "Necesito Camarero": ("https://www.necesitocamarero.com/legal/aviso-legal", ""),
    "Necesito Camarero terms": ("https://www.necesitocamarero.com/legal/terminos", ""), "Feina Activa": ("https://feinaactiva.gencat.cat/web/guest/avis-legal", ""), "Gencat legal": ("https://web.gencat.cat/ca/menu-ajuda/ajuda/avis_legal/", ""),
    "EURES legal": ("https://europa.eu/eures/portal/legal-notice", ""), "EU legal": ("https://commission.europa.eu/legal-notice_en", ""), "Job Today terms": ("https://jobtoday.com/es/terms", ""),
    "Arbeitnow": ("https://www.arbeitnow.com/terms", ""), "Europe Language Jobs": ("https://www.europelanguagejobs.com/eulangjobs/legal-conditions", ""), "Caterer Global": ("https://www.catererglobal.com/terms-and-conditions", ""),
}
WORDS = r"robot|scrap|crawl|spider|automat|extracci|data mining|minería|reproducc|uso personal|personal use|reutili|re-use|reuse"


def check(item):
    name, (url, _) = item
    out = dict(name=name, url=url)
    try:
        r = requests.get(urljoin(url, "/robots.txt"), headers={"User-Agent": net.UA}, timeout=15)
        out["robots_answer"] = r.status_code
        if r.status_code != 200:
            return out
        rp = RobotFileParser(); rp.parse(r.text.splitlines())
        out["allowed"] = rp.can_fetch(net.UA, url)
        out["sitemaps"] = re.findall(r"(?i)^sitemap:\s*(\S+)", r.text, re.M)[:4]
        if not out["allowed"]:
            return out
        p = requests.get(url, headers={"User-Agent": net.UA}, timeout=20)
        out["page_answer"] = p.status_code
        own = re.sub(r"\s+", " ", re.sub(r"<.*?>", " ", re.sub(r"<(script|style).*?</\1>", " ", p.text, flags=re.S)))
        out["size"] = len(own)
        out.setdefault("terms", {})["this page"] = [own[max(0, m.start() - 130):m.end() + 200] for m in list(re.finditer(WORDS, own, re.I))[:5]]
        out["ld"] = p.text.count("JobPosting")
        links = [urljoin(p.url, html.unescape(h)) for h, t in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', p.text, re.S)
                 if re.search(r"terms|condicion|aviso.?legal|legal|términos|terminos", h, re.I) and not re.search(r"trabajo/|jefe|director", h)]
        for l in list(dict.fromkeys(links))[-3:]:
            if not rp.can_fetch(net.UA, l):
                continue
            t = re.sub(r"\s+", " ", re.sub(r"<.*?>", " ", re.sub(r"<(script|style).*?</\1>", " ", requests.get(l, headers={"User-Agent": net.UA}, timeout=20).text, flags=re.S)))
            out.setdefault("terms", {})[l] = [t[max(0, m.start() - 130):m.end() + 170] for m in list(re.finditer(WORDS, t, re.I))[:5]]
    except requests.RequestException as x:
        out["error"] = type(x).__name__
    return out


with ThreadPoolExecutor(14) as ex:
    res = list(ex.map(check, BOARDS.items()))
json.dump(res, open("data/boards.json", "w"), ensure_ascii=False, indent=1)

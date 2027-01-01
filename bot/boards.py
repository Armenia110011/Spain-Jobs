"""One-off check: what do job boards' own rules say about bots? Reads robots.txt and the terms page only."""
import html, json, re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser
import requests
from . import net

BOARDS = {
    "Hosteleo": ("https://hosteleo.com/es/trabajo-madrid", ""), "Hosco": ("https://www.hosco.com/en/jobs", ""), "Job Today": ("https://jobtoday.com/es/trabajos-hosteleria/madrid", ""),
    "Necesito Camarero": ("https://www.necesitocamarero.com/", ""), "Iberempleos": ("https://www.iberempleos.es/ofertas-empleo/hosteleria/madrid", ""), "Gastroempleo": ("https://www.gastroempleo.com/", ""),
    "Shifty": ("https://shifty.es/empleo", ""), "Qtal Hosteleria": ("https://qtalhosteleria.com/", ""), "Hotelcareer": ("https://www.hotelcareer.com/", ""), "Caterer Global": ("https://www.catererglobal.com/", ""),
    "Harri (Zuma)": ("https://harri.com/Zuma-Madrid", ""), "Europe Language Jobs": ("https://www.europelanguagejobs.com/", ""), "Careerjet": ("https://www.careerjet.es/partners/api", ""), "Jooble": ("https://jooble.org/api/about", ""),
    "Feina Activa": ("https://feinaactiva.gencat.cat/", ""), "Empleate (SEPE)": ("https://www.empleate.gob.es/empleo/", ""), "Barcelona Activa": ("https://treball.barcelonactiva.cat/", ""), "EURES": ("https://europa.eu/eures/portal/jv-se/search", ""),
    "Jobgether": ("https://jobgether.com/developers", ""), "Arbeitnow": ("https://www.arbeitnow.com/api/job-board-api", ""), "Tecnoempleo Hosteltur": ("https://www.hosteltur.com/empleo", ""), "Infoempleo": ("https://www.infoempleo.com/trabajo/area-de-empresa_hosteleria-turismo/", ""),
    "Les Roches / EHL board": ("https://www.hospitalityonline.com/", ""), "HotelJobs": ("https://www.hoteljobs.es/", ""), "Sagardi": ("https://ofertas.gruposagardi.com/", ""), "Trabajo.org": ("https://es.trabajo.org/", ""), "Randstad": ("https://www.randstad.es/candidatos/ofertas-empleo/e-hosteleria/", ""),
}
WORDS = r"robot|scrap|crawl|spider|automat|extracci|data mining|minería|reproducc|uso personal|personal use"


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
        links = [urljoin(p.url, html.unescape(h)) for h, t in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', p.text, re.S)
                 if re.search(r"terms|condicion|aviso.?legal|legal|términos|terminos", h + t, re.I)]
        for l in list(dict.fromkeys(links))[:2]:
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

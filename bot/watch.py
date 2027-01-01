"""Company careers pages that have no job system. The bot opens the page and looks for job titles on it.
watch.csv is the list. Only pages whose robots.txt allows it are read, a few times a day."""
import csv, html, re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit
from . import net
from .rules import norm, has, city, level, department, group

# job boards and sites that do not want bots: never opened here
NEVER = r"linkedin|indeed|infojobs|turijobs|jobleads|hosco|hosteleo|jobtoday|harri\.com|smartrecruiters|epreselec|necesitocamarero|randstad|infoempleo|join\.chat|whatsapp|facebook|instagram|google\.|cheerfy"
ELSEWHERE = ["valencia", "sevilla", "malaga", "marbella", "ibiza", "eivissa", "mallorca", "palma", "menorca", "tenerife", "lanzarote", "fuerteventura", "gran canaria", "bilbao", "zaragoza", "alicante", "murcia", "granada", "cordoba", "toledo", "girona", "tarragona", "sitges", "lleida", "san sebastian", "donostia", "santander", "cadiz", "almeria", "andorra", "lisboa", "lisbon", "porto", "paris", "london", "berlin", "milan", "roma", "miami", "dubai", "mexico", "salamanca", "valladolid", "vigo", "coruna", "oviedo", "gijon", "pamplona", "logrono", "huelva", "burgos", "castellon", "benidorm", "costa brava", "punta cana", "brussels", "bruselas", "bruxelles", "prague", "praga", "vienna", "amsterdam", "nice", "marrakech", "riyadh", "saudi", "vietnam", "vietnamese", "doha", "germany", "france", "italy", "portugal"]
NOT_A_JOB = r"[?!¿¡\"“”@:]|\.$|tratamiento|privacidad|cookie|\b(nuestr|tu|tus|your|our|ser|somos|eres|mi|soy)\w*\b|^-|^(el|la|los|las|the|un|una|si|por|como|about|meet)\b|experiencia|funciones|requisit|formulario|whats|^(de|ayudar|gerer|gérer|toggle|juego) |^(2a |2o )?\w+ de sala de | — |tag manager|group$|hotels$"


def spoken(x):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", x))).strip(" -–·•|>")


def titles(page, text, site, cfg):
    """[(title, address, city)] for every job title standing on its own on the page."""
    text = re.sub(r"(?is)<(script|style|noscript|svg|select|form|footer)\b.*?</\1>|<!--.*?-->", " ", text)
    text = re.sub(r"[\w+/=%-]{200,}", " ", text)
    out = {}
    for m in re.finditer(r"(?is)<(a|h[1-6]|strong|b|summary|button|li|td|p|span|div)\b([^>]*)>((?:(?!<(?:h[1-6]|li|td|p|div|summary)\b).){4,400}?)</\1>", text):
        t = spoken(m.group(3))
        if not 5 < len(t) < 75 or len(t.split()) > 9 or re.search(NOT_A_JOB, t, re.I):
            continue
        if re.search(r" [–—-] ", t) and not level(re.split(r" [–—-] ", t)[0], cfg):
            continue        # "Name Surname - Manager" on a team page
        lvl = level(t, cfg)
        dep = department(t, cfg, site["type"])
        if not lvl or dep in cfg["hide_departments"] or group(t, lvl, dep, cfg, site["type"]) == 4:
            continue
        rest = text[m.end():m.end() + 900]
        cut = re.search(rf"(?i)<(h[1-6]|{m.group(1)})\b", rest)            # stop where the next job starts
        near = norm(spoken(m.group(0) + " " + (rest[:cut.start()] if cut else rest))[:260])
        where = city(t, cfg) or (None if has(norm(t), ELSEWHERE) else city(near, cfg) or (None if has(near, ELSEWHERE) else (site["city"] or None)))
        if not where:
            continue
        h = re.search(r"href=[\"']([^\"'#]+)", m.group(2) + m.group(3)) or re.match(r"(?is).{0,600}?<a[^>]+href=[\"']([^\"'#]+)", text[m.end():])
        u = urljoin(page, html.unescape(h.group(1))) if h and m.group(1) == "a" else page
        if norm(t) in ("responsable", "encargado", "manager", "director", "hot manager", "supervisor"):
            continue        # a word, not a clear vacancy
        named = bool(city(t, cfg) or city(near, cfg))
        out.setdefault((norm(t), where), (t, u if u.startswith("http") and not re.search(NEVER, u, re.I) else page, where, named))
    found = list(out.values())
    if len(found) > 8:        # a worldwide list: keep only jobs that name our cities themselves
        found = [f for f in found if f[3]]
    return [f[:3] for f in found]


def one(site, cfg):
    e = dict(name=site["name"], type=site["type"], read="page", id=site["url"])
    try:
        r = net.get(site["url"])
        if re.search(NEVER, urlsplit(r.url).netloc, re.I):
            return e, [], "sends people to a job board", True
        return e, [dict(title=t, location=c, url=u, posted="", employer=None) for t, u, c in titles(r.url, r.text, site, cfg)], None, False
    except net.Blocked as x:
        return e, [], str(x), True
    except Exception as x:
        return e, [], type(x).__name__, False


def sites():
    return list(csv.DictReader(open("watch.csv"), delimiter="|"))


def run(cfg, skip=()):
    net.TIMEOUT, net.LIMIT = 10, 1_500_000
    with ThreadPoolExecutor(40) as ex:
        todo = [s for s in sites() if f"page:{s['url']}" not in skip]
        first = list(ex.map(lambda s: one(s, cfg), todo))
    with ThreadPoolExecutor(10) as ex:          # one more try for pages that did not answer
        again = {s["url"]: ex.submit(one, s, cfg) for s, r in zip(todo, first) if r[2] and not r[3]}
        return [again[s["url"]].result() if s["url"] in again else r for s, r in zip(todo, first)]

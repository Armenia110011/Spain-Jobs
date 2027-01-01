"""One-time search for employers' public job pages on the common job systems, and a rules check of new sources. Not part of the daily run."""
import json, re, sys, time
from concurrent.futures import ThreadPoolExecutor, wait
from urllib.parse import urlsplit
import yaml
from . import net, sources
from .rules import norm

net.TIMEOUT, net.LIMIT, net.DELAY = 10, 1_000_000, 0.3
GENERIC = {"restaurante", "restaurant", "hotel", "hotels", "hoteles", "bar", "cafe", "www", "home", "web", "grupo", "madrid", "barcelona", "spain", "tapas", "sites", "instagram", "facebook"}


def labels():
    """{label: company name} from the websites and names already found."""
    out = {}
    for n, t, c, places, stars, site, careers, err in json.load(open("data/all_sites.json")):
        d = urlsplit(site).netloc.lower().removeprefix("www.").split(".")
        out.setdefault(d[-2] if len(d) > 1 else d[0], n)
    for groups in yaml.safe_load(open("market.yml")).values():
        for n in sum(groups.values(), []):
            w = norm(n).replace("&", " ").split()
            out.setdefault("".join(w), n); out.setdefault("-".join(w), n)
            if w[0] == "grupo" or w[0] == "hotel":
                out.setdefault("".join(w[1:]), n)
    return {k: v for k, v in out.items() if len(k) > 3 and k not in GENERIC and re.fullmatch(r"[a-z0-9-]+", k)}


PLATFORMS = {"factorial": ".factorial.es", "viterbit": ".viterbit.site", "teamtailor": ".teamtailor.com", "recruitee": ".recruitee.com"}


def try_one(p, k, n):
    try:
        t = net.get(f"https://{k}{PLATFORMS[p]}/")
        m = re.search(r"<title[^>]*>(.*?)</title>", t.text, re.S)
        return dict(p=p, k=k, n=n, url=t.url, title=(m.group(1).strip()[:80] if m else ""), city=sorted({c for c in ("Madrid", "Barcelona") if c in t.text}))
    except Exception:
        return None


CHECK = {"Catenon": "https://www.catenon.com/jobs", "Page Executive": "https://www.pageexecutive.com/jobs/travel-leisure-hospitality/spain", "Robert Walters": "https://www.robertwalters.es/turismoyhosteler%C3%ADa/jobs.html",
         "Companium": "https://www.careers-page.com/companium-hospitality", "Michael Page": "https://www.michaelpage.es/jobs/turismo-y-hosteleria", "Hays": "https://www.hays.es/empleo", "Adecco": "https://www.adecco.com/es-es/ofertas-trabajo", "Eurofirms": "https://www.eurofirms.com/es/es/empleo",
         "Nortempo": "https://www.nortempo.com/ofertas-de-empleo", "Synergie": "https://www.synergie.es/ofertas-empleo", "Gestempro": "https://www.gestempro.com", "Manpower": "https://www.manpower.es/es/ofertas-empleo", "Hire Resolve": "https://apply.workable.com/api/v1/widget/accounts/hire-resolve-the-top-recruitment-agency",
         "Gastroempleo": "https://www.gastroempleo.com", "AEDH directors": "https://www.aedh.es", "EURES": "https://europa.eu/eures/portal/jv-se/search", "Empleate": "https://www.empleate.gob.es/empleo/", "Comunidad de Madrid": "https://www.comunidad.madrid/servicios/empleo/portal-empleo", "Barcelona Activa": "https://treball.barcelonactiva.cat/porta22/cat/borsa-treball.jsp",
         "Hosteltur": "https://www.hosteltur.com/empleo", "Jobatus": "https://www.jobatus.es", "Jooble API": "https://jooble.org/api/about", "Careerjet API": "https://www.careerjet.es/partners/api", "Hcareers": "https://www.hcareers.com", "Hospitality Leaders": "https://www.hospitalityleaders.com", "SB Hotels": "https://www.sbhotels.es/es/trabaja-con-nosotros", "Alimarket": "https://www.alimarket.es/empleo", "Culinary Agents": "https://culinaryagents.com", "Jobgether": "https://jobgether.com/developers", "Arbeitnow": "https://www.arbeitnow.com/api/job-board-api"}


def look(n, u):
    out = dict(name=n, url=u)
    try:
        r = net.get(u)
        t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", r.text)
        terms = re.findall(r'href="([^"]*(?:terms|aviso-legal|condiciones|legal|terminos|condicions)[^"]*)"', t)[:2]
        out.update(final=r.url, size=len(t), jobs=len(set(re.findall(r'href="([^"]*(?:job|oferta|empleo|vacan)[^"]*)"', t))), sample=sorted(set(re.findall(r'href="([^"]*(?:job|oferta|empleo|vacan)[^"]*)"', t)), key=len)[-5:], jsonld="JobPosting" in r.text, text=re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", t))[:500])
        for h in terms:
            from urllib.parse import urljoin
            x = re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", net.get(urljoin(r.url, h)).text))
            out.setdefault("rules", []).extend(m.group(0) for m in re.finditer(r"(?i).{150}(scrap|robot|spider|crawler|automatiz|automated|extracci[oó]n|data mining|reutiliz).{200}", x))
        out["rules"] = out.get("rules", [])[:4]
    except Exception as x:
        out["error"] = str(x)[:150]
    return out


READ = [("factorial", i) for i in ("sofitel", "grupogoyare", "restaurante-feroz", "restaurante-barcelonamilano", "syracoffee", "itnigcoworking", "neucroissant", "ganasdevicio", "pulitzer-hoteles", "comandantetarifa")] + [("viterbit", i) for i in ("vinccihoteles", "montaner", "grupoconstant", "pierre-vacances", "empleabilidad-ett", "grupo-360-recursos-humanos-ett", "alegria-hotels", "oferta_empleo")] + [("join", i) for i in ("hotelmiramarbarcelona", "hoteloasis", "hotelreginamadrid", "spaserena")] + [("workable", "hire-resolve-the-top-recruitment-agency")]


def read(p, i):
    try:
        js = sources.READERS[p](i, {"employer": {}})
        return dict(p=p, i=i, n=len(js), jobs=[(j["title"], j["location"][:40]) for j in js][:25])
    except Exception as x:
        return dict(p=p, i=i, error=f"{type(x).__name__} {str(x)[:120]}")


if __name__ == "__main__":
    L = labels()
    print(len(L), "names to try")
    pools = {p: ThreadPoolExecutor(6) for p in PLATFORMS}
    fs = [pools[p].submit(try_one, p, k, n) for k, n in L.items() for p in PLATFORMS]
    ex = ThreadPoolExecutor(25)
    a, b = [ex.submit(look, n, u) for n, u in CHECK.items()], [ex.submit(read, p, i) for p, i in READ]
    wait(a + b, timeout=200)
    done, late = wait(fs, timeout=900)
    res = dict(names=len(L), late=len(late), hits=[f.result() for f in done if f.result()], look=[f.result() for f in a if f.done()], read=[f.result() for f in b if f.done()])
    json.dump(res, open("data/dig.json", "w"), ensure_ascii=False, indent=1)
    print(len(res["hits"]), "pages found,", len(late), "not tried")
    sys.stdout.flush()
    import os
    os._exit(0)

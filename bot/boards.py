"""One-off look at how Feina Activa lists its offers."""
import json, re
from . import net
out = {}
def get(u):
    try:
        return net.get(u).text
    except Exception as x:
        out[u] = str(x)[:200]; return ""
top = re.findall(r"<loc>(.*?)</loc>", get("https://feinaactiva.gencat.cat/sitemap.xml"))
offers = [u for u in top if "/offers/" in u]
out["offer maps"] = len(offers)
m = get(offers[0]); locs = re.findall(r"<loc>(.*?)</loc>", m)
out["offers in first map"] = len(locs); out["map start"] = m[:900]
last = get(offers[-1]); out["last map"] = last[:600]
t = get(locs[0])
out["page size"] = len(t); out["ld"] = re.findall(r"<script[^>]*ld\+json[^>]*>(.*?)</script>", t, re.S)[:1]
out["title"] = re.findall(r"<title>(.*?)</title>", t); out["h"] = [re.sub("<.*?>", " ", x)[:120] for x in re.findall(r"<h[1-4][^>]*>(.*?)</h[1-4]>", t, re.S)][:12]
body = re.sub(r"\s+", " ", re.sub("<.*?>", "|", re.sub(r"<(script|style).*?</\1>", "", t, flags=re.S)))
out["text"] = re.sub(r"(\| ?)+", "| ", body)[:2500]
json.dump(out, open("data/boards.json", "w"), ensure_ascii=False, indent=1)

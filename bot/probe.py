import json, re
from . import net
out = {}
for u in ["https://www.ohlaboutiquehotels.com/es/trabaja-con-nosotros/", "https://www.lamartinuca.com/en/work-with-us/", "https://empleo.confuego.es/", "https://www.lamuccacompany.com/trabaja-con-nosotros/", "https://hotfrankfurt.com/es/trabaja", "https://elparaguas.wd103.myworkdayjobs.com/robots.txt", "https://elparaguas.wd103.myworkdayjobs.com/es/External_Career_Site", "https://diverxo.jobsxo.com/jobs", "https://www.hoteleselba.com/es/portal-de-empleo"]:
    try:
        t = net._raw(u).text if u.endswith("robots.txt") else net.get(u).text
        out[u] = dict(size=len(t), hosts=sorted(set(re.findall(r"https?://([\w.-]*(?:teamtailor|viterbit|bizneo|factorial|jobs|empleo|career|talent)[\w.-]*)", t)))[:12], links=sorted(set(re.findall(r'href="([^"]*(?:job|oferta|empleo|trabaj|puesto|vacan)[^"]*)"', t)))[:25], start=t[:700] if "robots" in u else "")
    except Exception as x:
        out[u] = str(x)[:160]
json.dump(out, open("data/probe.json", "w"), ensure_ascii=False, indent=1)

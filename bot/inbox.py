"""Reads job alert emails (LinkedIn, Indeed, Turijobs, InfoJobs, Hosco...) from a mailbox used for job alerts.
Opens the mailbox read-only and looks only at messages from the job websites listed below. Never opens the websites.
Results are private: they are saved locked with APP_PASSWORD (docs/private.json) and only counts are printed."""
import base64, email, email.policy, html, imaplib, json, os, re
from datetime import datetime, timedelta
from urllib.parse import urljoin
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo
from . import net
from .rules import norm, has, city, level, department, group

FILE = "docs/private.json"
ROUNDS = 600_000
SENDERS = {"linkedin.com": "LinkedIn", "indeed.com": "Indeed", "turijobs.com": "Turijobs", "infojobs.net": "InfoJobs", "hosco.com": "Hosco", "hosteleo.com": "Hosteleo", "jobtoday.com": "Job Today", "jooble.org": "Jooble", "jobleads.com": "JobLeads",
           "infoempleo.com": "Infoempleo", "catererglobal.com": "Caterer Global", "randstad.es": "Randstad", "glassdoor.com": "Glassdoor", "talent.com": "Talent.com", "adzuna.es": "Adzuna", "adzuna.com": "Adzuna", "jobrapido.com": "Jobrapido", "google.com": "Google job alert"}
# job websites whose rules allow reading for personal use: shown only in the locked part of the app. {address: (name, city if the whole page is about one)}
PAGES = {"https://www.michaelpage.es/jobs/turismo-y-hosteleria": ("Michael Page", ""), "https://www.pageexecutive.com/jobs/travel-leisure-hospitality/spain": ("Page Executive", ""),
         "https://www.gastroempleo.com/": ("Gastroempleo", ""), "https://www.gastroempleo.com/ofertas/en/29/barcelona-cataluna-espana/": ("Gastroempleo", "Barcelona")}
SKIP = r"unsubscribe|darse de baja|cancelar|ver tod|see all|view all|all jobs|preferenc|settings|ajustes|privacy|privacidad|help|ayuda|premium|app store|google play|perfil|profile|alerta|job alert|similar"


def key(password, salt):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    return PBKDF2HMAC(hashes.SHA256(), 32, salt, ROUNDS).derive(password.encode())


def lock(data, password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt, iv = os.urandom(16), os.urandom(12)
    b = lambda x: base64.b64encode(x).decode()
    return dict(rounds=ROUNDS, salt=b(salt), iv=b(iv), data=b(AESGCM(key(password, salt)).encrypt(iv, json.dumps(data, ensure_ascii=False).encode(), None)))


def unlock(box, password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    d = {k: base64.b64decode(box[k]) for k in ("salt", "iv", "data")}
    return json.loads(AESGCM(key(password, d["salt"])).decrypt(d["iv"], d["data"], None))


def words(x):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", x)).replace("\u200c", "").replace("\u034f", "")).strip(" ·-–|\u00ad")


def jobs_in(body, subject, cfg, base=""):
    """Every link whose text is a wanted job title, with the company and place written just after it."""
    body = re.sub(r"(?is)<(script|style|head)\b.*?</\1>|<!--.*?-->", " ", body)
    links = [(m.start(), m.end(), urljoin(base, html.unescape(m.group(1))), words(m.group(2))) for m in re.finditer(r"(?is)<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", body)]
    out = {}
    for n, (start, end, url, text) in enumerate(links):
        title = re.split(r" [·|] ", text)[0].strip()
        if not url.startswith("http") or not 4 < len(title) < 110 or re.search(SKIP, title, re.I):
            continue
        lvl = level(title, cfg)
        dep = department(title, cfg)
        if not lvl or dep in cfg["hide_departments"]:
            continue
        stop = next((s for s, _, _, t in links[n + 1:] if t and level(t, cfg) and norm(t) != norm(title)), len(body))
        after = [w for w in (words(x) for x in re.split(r"(?i)</?(?:td|tr|p|div|br|table|span|li|h\d|a)\b[^>]*>", body[end:min(stop, end + 6000)])) if w and norm(w) != norm(title)][:8]
        bits = [b.strip() for w in after for b in re.split(r" [·•|] | - (?=Madrid|Barcelona)", w) if b.strip()]
        near = " , ".join(bits)
        c = city(title, cfg) or city(near, cfg) or city(subject, cfg)
        if not c:
            continue
        company = next((b for b in bits if 1 < len(b) < 60 and not city(b, cfg) and not re.search(r"\d{2,}|€|hace |ago|easy apply|solicitud|new|nuevo|actively|" + SKIP, b, re.I)), "Company not shown")
        out.setdefault((norm(title), norm(company), c), dict(title=title, company=company, city=c, level=lvl, department=dep, group=group(title, lvl, dep, cfg), url=url))
    return list(out.values())


def shape(body, subject, cfg):
    """Only numbers, for the public log: how an alert email is built and where its jobs were dropped."""
    ls = [words(m) for m in re.findall(r"(?is)<a\b[^>]*>(.*?)</a>", body)]
    texts = [w for w in (words(x) for x in re.split(r"<[^>]+>", body)) if 4 < len(w) < 110]
    wanted = [t for t in texts if level(t, cfg)]
    return dict(size=len(body), links=len(ls), links_with_text=sum(len(t) > 4 for t in ls), long_links=sum(len(t) > 110 for t in ls), wanted_links=sum(bool(level(t, cfg)) for t in ls if len(t) < 110),
                wanted_texts=len(wanted), right_department=sum(department(t, cfg) not in cfg["hide_departments"] for t in wanted), city_in_subject=bool(city(subject, cfg)), city_in_text=sum(bool(city(t, cfg)) for t in texts))


def body_of(msg):
    part = msg.get_body(preferencelist=("html",))
    return part.get_content() if part else ""


def messages(host, user, password, days):
    box = imaplib.IMAP4_SSL(host, timeout=30)
    try:
        box.login(user, password)
        folders = [f.decode(errors="replace") for f in box.list()[1] if f]
        find = lambda flag: next((re.search(r'("[^"]*"|\S+)$', f).group(1) for f in folders if flag in f.split(")")[0]), None)
        since = (datetime.now() - timedelta(days=days)).strftime("%d-%b-%Y")
        look = lambda domain: box.search(None, "SINCE", since, "FROM", f'"{"@" if domain == "google.com" else ""}{domain}"')[1][0].split()      # "@google.com": job alerts, never account messages
        if find("\\Junk") and box.select(find("\\Junk"), readonly=True)[0] == "OK":
            spam = {name: len(look(d)) for d, name in SENDERS.items()}
            print("Alert emails in spam:", sum(spam.values()), {k: v for k, v in spam.items() if v} or "")
        if not (find("\\All") and box.select(find("\\All"), readonly=True)[0] == "OK"):      # also finds archived alerts
            box.select("INBOX", readonly=True)
        for domain, name in SENDERS.items():
            for num in look(domain)[-60:]:
                msg = email.message_from_bytes(box.fetch(num, "(BODY.PEEK[])")[1][0][1], policy=email.policy.default)
                sender = re.search(r"@([\w.-]+)", str(msg["from"]) or "")
                if sender and (sender.group(1).lower() == domain or domain != "google.com" and sender.group(1).lower().endswith("." + domain)):
                    yield name, msg
    finally:
        try:
            box.logout()
        except Exception:
            pass


def why(x, user, password):
    """The reason in plain words. The log is public, so never the address, the password or the server's own text."""
    t = str(x).lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]+", user, re.I):
        return "MAIL_USER is not a full email address"
    if "application-specific" in t or "app password" in t:
        return "Google wants an app password, not the normal password"
    if "authenticationfailed" in t or "invalid credentials" in t:
        return "the address and password were not accepted" + ("" if re.fullmatch("[a-z]{16}", password) else "; MAIL_PASSWORD is not in the form of a Google app password")
    if "web browser" in t or "alert" in t:
        return "Google asks the owner to sign in and confirm first"
    if "disabled" in t or "not enabled" in t:
        return "mail reading (IMAP) is switched off for this mailbox"
    return type(x).__name__


def everything(cfg, user, password, days, now):
    """(website, time, jobs) from the personal-use pages and then from the alert emails."""
    for url, (name, where) in PAGES.items():
        try:
            r = net.get(url)
            found = jobs_in(r.text, where, cfg, r.url)
            print(f"{name}: {len(found)} wanted jobs" + ("" if found else f" (page size {len(r.text)}, {r.text.count('<a ')} links)"))
            yield name, now, [dict(j, company=name if j["company"] == "Company not shown" else j["company"]) for j in found]
        except Exception as x:
            print(f"{name}: not read ({type(x).__name__})")
    if not (user and password):
        return print("Alert emails: not set up yet")
    mails = 0
    try:
        for name, msg in messages(os.environ.get("MAIL_HOST", "").strip() or "imap.gmail.com", user, password, days):
            mails += 1
            try:
                found, sent = jobs_in(body_of(msg), str(msg["subject"] or ""), cfg), parsedate_to_datetime(str(msg["date"])).astimezone(ZoneInfo("Europe/Madrid"))
            except Exception as x:
                print(f"  {name}: one email not understood ({type(x).__name__})")
                continue
            print(f"  {name}: {len(found)} wanted jobs", "" if found else shape(body_of(msg), str(msg["subject"] or ""), cfg))
            yield name, sent, found
        print(f"Alert emails: {mails} read")
    except Exception as x:
        print("Alert emails: the mailbox could not be read:", why(x, user, password))


def update(cfg, public):
    """Returns new private jobs for the phone alert. public: jobs already shown from company sites."""
    user, password, lockword = (os.environ.get(k, "").strip() for k in ("MAIL_USER", "MAIL_PASSWORD", "APP_PASSWORD"))
    user, password = re.sub(r"\s", "", user), re.sub(r"\s", "", password)      # Google shows the 16 letters with spaces
    if not lockword:
        return print("Private area: not set up yet")
    if len(lockword) < 12:
        return print("Private area: APP_PASSWORD must have at least 12 characters")
    now = datetime.now(ZoneInfo("Europe/Madrid"))
    old, first = {}, not os.path.exists(FILE)
    if not first:
        try:
            old = {k: j for k, j in unlock(json.load(open(FILE)), lockword)["jobs"].items() if (now.date() - datetime.fromisoformat(j["last_seen"]).date()).days <= 30}
        except Exception:
            print("Alert emails: the password was changed, starting a new list")
            first = True
    have, count = {(norm(j["title"]), norm(j["company"])) for j in public}, 0
    for name, when, found in everything(cfg, user, password, 14 if first else 3, now):
        for j in found:
            if (norm(j["title"]), norm(j["company"])) in have:
                continue
            k, day = "|".join((norm(j["title"]), norm(j["company"]), j["city"])), when.strftime("%Y-%m-%d")
            if k not in old:
                old[k] = dict(j, source=name, first_seen=day, last_seen=day, found_at=when.strftime("%Y-%m-%d %H:%M"), status="New", **({} if first or j["group"] not in cfg["notify_groups"] else {"alert": True}))
                count += 1
            elif day > old[k]["last_seen"]:
                old[k].update(last_seen=day, url=j["url"])
    print(f"Private area: {count} new jobs, {len(old)} in the list")
    fresh = sum(bool(j.pop("alert", False)) for j in old.values())
    if count or first:
        json.dump(lock(dict(jobs=old, updated=now.strftime("%Y-%m-%d %H:%M")), lockword), open(FILE, "w"))
    return fresh

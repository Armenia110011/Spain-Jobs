"""Polite web access: obeys robots.txt, one request at a time per site, never bypasses a block."""
import re, threading, time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
import requests

UA = "HospitalityJobsBot/1.0 (personal job search; reads public job pages once a day)"
_locks, _last, _robots, _refused, _guard = {}, {}, {}, {}, threading.Lock()
DELAY = 0.7
TIMEOUT = 25
LIMIT = 0          # when set: most bytes read from one page (used by the big venue check)
SLOWER = {"myworkdayjobs.com": 3}      # sites that asked us to slow down


class Blocked(Exception):
    """The site does not allow bots here, or refused us. We stop and report it."""


def _raw(url, **kw):
    host = urlsplit(url).netloc
    with _guard:
        lock = _locks.setdefault(host, threading.Lock())
    with lock:
        wait = next((s for d, s in SLOWER.items() if host.endswith(d)), DELAY) - (time.time() - _last.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        try:
            if not LIMIT:
                return requests.get(url, headers={"User-Agent": UA}, timeout=TIMEOUT, **kw)
            r, body, end = requests.get(url, headers={"User-Agent": UA}, timeout=TIMEOUT, stream=True, **kw), b"", time.time() + 20
            if re.search("text|html|json|xml", r.headers.get("content-type", "text")):
                for part in r.iter_content(32768):
                    body += part
                    if len(body) > LIMIT or time.time() > end:
                        break
            r.close()
            r._content, r._content_consumed = body, True
            return r
        finally:
            _last[host] = time.time()


def robots(url):
    p = urlsplit(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = RobotFileParser()
        r = _raw(base + "/robots.txt")
        if r.status_code >= 500 or r.status_code in (401, 403, 405, 429):
            _refused[p.netloc] = r.status_code
            rp.disallow_all = True      # can't confirm permission: stay out
        elif r.status_code >= 400 or "<html" in r.text[:300].lower():
            rp.allow_all = True         # no robots.txt published
        else:
            r.encoding = "utf-8"
            rp.parse(r.text.lstrip("\ufeff\u00ef\u00bb\u00bf").splitlines())      # a hidden mark at the start would make us miss the first rule
        _robots[base] = rp
    return _robots[base]


def get(url, **kw):
    if not robots(url).can_fetch(UA, url):
        why = _refused.get(urlsplit(url).netloc)
        raise Blocked(f"the site would not show its rules for bots today (answer {why})" if why else "the site's rules (robots.txt) do not allow bots here")
    r = _raw(url, **kw)
    if r.status_code in (401, 403, 405, 429):
        raise Blocked(f"{urlsplit(url).netloc} refused the bot ({r.status_code})")
    r.raise_for_status()
    if "charset" not in r.headers.get("content-type", "").lower():
        r.encoding = "utf-8"
    final = r.url
    if urlsplit(final).netloc != urlsplit(url).netloc and not robots(final).can_fetch(UA, final):
        raise Blocked(f"robots.txt does not allow {urlsplit(final).netloc}")
    return r

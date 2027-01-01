"""Simple keyword rules (no AI): city, level, department, order."""
import re, unicodedata


def norm(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c)).lower()
    s = re.sub(r"\bfood (?:and|&|y) beverages?\b|\bf ?(?:&|and|y) ?b\b|\balimentos y bebidas\b|\ba ?& ?b\b|\bfnb\b", "f&b", s)
    s = re.sub(r"(\w)\s?[/(]-?(?:a|as|o|os|ra|ora|e|es)\b\)?", r"\1", s)        # Jefe/a, Director(a)
    s = re.sub(r"\b2[ºª°.]?[oa]? (?=maitre|jefe|de cocina|chef)", "segundo ", s)
    s = re.sub(r"\bmgr\b", "manager", s)
    return re.sub(r"\s+", " ", re.sub(r"[^\w&' ]", " ", s)).strip()


def has(text, words):
    return any(re.search(rf"(?<![\w&])(?:{w})(?![\w&])", text) for w in words)


def city(location, cfg):
    l = norm(location)
    if has(l, ["venezuela", "colombia", "philippines", "united states", "mexico"]) and not has(l, ["spain", "espana", "es"]):
        return None
    return " + ".join(c for c, names in cfg["cities"].items() if has(l, [norm(n) for n in names])) or None


def level(title, cfg):
    """Returns a level name, 'To review', or None (junior: leave out)."""
    t = norm(title)
    if has(t, cfg["always_exclude"]) or has(t, cfg["never_manager"]):
        return None
    if has(t, cfg["send_to_review"]) and not has(t, cfg["exclude_if_no_manager_word"]):
        return "To review"
    for name, words in cfg["levels"].items():
        if has(t, words):
            return name
    return None if has(t, cfg["exclude_if_no_manager_word"]) else "To review"


def department(title, cfg, employer_type=""):
    t = norm(title)
    if has(t, cfg["hide_words"]):
        return "Hidden"
    dep = next((d for d, w in cfg["departments"].items() if has(t, w)), "Other")
    if employer_type.startswith("Restaurant") and dep in ("Other", "Operations and general management"):
        return "F&B and restaurants"
    return dep


def group(title, lvl, dep, cfg, employer_type=""):
    """1 best match, 2 F&B, 3 front office and operations, 4 to review, 5 supervisors."""
    if lvl == "Supervisor":
        return 5
    if lvl == "To review":
        return 4
    t = re.sub(r" (de|del|la|of) ", " ", norm(title))
    if lvl == "Assistant manager" or has(t, [re.sub(r" (de|del|la|of) ", " ", norm(b)) for b in cfg["best_match"]]):
        return 1        # any assistant manager in a department that is not hidden
    if employer_type.startswith("Restaurant") and has(t, ["subgerente"]):
        return 1
    if dep == "Other":
        return 4        # clear level, but not clear that it is hotel or restaurant operations
    return 2 if dep in cfg["fnb_departments"] else 3

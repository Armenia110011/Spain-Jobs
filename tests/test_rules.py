import yaml
from bot.rules import level, city, group, department
from bot.run import merge
C = yaml.safe_load(open("settings.yml"))


def test_levels():
    for t, want in {
        "Assistant Restaurant Manager": "Assistant manager", "Subdirector/a de Restaurante": "Assistant manager", "2º Maitre": "Assistant manager",
        "Assistant Food & Beverage Manager": "Assistant manager", "Night Manager": "Assistant manager", "Jefe/a de Bares": "Head of department",
        "Director of Food and Beverage": "Director", "Restaurant Manager - Florentine Madrid (Opening)": "Manager", "Encargado/a de sala": "Manager",
        "General Manager": "General manager", "Maître / Jefe de sala": "Head of department", "Director/a de Hotel": "General manager",
        "Sous Chef": "Assistant manager", "Restaurant Supervisor": "Supervisor", "SEGUNDO/A ENCARGADO/A DE SALA": "Assistant manager", "Tercer/a Encargado/a Sala": "Supervisor", "3º Encargado/a sala": "Supervisor", "Supervisor/a de Recepción": "Supervisor", "Jefe/a de Sector": "Supervisor", "Assistant Front Office Manager": "Assistant manager", "Jefe/a de Rango": None, "F&B Intern": None, "Camarero/a": None, "Jefe/a de Partida": None,
        "Chef de Partie": None, "Prácticas Recepción": None, "Recepcionista": None, "Management Trainee Programme": None,
        "Recepcionista turno noche": None, "Técnico/a de Sistemas": None, "Encargados/as de Cocina": "Manager", "Segundos/as de cocina": "Assistant manager", "Junior Development Manager Support": "To review", "Encargado de turno": "Supervisor", "Sommelier": "To review", "Comercial Eventos hotel": "To review", "Management Assistant": "To review"}.items():
        assert level(t, C) == want, (t, level(t, C))


def test_city_and_group():
    assert city("Barcelona, Spain", C) == "Barcelona" and city("Madrid, Barcelona", C) == "Madrid + Barcelona"
    assert city("Palma, Spain", C) is None and city("Comunidad de Madrid", C) == "Madrid"
    g = lambda t: group(t, level(t, C), department(t, C), C)
    assert [g(t) for t in ("2º Jefe/a de Sala", "Assistant F&B Manager", "Subdirector/a Restaurante", "Segundo Maître", "Assistant Director of Food & Beverage", "Restaurant Manager", "Front Office Manager", "Sommelier", "Assistant Front Office Manager", "Duty Manager", "Bar Supervisor", "Something Else Manager")] == [1, 1, 1, 1, 1, 2, 3, 4, 1, 1, 5, 4]


def test_restaurant_assistant_manager_is_best_match():
    t = "MR PORTER - Assistant Manager"
    assert group(t, level(t, C), department(t, C, "Restaurant group"), C, "Restaurant group") == 1
    assert group(t, level(t, C), department(t, C, "Hotel"), C, "Hotel") == 1


def test_open_closed_failed():
    e = dict(name="H", read="x", id="h", type="Hotel")
    r = dict(title="Restaurant Manager", location="Madrid", url="u", posted="", employer=None)
    a, _ = merge({}, [(e, [r], None, False)], C, "2027-01-01")
    k = next(iter(a)); assert a[k]["status"] == "New"
    b, f = merge(a, [(e, [], "down", False)], C, "2027-01-02")
    assert b[k]["status"] == "Open" and f
    c, _ = merge(b, [(e, [], None, False)], C, "2027-01-03")
    assert c[k]["status"] == "Closed"
    d, _ = merge(c, [(e, [r], None, False)], C, "2027-01-04")
    assert d[k]["status"] == "New" and len(d) == 1


def test_one_language():
    from bot.sources import one_language
    b = "https://careers.marriott.com/"
    assert one_language({b + "fr/chef-w-barcelona/job/P1-7796025-0", b + "es/chef-w-barcelona/job/P1-7796025-0", b + "chef-w-barcelona/job/P1-7796025-0"}) == {b + "chef-w-barcelona/job/P1-7796025-0"}


def test_only_operations():
    e = dict(name="H", read="x", id="h", type="Hotel")
    r = [dict(title=t, location="Madrid", url=t, posted="", employer=None) for t in
         ("Revenue Manager", "Director of Finance", "Events Sales Manager", "Director/a Comercial", "Executive Housekeeper", "Kitchen Supervisor", "HR Manager", "Chief Engineer", "Spa Manager", "Segundo jefe de servicios técnicos", "Generalista RR.HH", "Project Manager", "Head Chef", "2º Jefe/a de Cocina", "Sous Chef", "Banquet Chef", "F&B Manager", "Banquet Manager", "Jefe de Sala", "Encargado restaurante Las Ventas", "Encargado restaurante centro comercial")]
    a, _ = merge({}, [(e, r, None, False)], C, "2027-01-01")
    assert {j["title"] for j in a.values()} == {"F&B Manager", "Banquet Manager", "Jefe de Sala", "Encargado restaurante Las Ventas", "Encargado restaurante centro comercial"}


def test_alerts_only_for_really_new_jobs(monkeypatch):
    from bot import notify
    e = dict(name="H", read="x", id="h", type="Hotel")
    r = lambda t: dict(title=t, location="Madrid", url=t, posted="", employer=None)
    a, _ = merge({}, [(e, [r("Restaurant Manager")], None, False)], C, "2027-01-01", set(), "09:00")
    assert not any(j.get("alert") for j in a.values())                      # first time this employer is read
    b, _ = merge(a, [(e, [r("Restaurant Manager"), r("Bar Manager"), r("Concierge")], None, False)], C, "2027-01-02", {"x:h"}, "10:07")
    assert [j["title"] for j in b.values() if j.get("alert")] == ["Bar Manager"]
    sent = []
    monkeypatch.setenv("NTFY_TOPIC", "t")
    monkeypatch.setattr(notify, "send", lambda topic, jobs: False)
    notify.deliver(b.values())
    c, _ = merge(b, [(e, [r("Restaurant Manager"), r("Bar Manager")], None, False)], C, "2027-01-02", {"x:h"}, "10:37")
    monkeypatch.setattr(notify, "send", lambda topic, jobs: sent.extend(jobs) or True)
    notify.deliver(c.values()); notify.deliver(c.values())
    assert [j["title"] for j in sent] == ["Bar Manager"] and next(iter(sent))["found_at"] == "2027-01-02 10:07"


def test_titles_on_company_pages():
    from bot.watch import titles
    page = """<h3>Jefe/a de Sala</h3><p>Madrid</p><a href="/o/1">Segundo Encargado/a</a><h3>Encargado de turno</h3><p>Valencia</p>
    <p>Encargados de hacerte feliz en tu casa</p><h3>Camarero</h3><p>Responsable del tratamiento</p><form><b>Director de restaurante</b></form><p>Jefe de cocina</p>"""
    found = titles("https://x.es/t/", page, dict(type="Restaurant", city="Barcelona"), C)
    assert [(t, c) for t, _, c in found] == [("Jefe/a de Sala", "Madrid"), ("Segundo Encargado/a", "Barcelona")]
    assert found[1][1] == "https://x.es/o/1"


def test_alert_email():
    from bot.inbox import jobs_in, lock, unlock
    mail = """<table><tr><td><a href="https://www.linkedin.com/comm/jobs/view/1">Assistant Restaurant Manager</a></td></tr><tr><td>Hotel Uno · Madrid, Community of Madrid, Spain</td></tr>
    <tr><td><a href="https://www.linkedin.com/comm/jobs/view/2"><b>Camarero</b></a></td></tr><tr><td>Bar Dos · Madrid</td></tr>
    <tr><td><a href="https://www.linkedin.com/comm/jobs/view/3">Jefe/a de Sala</a></td></tr><tr><td><p>Casa Tres</p><p>Barcelona (On-site)</p></td></tr>
    <tr><td><a href="https://www.linkedin.com/comm/jobs/view/4">Restaurant Manager</a></td></tr><tr><td><p>Casa Cuatro</p><p>Sevilla</p></td></tr></table><a href="https://x.com/u">Unsubscribe</a>"""
    found = jobs_in(mail, "New jobs for you", C)
    assert [(j["title"], j["company"], j["city"], j["url"][-1]) for j in found] == [("Assistant Restaurant Manager", "Hotel Uno", "Madrid", "1"), ("Jefe/a de Sala", "Casa Tres", "Barcelona", "3")]
    box = lock(dict(jobs={"a": 1}), "a long test password")
    assert unlock(box, "a long test password") == dict(jobs={"a": 1}) and "jobs" not in str(box)


def test_hidden_mark_in_robots(monkeypatch):
    from bot import net
    class R: status_code, text = 200, "\ufeffUser-agent: *\nDisallow: /"
    monkeypatch.setattr(net, "_raw", lambda u: R())
    assert not net.robots("https://marked.example/").can_fetch(net.UA, "https://marked.example/jobs")


def test_due():
    from datetime import datetime
    from bot.due import due
    at = lambda h, m: datetime(2027, 1, 2, h, m)
    assert due(at(11, 7), "2027-01-02 10:08", "schedule") and not due(at(10, 37), "2027-01-02 10:08", "schedule")
    assert due(at(5, 7), "2027-01-02 01:08", "schedule")
    assert due(at(10, 9), "2027-01-02 10:08", "workflow_dispatch") and due(at(10, 9), None, "schedule")


def test_mail_reason_is_private():
    from bot.inbox import why
    x = Exception("[AUTHENTICATIONFAILED] Invalid credentials (Failure) me@example.com")
    assert "were not accepted" in why(x, "me@example.com", "a" * 16) and "example" not in why(x, "me@example.com", "secret")
    assert "app password" in why(x, "me@example.com", "secret") and "full email" in why(x, "me", "a" * 16)

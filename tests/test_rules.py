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
        "Sous Chef": "Assistant manager", "Housekeeping Supervisor": None, "F&B Intern": None, "Camarero/a": None, "Jefe/a de Partida": None,
        "Chef de Partie": None, "Prácticas Recepción": None, "Recepcionista": None, "Management Trainee Programme": None,
        "Recepcionista turno noche": None, "Técnico/a de Sistemas": None, "Encargados/as de Cocina": "Manager", "Segundos/as de cocina": "Assistant manager", "Junior Development Manager Support": "To review", "Encargado de turno": "To review", "Sommelier": "To review", "Comercial Eventos hotel": "To review", "Management Assistant": "To review"}.items():
        assert level(t, C) == want, (t, level(t, C))


def test_city_and_group():
    assert city("Barcelona, Spain", C) == "Barcelona" and city("Madrid, Barcelona", C) == "Madrid + Barcelona"
    assert city("Palma, Spain", C) is None and city("Comunidad de Madrid", C) == "Madrid"
    g = lambda t: group(t, level(t, C), department(t, C), C)
    assert [g(t) for t in ("2º Jefe/a de Sala", "Assistant F&B Manager", "Subdirector/a Restaurante", "Segundo Maître", "Assistant Director of Food & Beverage", "Restaurant Manager", "Revenue Manager", "Sommelier")] == [1, 1, 1, 1, 1, 2, 3, 4]


def test_restaurant_assistant_manager_is_best_match():
    t = "MR PORTER - Assistant Manager"
    assert group(t, level(t, C), department(t, C, "Restaurant group"), C, "Restaurant group") == 1
    assert group(t, level(t, C), department(t, C, "Hotel"), C, "Hotel") == 3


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


def test_no_kitchen():
    e = dict(name="H", read="x", id="h", type="Hotel")
    r = [dict(title=t, location="Madrid", url=t, posted="", employer=None) for t in
         ("Head Chef", "2º Jefe/a de Cocina", "Sous Chef", "Banquet Chef", "F&B Manager", "Banquet Manager", "Jefe de Sala")]
    a, _ = merge({}, [(e, r, None, False)], C, "2027-01-01")
    assert {j["title"] for j in a.values()} == {"F&B Manager", "Banquet Manager", "Jefe de Sala"}

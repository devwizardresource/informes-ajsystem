"""Páginas públicas y archivos para buscadores y agentes."""
import json
import re
import xml.etree.ElementTree as ET

import pytest

from ajsystem.web import public


def _json_ld(html):
    return json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))


def _rpc(client, method, params=None, **kw):
    return client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}, **kw)


@pytest.fixture()
def contact(app):
    old = app.config["AJS_CONTACT"]
    app.config["AJS_CONTACT"] = public.load_contact({
        "AJS_CONTACT_EMAIL": "contacto@ejemplo.com", "AJS_CONTACT_PHONE": "+57 300 123 4567",
        "AJS_SAME_AS": "https://ejemplo.com/perfil, javascript:alert(1)"})
    yield
    app.config["AJS_CONTACT"] = old


def test_portada_publica_y_panel_privado(app, browser, make_user):
    r = app.test_client().get("/")
    html = r.get_data(as_text=True)
    assert r.status_code == 200 and html.count("<h1") == 1 and 'name="password"' in html
    assert '<meta name="description"' in html and '<link rel="canonical" href="http://localhost/">' in html
    for path in ("/acerca", "/contacto", "/terminos", "/privacidad"):
        assert f'href="{path}"' in html
    assert "/llms.txt" in r.headers["Link"] and r.headers["Cache-Control"] == "no-store"
    assert "Iniciar sesión" not in browser(make_user("TECNICO")).get("/").get_data(as_text=True)


def test_sesion_invalida_va_al_login(app):
    c = app.test_client()
    c.set_cookie(app.config["AJS_SETTINGS"].cookie_name, "caducada")
    assert "/login" in c.get("/").headers["Location"]


def test_acceso_desde_la_portada(browser, make_user):
    u, b = make_user("TECNICO"), browser()
    r = b.post("/login", {"username": u["username"], "password": u["password"]}, csrf_from="/")
    assert r.status_code == 302 and b.get("/informes").status_code == 200


@pytest.mark.parametrize("key", list(public.PAGES))
def test_paginas_en_html_y_markdown(app, key):
    page, c = public.PAGES[key], app.test_client()
    html = c.get(page["path"], headers={"Accept": "text/html,*/*;q=0.8"})
    md = c.get(page["path"], headers={"Accept": "text/markdown, text/html;q=0.9"})
    assert html.mimetype == "text/html" and md.mimetype == "text/markdown"
    assert "Accept" in html.headers["Vary"] and "Accept" in md.headers["Vary"]
    assert md.get_data(as_text=True).startswith(f"# {page['title']}")
    types = {n["@type"] for n in _json_ld(html.get_data(as_text=True))["@graph"]}
    assert {"Organization", "WebSite", page["type"]} <= types
    assert c.get(page["path"], headers={"Accept": "*/*"}).mimetype == "text/html"


def test_contacto_solo_si_esta_configurado(app, contact):
    html = app.test_client().get("/").get_data(as_text=True)
    org = _json_ld(html)["@graph"][0]
    assert "mailto:contacto@ejemplo.com" in html and "tel:+573001234567" in html
    assert org["email"] == "contacto@ejemplo.com" and org["sameAs"] == ["https://ejemplo.com/perfil"]


def test_sin_contacto_no_se_publica_nada(app):
    empty = public.load_contact({"AJS_CONTACT_EMAIL": "no-es-correo", "AJS_CONTACT_PHONE": "123"})
    assert empty == {"email": "", "phone": "", "same_as": []}


def test_robots_sitemap_y_llms(app):
    c = app.test_client()
    robots = c.get("/robots.txt").get_data(as_text=True)
    assert "Sitemap: http://localhost/sitemap.xml" in robots and "Content-Signal: " in robots
    locs = [e.text for e in ET.fromstring(c.get("/sitemap.xml").data).iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
    assert len(locs) == len(public.PAGES)
    for loc in locs:
        assert c.get(loc.removeprefix("http://localhost")).status_code == 200
        assert loc in c.get("/llms.txt").get_data(as_text=True)


def test_canonica_de_produccion_ignora_host(app, monkeypatch):
    monkeypatch.setattr(type(app.config["AJS_SETTINGS"]), "is_production", True)
    robots = app.test_client().get("/robots.txt", headers={"Host": "otro.example"}).get_data(as_text=True)
    assert "Sitemap: https://mapainvestigador.info/sitemap.xml" in robots


def test_servidor_mcp(app):
    c = app.test_client()
    card = c.get("/.well-known/mcp/server-card.json").get_json()
    assert card["url"].endswith("/mcp") and card["capabilities"] == {"tools": {}}
    init = _rpc(c, "initialize", {"protocolVersion": "2025-06-18"}).get_json()["result"]
    assert init["protocolVersion"] == "2025-06-18" and init["serverInfo"]["name"] == card["name"]
    assert c.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code == 202
    assert _rpc(c, "tools/list").get_json()["result"]["tools"] == card["tools"]
    page = _rpc(c, "tools/call", {"name": "leer_pagina", "arguments": {"pagina": "acerca"}}).get_json()["result"]
    assert not page["isError"] and "# Acerca de AJ System" in page["content"][0]["text"]
    bad = _rpc(c, "tools/call", {"name": "leer_pagina", "arguments": {"pagina": ["x"]}}).get_json()["result"]
    assert bad["isError"]


def test_mcp_rechaza_entradas_invalidas(app):
    c = app.test_client()
    assert _rpc(c, "resources/list").get_json()["error"]["code"] == -32601
    assert c.post("/mcp", data="{", content_type="application/json").status_code == 400
    assert c.post("/mcp", json=[]).status_code == 400
    assert c.get("/mcp").status_code == 405
    assert _rpc(c, "ping", headers={"Origin": "https://atacante.example"}).status_code == 403

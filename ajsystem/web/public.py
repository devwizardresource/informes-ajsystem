"""Parte pública del sitio: portada, páginas informativas y archivos para buscadores y agentes.

Todo el contenido sale de PAGES, así que HTML, Markdown, llms.txt y el servidor MCP dicen lo mismo.
Aquí solo se publica información general: nada de este módulo consulta la base de datos.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from flask import Blueprint, Response, abort, current_app, g, jsonify, render_template, request, url_for

bp = Blueprint("public", __name__)

PRODUCTION_URL = "https://mapainvestigador.info"
SITE_NAME = "AJ System"
UPDATED = "2026-12-21"  # fecha de la última revisión del contenido (lastmod del sitemap)
SUMMARY = ("AJ System es un sistema web para crear, firmar y consolidar informes de auditoría técnica "
           "de hardware, con permisos por perfil y registro de auditoría.")

# Cada sección es (título, [bloques]); un bloque es un párrafo (str) o una lista de puntos (list).
PAGES = {
    "inicio": {
        "path": "/", "type": "WebPage", "title": "Informes de auditoría técnica de hardware",
        "description": SUMMARY,
        "sections": [
            ("Qué hace", [
                "Los técnicos registran el estado de cada equipo en un formato único y la dirección revisa, "
                "firma y consolida los resultados desde el mismo lugar.",
                ["Informe por equipo con marca, número de serie, estado, componentes y observaciones.",
                 "Fotografías anexas y autocompletado de campos a partir de una foto o de una hoja de cálculo.",
                 "Cierre y firma del informe, con reapertura motivada cuando hay que corregirlo.",
                 "Exportación a PDF con anexo fotográfico.",
                 "Tableros de avance y convalidación contra la matriz de inventario."]]),
            ("Quién lo usa", [
                "Es una herramienta de trabajo para personal autorizado, con cuatro perfiles: Director, Jefe, "
                "Técnico y Supervisor. Las cuentas las crea el Director; no hay registro abierto al público."]),
        ],
    },
    "acerca": {
        "path": "/acerca", "type": "AboutPage", "title": "Acerca de AJ System",
        "description": "Qué es AJ System, cómo funciona un informe de auditoría de hardware y cómo se protege la información.",
        "sections": [
            ("Qué es", [SUMMARY, "Reúne en un solo sitio el levantamiento en campo, la revisión de la dirección "
                                 "y la consulta posterior de cada informe."]),
            ("Cómo funciona un informe", [
                ["El técnico crea el informe, completa la ficha del equipo y anexa fotografías.",
                 "Al terminar lo cierra: desde ese momento el contenido queda bloqueado.",
                 "El Director lo firma. Si hay que corregirlo, se reabre con un motivo que queda registrado.",
                 "Los informes cerrados alimentan los tableros y se pueden descargar en PDF."]]),
            ("Perfiles", [
                ["Director: gestiona usuarios, firma informes y administra la matriz de inventario.",
                 "Jefe: consulta y edita los informes del equipo de trabajo.",
                 "Técnico: crea y edita sus propios informes.",
                 "Supervisor: consulta tableros e informes sin modificarlos."]]),
            ("Seguridad", [
                "El acceso exige usuario y contraseña, los permisos se comprueban en el servidor en cada solicitud "
                "y las operaciones quedan en un registro de auditoría que la aplicación no permite modificar."]),
        ],
    },
    "contacto": {
        "path": "/contacto", "type": "ContactPage", "title": "Contacto",
        "description": "Cómo pedir acceso o ayuda con AJ System.",
        "sections": [
            ("Acceso y cuentas", [
                "Las cuentas y las invitaciones las gestiona el Director de su organización. Si olvidó la "
                "contraseña o necesita un usuario, solicítelo directamente a esa persona."]),
        ],
    },
    "terminos": {
        "path": "/terminos", "type": "WebPage", "title": "Términos de uso",
        "description": "Condiciones de uso de AJ System para usuarios autorizados y visitantes.",
        "sections": [
            ("Uso autorizado", [
                "Las páginas informativas son públicas. El resto del sistema está reservado a las personas a "
                "quienes el Director les haya creado una cuenta."]),
            ("Responsabilidades del usuario", [
                ["Usar una cuenta personal y no compartir la contraseña.",
                 "Registrar información veraz sobre los equipos auditados.",
                 "No intentar acceder a informes o funciones que su perfil no permite."]]),
            ("Registro de actividad", [
                "Los accesos y las operaciones sobre los informes quedan registrados con fines de seguridad y "
                "trazabilidad."]),
            ("Contenido del sitio", [
                "AJ System se reserva todos los derechos sobre el sitio. Buscadores y asistentes pueden "
                "consultar y citar las páginas públicas; no se autoriza su uso para entrenar modelos."]),
        ],
    },
    "privacidad": {
        "path": "/privacidad", "type": "WebPage", "title": "Privacidad",
        "description": "Qué datos registra AJ System, para qué los usa y qué cookies emplea.",
        "sections": [
            ("Datos que se registran", [
                ["De los usuarios: nombre, usuario, número de identificación, perfil y, si la cargan, su firma.",
                 "De cada acceso: fecha, dirección IP, navegador y sistema operativo reportado.",
                 "De los informes: datos del equipo, observaciones, firmas y fotografías."]]),
            ("Para qué se usan", [
                "Para elaborar los informes, controlar el acceso y conservar la trazabilidad de cada operación."]),
            ("Fotografías", [
                "Al guardarlas se eliminan los metadatos, incluida la ubicación. La lectura de texto de las "
                "fotos se hace en el navegador, sin enviarlas a servicios externos."]),
            ("Cookies", [
                "Solo se usan cookies propias y necesarias para iniciar sesión, proteger los formularios y "
                "mostrar avisos. No hay cookies de publicidad ni de analítica."]),
            ("Consultas sobre sus datos", [
                "Para consultar o corregir sus datos, diríjase al Director que administra su cuenta o use los "
                "medios de la página de contacto."]),
        ],
    },
}

# Se atienden sin cargar la sesión ni exigir CSRF: son públicas, de solo lectura y no usan cookies.
SESSIONLESS_ENDPOINTS = {"public.robots", "public.sitemap", "public.llms", "public.server_card", "public.mcp"}


# ---------------------------------------------------------------- datos configurables

def load_contact(environ) -> dict:
    """Datos de contacto públicos. Lo ausente o mal escrito se omite: nunca se publica un dato dudoso."""
    email = environ.get("AJS_CONTACT_EMAIL", "").strip()
    phone = re.sub(r"[\s().-]", "", environ.get("AJS_CONTACT_PHONE", ""))
    links = [u.strip() for u in environ.get("AJS_SAME_AS", "").split(",")]
    return {
        "email": email if re.fullmatch(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", email) else "",
        "phone": phone if re.fullmatch(r"\+\d{7,15}", phone) else "",
        "same_as": [u for u in links if re.fullmatch(r"https://[^\s\"'<>]+", u) and urlsplit(u).hostname],
    }


def base_url() -> str:
    configured = current_app.config["AJS_PUBLIC_BASE_URL"]
    if configured:
        return configured
    # En producción no se usa la cabecera Host: una dirección canónica no puede depender del visitante.
    if current_app.config["AJS_SETTINGS"].is_production:
        return PRODUCTION_URL
    return request.url_root.rstrip("/")


def _contact_lines() -> list[tuple[str, str, str]]:
    c = current_app.config["AJS_CONTACT"]
    lines = []
    if c["email"]:
        lines.append(("Correo", c["email"], f"mailto:{c['email']}"))
    if c["phone"]:
        lines.append(("Teléfono", c["phone"], f"tel:{c['phone']}"))
    return lines


# ---------------------------------------------------------------- representaciones

def page_markdown(key: str) -> str:
    page = PAGES[key]
    out = [f"# {page['title']}", f"> {page['description']}"]
    for title, blocks in page["sections"]:
        out.append(f"## {title}")
        for block in blocks:
            out.append(block if isinstance(block, str) else "\n".join(f"- {item}" for item in block))
    contact = _contact_lines()
    if contact and key in ("inicio", "contacto"):
        out.append("## Datos de contacto")
        out.append("\n".join(f"- {label}: [{text}]({href})" for label, text, href in contact))
    if key == "inicio":
        out.append("## Páginas")
        out.append(_page_links(exclude="inicio") + f"\n- [Iniciar sesión]({base_url()}/login): solo personal autorizado")
    return "\n\n".join(out) + "\n"


def _page_links(exclude: str = "") -> str:
    return "\n".join(f"- [{p['title']}]({base_url()}{p['path']}): {p['description']}"
                     for key, p in PAGES.items() if key != exclude)


def structured_data(key: str) -> dict:
    base, page, contact = base_url(), PAGES[key], current_app.config["AJS_CONTACT"]
    org = {"@type": "Organization", "@id": f"{base}/#organizacion", "name": SITE_NAME, "url": f"{base}/",
           "logo": base + url_for("static", filename="img/icon-192.png"), "description": SUMMARY}
    if contact["email"]:
        org["email"] = contact["email"]
    if contact["phone"]:
        org["telephone"] = contact["phone"]
    if contact["email"] or contact["phone"]:
        org["contactPoint"] = {"@type": "ContactPoint", "contactType": "customer support",
                               "availableLanguage": "es",
                               **{k: org[k] for k in ("email", "telephone") if k in org}}
    if contact["same_as"]:
        org["sameAs"] = contact["same_as"]
    graph = [
        org,
        {"@type": "WebSite", "@id": f"{base}/#sitio", "name": SITE_NAME, "url": f"{base}/", "inLanguage": "es",
         "publisher": {"@id": org["@id"]}},
        {"@type": page["type"], "@id": base + page["path"], "url": base + page["path"], "name": page["title"],
         "description": page["description"], "inLanguage": "es", "dateModified": UPDATED,
         "isPartOf": {"@id": f"{base}/#sitio"}, "about": {"@id": org["@id"]}},
    ]
    if key == "inicio":
        graph.append({"@type": "WebApplication", "@id": f"{base}/#aplicacion", "name": SITE_NAME,
                      "url": f"{base}/", "applicationCategory": "BusinessApplication", "operatingSystem": "Web",
                      "inLanguage": "es", "description": SUMMARY, "publisher": {"@id": org["@id"]}})
    else:
        graph.append({"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Inicio", "item": f"{base}/"},
            {"@type": "ListItem", "position": 2, "name": page["title"], "item": base + page["path"]}]})
    return {"@context": "https://schema.org", "@graph": graph}


def _wants_markdown() -> bool:
    """Solo si el cliente pide text/markdown de forma expresa y no prefiere HTML."""
    accept = request.accept_mimetypes
    explicit = any(value.lower() == "text/markdown" and quality > 0 for value, quality in accept)
    return explicit and accept["text/markdown"] >= accept["text/html"]


def render_page(key: str) -> Response:
    page = PAGES[key]
    if _wants_markdown():
        response = Response(page_markdown(key), content_type="text/markdown; charset=utf-8")
    else:
        response = Response(render_template(
            "public_home.html" if key == "inicio" else "public_page.html", page=page,
            canonical=base_url() + page["path"], structured_data=structured_data(key),
            contact=_contact_lines(), next="", username=""), content_type="text/html; charset=utf-8")
    response.vary.add("Accept")
    response.headers["Link"] = ", ".join([
        f'<{base_url()}{page["path"]}>; rel="canonical"',
        f'<{page["path"]}>; rel="alternate"; type="text/markdown"',
        '</llms.txt>; rel="describedby"; type="text/plain"',
        '</sitemap.xml>; rel="sitemap"; type="application/xml"',
    ])
    return response


# ---------------------------------------------------------------- rutas

@bp.route("/acerca")
@bp.route("/contacto")
@bp.route("/terminos")
@bp.route("/privacidad")
def page():
    return render_page(request.path.strip("/"))


def _document(body: str, content_type: str) -> Response:
    return Response(body, content_type=content_type,
                    headers={"Cache-Control": "public, max-age=3600", "Access-Control-Allow-Origin": "*"})


@bp.route("/robots.txt")
def robots():
    return _document("User-agent: *\n"
                     "Content-Signal: search=yes, ai-input=yes, ai-train=no\n"
                     "Allow: /\n"
                     "Disallow: /invitacion/\n\n"
                     f"Sitemap: {base_url()}/sitemap.xml\n", "text/plain; charset=utf-8")


@bp.route("/sitemap.xml")
def sitemap():
    urls = "".join(f"  <url><loc>{base_url()}{p['path']}</loc><lastmod>{UPDATED}</lastmod></url>\n"
                   for p in PAGES.values())
    return _document('<?xml version="1.0" encoding="UTF-8"?>\n'
                     f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n',
                     "application/xml; charset=utf-8")


@bp.route("/llms.txt")
def llms():
    base = base_url()
    return _document(
        f"# {SITE_NAME}\n\n> {SUMMARY}\n\n"
        "Las páginas informativas son públicas y se entregan en Markdown con la cabecera "
        "`Accept: text/markdown`. Los informes y tableros requieren una cuenta autorizada.\n\n"
        f"## Páginas\n\n{_page_links()}\n\n"
        "## Para agentes\n\n"
        f"- [Servidor MCP]({base}/.well-known/mcp/server-card.json): consulta de estas páginas, solo lectura "
        f"y sin autenticación, en {base}/mcp\n", "text/plain; charset=utf-8")


# ---------------------------------------------------------------- servidor MCP (Streamable HTTP, sin estado)

MCP_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
MCP_TOOLS = [
    {"name": "listar_paginas", "title": "Listar páginas públicas",
     "description": "Lista las páginas públicas de AJ System con su dirección y descripción.",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
     "annotations": {"readOnlyHint": True, "openWorldHint": False}},
    {"name": "leer_pagina", "title": "Leer una página pública",
     "description": "Devuelve en Markdown el contenido de una página pública de AJ System.",
     "inputSchema": {"type": "object", "required": ["pagina"], "additionalProperties": False,
                     "properties": {"pagina": {"type": "string", "enum": list(PAGES),
                                               "description": "Página que se quiere leer."}}},
     "annotations": {"readOnlyHint": True, "openWorldHint": False}},
]


def _server_info() -> dict:
    from .. import __version__  # noqa: PLC0415
    return {"name": "aj-system", "title": SITE_NAME, "version": __version__}


@bp.route("/.well-known/mcp/server-card.json")
def server_card():
    response = jsonify({
        "$schema": "https://static.modelcontextprotocol.io/schemas/mcp-server-card/v1.json",
        "version": "1.0", "protocolVersion": MCP_VERSIONS[0],
        "name": "aj-system", "serverInfo": _server_info(),
        "description": "Consulta de solo lectura de las páginas públicas de AJ System.",
        "url": f"{base_url()}/mcp", "documentationUrl": f"{base_url()}/llms.txt",
        "transport": {"type": "streamable-http", "endpoint": "/mcp"},
        "capabilities": {"tools": {}}, "authentication": {"required": False}, "tools": MCP_TOOLS,
    })
    response.headers["Cache-Control"] = "public, max-age=3600"
    response.headers["Access-Control-Allow-Origin"] = "*"
    return response


class _RpcError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def _call_tool(params: dict) -> dict:
    name, args = params.get("name"), params.get("arguments") or {}
    if name == "listar_paginas":
        text = _page_links()
    elif name == "leer_pagina":
        key = args.get("pagina") if isinstance(args, dict) else None
        if not isinstance(key, str) or key not in PAGES:
            return {"content": [{"type": "text", "text": f"Página no válida. Opciones: {', '.join(PAGES)}."}],
                    "isError": True}
        text = page_markdown(key)
    else:
        raise _RpcError(-32602, "Herramienta desconocida")
    return {"content": [{"type": "text", "text": text}], "isError": False}


def _mcp_result(method: str, params: dict) -> dict:
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {"protocolVersion": asked if asked in MCP_VERSIONS else MCP_VERSIONS[0],
                "capabilities": {"tools": {}}, "serverInfo": _server_info(),
                "instructions": "Información pública de AJ System. No da acceso a informes ni a cuentas."}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": MCP_TOOLS}
    if method == "tools/call":
        return _call_tool(params)
    raise _RpcError(-32601, "Método no disponible")


@bp.route("/mcp", methods=["POST"])
def mcp():
    # La especificación exige validar Origin (protección frente a DNS rebinding).
    origin = request.headers.get("Origin")
    if origin and urlsplit(origin).netloc != request.host:
        abort(403)

    def error(code, message, rpc_id=None, status=200):
        return jsonify({"jsonrpc": "2.0", "id": rpc_id, "error": {"code": code, "message": message}}), status

    message = request.get_json(silent=True)
    if message is None:
        return error(-32700, "Se esperaba JSON con Content-Type application/json", status=400)
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return error(-32600, "Mensaje JSON-RPC no válido", status=400)
    if "id" not in message:  # notificación: se acepta sin respuesta
        return "", 202
    params = message.get("params") or {}
    if not isinstance(params, dict):
        return error(-32602, "Parámetros no válidos", message["id"])
    try:
        return jsonify({"jsonrpc": "2.0", "id": message["id"], "result": _mcp_result(message["method"], params)})
    except _RpcError as exc:
        return error(exc.code, exc.message, message["id"])


def is_anonymous_visit() -> bool:
    """Sin sesión ni cookie de sesión. Quien trae una sesión caducada va a /login con su aviso."""
    return g.get("user") is None and not request.cookies.get(current_app.config["AJS_SETTINGS"].cookie_name)

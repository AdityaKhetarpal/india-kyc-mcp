"""
The hosted version: a remote MCP server any assistant can connect to by URL, plus a small landing page.

    /        landing page: what the server does, how to connect, and a box to try one check (page in site/index.html)
    /mcp     the MCP endpoint (streamable HTTP, stateless, JSON responses: works on serverless hosts like Vercel)
    /health  {"ok": true}

Stateless means every request is handled on its own, so the server can run on short-lived serverless functions.
"""
from __future__ import annotations

import html
import os
from pathlib import Path

from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Route

from . import __version__
from .server import server

PUBLIC_URL = os.environ.get("PUBLIC_URL", "https://indiakyc.vercel.app")
REPO = "https://github.com/AdityaKhetarpal/india-kyc-mcp"

# The endpoint is public and read-only (every tool only looks things up), so requests from any host are accepted.
app = server.streamable_http_app(
    streamable_http_path="/mcp",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)

# (group, name, what it does, where the answer comes from)
TOOLS = [
    ("Bank", "lookup_ifsc", "Bank, branch, address and UPI / NEFT / RTGS / IMPS support for an IFSC code", "live"),
    ("Address", "lookup_pincode", "District, state and post offices for a PIN code", "live"),
    ("Address", "find_pincode", "PIN codes for a post office or locality name", "live"),
    ("Address", "check_address", "Does this PIN code really belong to this city and state?", "live"),
    ("Tax", "validate_gstin", "GST number: format, state, the PAN inside it, check digit", "offline"),
    ("Tax", "validate_pan", "PAN: format and holder type (person, company, firm...)", "offline"),
    ("All three", "verify_vendor", "Every check above for one vendor, cross-checked, with a pass / review / fail verdict", "both"),
]
SOURCE = {"live": "Live API", "offline": "Offline", "both": "Live + offline"}

# The page and its files live in site/ next to this module. They are read once, when the server starts.
SITE = Path(__file__).with_name("site")
OK_ICON = '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2.2 6.3 4.8 8.8 9.8 3.4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
NO_ICON = '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M6 2.2V6.6" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"/><circle cx="6" cy="9.4" r="1.15" fill="currentColor"/></svg>'
FILES = {
    "/icon.svg": "image/svg+xml",
    "/favicon.ico": "image/x-icon",
    "/apple-touch-icon.png": "image/png",
    "/og.png": "image/png",
}
FONTS = sorted(p.name for p in (SITE / "fonts").glob("*.woff2"))


def tools_html() -> str:
    groups: dict[str, list[str]] = {}
    for group, name, about, kind in TOOLS:
        groups.setdefault(group, []).append(
            f"<div class='tool'><code>{name}</code><span>{html.escape(about)}</span><b class='chip {kind}'>{SOURCE[kind]}</b></div>"
        )
    return "".join(f"<div class='group'><h3>{group}</h3>{''.join(rows)}</div>" for group, rows in groups.items())


def build_page() -> str:
    page = (SITE / "index.html").read_text(encoding="utf-8")
    for key, value in {
        "{{MCP_URL}}": f"{PUBLIC_URL}/mcp",
        "{{PUBLIC_URL}}": PUBLIC_URL,
        "{{REPO}}": REPO,
        "{{VERSION}}": __version__,
        "{{TOOLS}}": tools_html(),
        "{{OK}}": OK_ICON,
        "{{NO}}": NO_ICON,
    }.items():
        page = page.replace(key, value)
    return page


PAGE = build_page()
CACHE = {"cache-control": "public, max-age=86400"}


def landing(request: Request) -> HTMLResponse:
    return HTMLResponse(PAGE, headers={"cache-control": "public, max-age=300"})


def static_file(request: Request) -> Response:
    path = request.url.path
    return Response((SITE / path.lstrip("/")).read_bytes(), media_type=FILES[path], headers=CACHE)


def font(request: Request) -> Response:
    name = request.path_params["name"]
    if name not in FONTS:  # only the files that ship with the site, nothing else from disk
        return Response(status_code=404)
    return Response((SITE / "fonts" / name).read_bytes(), media_type="font/woff2", headers={"cache-control": "public, max-age=31536000, immutable"})


def health(request: Request) -> JSONResponse:
    return JSONResponse({"ok": True, "server": "india-kyc", "version": __version__})


# Files for search engines, AI assistants and phones, written from PUBLIC_URL so they always match the deployment
ROBOTS = f"User-agent: *\nAllow: /\n\nSitemap: {PUBLIC_URL}/sitemap.xml\n"
SITEMAP = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    f"  <url><loc>{PUBLIC_URL}/</loc><changefreq>monthly</changefreq><priority>1.0</priority></url>\n"
    "</urlset>\n"
)
LLMS = "\n".join([
    "# India KYC MCP",
    "",
    "> A free, hosted MCP server that lets Claude, Cursor and other AI assistants check Indian IFSC codes, PIN codes, addresses, GSTINs and PANs during vendor or customer onboarding. No API key.",
    "",
    f"Connect any MCP client to {PUBLIC_URL}/mcp (streamable HTTP). Built by Aditya Khetarpal (portfolio: https://adityakhetarpal.vercel.app). Source code: {REPO}",
    "",
    "## Tools",
    "",
    *(f"- `{name}` ({SOURCE[kind].lower()}): {about}" for _, name, about, kind in TOOLS),
    "",
    "## Pages",
    "",
    f"- [Landing page]({PUBLIC_URL}/): what the server does, how to connect, and a box to try one check",
    f"- [Health check]({PUBLIC_URL}/health): returns {{\"ok\": true}}",
    "",
])
MANIFEST = {
    "name": "India KYC MCP server",
    "short_name": "India KYC",
    "description": "Let your AI assistant check Indian IFSC codes, PIN codes, GSTINs and PANs. Free, no API key.",
    "start_url": "/",
    "display": "standalone",
    "background_color": "#f7f6f1",
    "theme_color": "#f7f6f1",
    "icons": [
        {"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml"},
        {"src": "/apple-touch-icon.png", "sizes": "180x180", "type": "image/png"},
    ],
}
NOT_FOUND = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Page not found · India KYC MCP server</title><meta name="robots" content="noindex">
<link rel="icon" href="/icon.svg" type="image/svg+xml">
<style>body{{margin:0;font:16px/1.55 system-ui,sans-serif;background:#f7f6f1;color:#10201e}}main{{max-width:620px;margin:12vh auto;padding:0 24px}}
a{{color:#0b6e5f}}code{{background:#efede6;padding:2px 6px;border-radius:4px}}@media(prefers-color-scheme:dark){{body{{background:#0a1413;color:#e7ece9}}a{{color:#5fd0bb}}code{{background:#14211f}}}}</style></head>
<body><main><h1>Page not found</h1>
<p>This address doesn't exist on the India KYC MCP server.</p>
<p>The MCP endpoint is <code>{PUBLIC_URL}/mcp</code>. The <a href="/">landing page</a> shows how to connect, and the code is on <a href="{REPO}">GitHub</a>.</p>
</main></body></html>"""


def robots(request: Request) -> Response:
    return Response(ROBOTS, media_type="text/plain", headers=CACHE)


def sitemap(request: Request) -> Response:
    return Response(SITEMAP, media_type="application/xml", headers=CACHE)


def llms(request: Request) -> Response:
    return Response(LLMS, media_type="text/plain", headers=CACHE)


def manifest(request: Request) -> JSONResponse:
    return JSONResponse(MANIFEST, media_type="application/manifest+json", headers=CACHE)


async def not_found(request: Request, exc: Exception) -> Response:
    # a readable page for people; tools and scripts still get the 404 status
    return HTMLResponse(NOT_FOUND, status_code=404)


# the MCP app already serves /mcp (and runs the session manager in its lifespan); add the page, icons and fonts to it
app.router.routes[:0] = [
    Route("/", landing),
    Route("/health", health),
    *(Route(path, static_file) for path in FILES),
    Route("/fonts/{name}", font),
    Route("/robots.txt", robots),
    Route("/sitemap.xml", sitemap),
    Route("/llms.txt", llms),
    Route("/manifest.webmanifest", manifest),
]
app.add_exception_handler(404, not_found)

"""Render and serve a synthetic internal IT support directory on loopback only."""
import argparse
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlsplit

MAX_CONFIG = 512 * 1024
SAMPLE = Path(__file__).resolve().with_name("services.json")

STYLE = """
:root {font-family: system-ui,sans-serif; color:#193144; background:#f5f8fa}
main {max-width:54rem;margin:2rem auto;padding:0 1rem}
form {display:flex; gap:.75rem; flex-wrap:wrap; align-items:end}
label {display:grid; gap:.25rem;font-weight:600}
input,select,button {padding:.5rem; border:1px solid #557;border-radius:.35rem; font:inherit}
button {background:#1c4e80;color:white;cursor:pointer}
article {padding:1rem; margin:.8rem 0; border:1px solid #adb9c2; border-radius:.5rem; background:white}
article h2, article p {margin:.2rem 0 .6rem}
small, .category {color:#3d5c70}
"""


def valid_text(value, label, length):
    if (not isinstance(value,str) or not 1 <= len(value.strip()) <= length
            or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError(f"{label} requires 1–{length} printable characters")
    text = value.strip()
    text.encode("utf-8")
    return text


def unique_pairs(pairs):
    result = {}
    for key,value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key]=value
    return result


def load(path):
    with path.open("rb") as handle:
        raw = handle.read(MAX_CONFIG + 1)
    if len(raw) > MAX_CONFIG:
        raise ValueError("Portal config exceeds 512 KiB")
    config = json.loads(raw.decode("utf-8"),object_pairs_hook=unique_pairs)
    if not isinstance(config,dict) or config.keys() != {"portal_title","services"}:
        raise ValueError("Config requires a portal_title and a services list")
    title = valid_text(config["portal_title"],"Portal title",100)
    entries = config["services"]
    if not isinstance(entries,list) or not 1 <= len(entries) <= 100:
        raise ValueError("Expected 1–100 services")
    services, ids = [], set()
    for entry in entries:
        limits = {"id":50,"title":100,"category":50,"summary":400,"contact":100}
        if not isinstance(entry,dict) or entry.keys() != limits.keys():
            raise ValueError("A service requires id, title, category, summary and contact")
        item = {key:valid_text(entry[key],key,limit) for key,limit in limits.items()}
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*",item["id"]) or item["id"] in ids:
            raise ValueError("Service IDs must be unique lowercase handles")
        services.append(item)
        ids.add(item["id"])
    return title, sorted(services,key=lambda item:(item["category"].casefold(),item["title"].casefold(),item["id"]))


def render(config, query="", category=""):
    title, services = config
    if len(query) > 100 or len(category) > 50:
        raise ValueError("Filter is too long")
    categories = sorted({item["category"] for item in services},key=str.casefold)
    if category and category not in categories:
        raise ValueError("Unknown category")
    terms = query.casefold().split()
    options = ['<option value="">All categories</option>']
    options.extend(f'<option value="{escape(name)}"{" selected" if category == name else ""}>{escape(name)}</option>'
                   for name in categories)
    cards = []
    for item in services:
        searchable = " ".join(item.values()).casefold()
        if (category and item["category"] != category) or not all(term in searchable for term in terms):
            continue
        short = {key:escape(value) for key,value in item.items()}
        cards.append(f'<article data-service="{short["id"]}"><h2>{short["title"]}</h2>'
                     f'<p class="category">{short["category"]}</p><p>{short["summary"]}</p>'
                     f'<p><strong>Support route:</strong> {short["contact"]}</p></article>')
    content = "\n".join(cards) if cards else "<p>No matching services. Try another search.</p>"
    return (f'<!doctype html><html lang="en"><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{escape(title)}</title><style>{STYLE}</style><main><h1>{escape(title)}</h1>'
            '<p><small>Local demo directory. Do not enter private support details.</small></p>'
            '<form method="get" action="/" role="search">'
            f'<label>Search <input name="q" maxlength="100" value="{escape(query)}"></label>'
            f'<label>Category <select name="category">{"".join(options)}</select></label>'
            f'<button type="submit">Filter</button></form><p>{len(cards)} service(s)</p>{content}</main></html>')


def handler(config):
    class PortalHandler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(3)
            super().setup()

        def log_message(self, *_args):
            pass  # Do not log searches.

        def reply(self, status, payload):
            raw = payload.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length",str(len(raw)))
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if len(self.path) > 1024:
                return self.reply(414,"<h1>Request is too long</h1>")
            try:
                address = urlsplit(self.path)
                if address.path != "/" or address.netloc or address.scheme:
                    return self.reply(404,"<h1>Not found</h1>")
                params = parse_qs(address.query, keep_blank_values=True, max_num_fields=2)
                if params.keys() - {"q","category"} or any(len(v) != 1 for v in params.values()):
                    raise ValueError("Unexpected filters")
                html = render(config,params.get("q",[""])[0],params.get("category",[""])[0])
            except (ValueError, UnicodeError):
                return self.reply(400,"<h1>Invalid filters</h1>")
            self.reply(200,html)

        def do_POST(self):
            self.reply(405,"<h1>This directory is read-only</h1>")

    return PortalHandler


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",type=Path,default=SAMPLE)
    modes = parser.add_subparsers(dest="mode",required=True)
    app = modes.add_parser("serve")
    app.add_argument("--port",type=int,default=8765,help="Use 0 for an ephemeral port")
    page = modes.add_parser("render")
    page.add_argument("--query",default="")
    page.add_argument("--category",default="")
    args = parser.parse_args(argv)
    try:
        config = load(args.config)
        if args.mode == "render":
            print(render(config,args.query,args.category))
        else:
            if not 0 <= args.port <= 65535:
                raise ValueError("Port must be 0–65535")
            with HTTPServer(("127.0.0.1",args.port),handler(config)) as server:
                print(f"http://127.0.0.1:{server.server_port}/", flush=True)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    return 0
    except (ValueError,OSError,RecursionError) as exc:
        print(f"internal-it-portal: {exc}",file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

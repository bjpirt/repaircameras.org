"""
HTTP layer for the library app: routes requests to records.py and serves the
static pages. No logic about records lives here.

  GET  /                   table page
  GET  /edit/<id>          edit page
  GET  /compare/<a>/<b>    two records side by side, to settle a suspected duplicate
  GET  /static/<file>      css/js
  GET  /api/meta           vocabularies for the form
  GET  /api/rows           every record (table columns only)
  GET  /api/row/<id>       one record, in full
  GET  /pdf/<id>           the record's raw PDF
  GET  /thumb/<id>         a PNG of its first page (thumbs.py; cached)
  POST /api/preview/<id>   {fields}          -> derived columns, warnings (no save)
  POST /api/row/<id>       {fields, action}  -> saved record, warnings
  GET  /api/products?q=…   products matching a name (for picking one)
  POST /api/products       {make, model, productType, aliases, specs} -> the new product's id
  POST /api/product-type   {id, productType}  -> reclassify a product
  POST /api/product-specs  {id, specs}  -> replace its styles, film, mounts, focal length, aperture
  GET  /api/compare/<a>/<b>                  -> both records
  POST /api/compare/<a>/<b> {decision}       -> both records, after deciding
  GET  /api/process?since=N  the Scan or Process Files run: kind, state, status, log lines after N
  POST /api/process          start a run: {"kind": "process"} (the default) or
                             {"kind": "scan"} (409 if one is going)
  POST /api/process/stop     ask the run to stop
"""

import json
import os
import re
from http import HTTPStatus
from urllib.parse import parse_qs, urlsplit
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import compare, jobs, records, thumbs

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
STATIC_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                ".js": "text/javascript; charset=utf-8"}
FILE_ID = r"([A-Za-z0-9_-]+)"


class Handler(BaseHTTPRequestHandler):
    server_version = "LibraryApp/1"

    # -- routing -------------------------------------------------------------- #

    GET_ROUTES = [
        (r"/", "page_table"),
        (rf"/edit/{FILE_ID}", "page_edit"),
        (rf"/compare/{FILE_ID}/{FILE_ID}", "page_compare"),
        (r"/static/([A-Za-z0-9_.-]+)", "static_file"),
        (r"/api/meta", "api_meta"),
        (r"/api/rows", "api_rows"),
        (rf"/api/row/{FILE_ID}", "api_row"),
        (rf"/api/compare/{FILE_ID}/{FILE_ID}", "api_compare"),
        (rf"/pdf/{FILE_ID}", "pdf"),
        (rf"/thumb/{FILE_ID}", "thumb"),
        (r"/api/process", "api_process"),
        (r"/api/products", "api_products"),
    ]
    POST_ROUTES = [
        (rf"/api/preview/{FILE_ID}", "api_preview"),
        (rf"/api/row/{FILE_ID}", "api_save"),
        (rf"/api/compare/{FILE_ID}/{FILE_ID}", "api_decide"),
        (r"/api/process", "api_process_start"),
        (r"/api/process/stop", "api_process_stop"),
        (r"/api/products", "api_add_product"),
        (r"/api/product-type", "api_product_type"),
        (r"/api/product-specs", "api_product_specs"),
    ]

    def do_GET(self):
        self._dispatch(self.GET_ROUTES)

    def do_POST(self):
        self._dispatch(self.POST_ROUTES)

    def _dispatch(self, routes):
        path = self.path.split("?", 1)[0]
        for pattern, name in routes:
            m = re.fullmatch(pattern, path)
            if m:
                try:
                    getattr(self, name)(*m.groups())
                except records.EditError as e:
                    self._json({"error": str(e)}, e.status)
                except BadRequest as e:
                    self._json({"error": str(e)}, HTTPStatus.BAD_REQUEST)
                return
        self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)

    def log_message(self, fmt, *args):
        if getattr(self.server, "verbose", False):
            super().log_message(fmt, *args)

    # -- pages ---------------------------------------------------------------- #

    def page_table(self):
        self._file(os.path.join(STATIC_DIR, "table.html"))

    def page_edit(self, file_id):
        _store, rows = records.open_library()
        records.find(rows, file_id)                    # 404 for an unknown record
        self._file(os.path.join(STATIC_DIR, "edit.html"))

    def page_compare(self, a_id, b_id):
        _store, rows = records.open_library()
        compare.view(rows, a_id, b_id)                 # 404 for an unknown record
        self._file(os.path.join(STATIC_DIR, "compare.html"))

    def static_file(self, name):
        path = os.path.join(STATIC_DIR, name)
        if os.path.splitext(name)[1] not in STATIC_TYPES or not os.path.isfile(path):
            raise records.EditError("not found", status=404)
        self._file(path)

    # -- api ------------------------------------------------------------------ #

    def api_meta(self):
        _store, rows = records.open_library()
        self._json(records.metadata(rows))

    def api_rows(self):
        _store, rows = records.open_library()
        self._json(records.table_rows(rows))

    def api_row(self, file_id):
        _store, rows = records.open_library()
        self._json(records.record_view(records.find(rows, file_id), rows))

    def api_compare(self, a_id, b_id):
        _store, rows = records.open_library()
        self._json(compare.view(rows, a_id, b_id))

    def api_decide(self, a_id, b_id):
        body = self._body()
        self._json(compare.save_decision(a_id, b_id, body.get("decision", "")))

    def api_preview(self, file_id):
        body = self._body()
        _store, rows = records.open_library()
        row = records.find(rows, file_id)
        self._json(records.preview(row, body.get("fields", {}), rows))

    def api_save(self, file_id):
        body = self._body()
        self._json(records.save_edit(file_id, body.get("fields", {}),
                                     body.get("action", "save")))

    def api_products(self):
        query = parse_qs(urlsplit(self.path).query).get("q", [""])[0]
        self._json(records.search_products(query))

    def api_add_product(self):
        self._json(records.add_product(self._body()))

    def api_product_type(self):
        self._json(records.set_product_type(self._body()))

    def api_product_specs(self):
        self._json(records.set_product_specs(self._body()))

    def api_process(self):
        query = parse_qs(urlsplit(self.path).query)
        try:
            since = int((query.get("since") or ["0"])[0])
        except ValueError:
            raise BadRequest("since must be a number")
        self._json(self.server.job.view(since))

    def api_process_start(self):
        kind = self._body().get("kind") or "process"
        if kind not in self.server.job.commands:
            raise BadRequest(f"unknown run {kind!r}")
        try:
            self.server.job.start(kind)
        except jobs.JobRunning as e:
            self._json({"error": str(e)}, HTTPStatus.CONFLICT)
            return
        self._json(self.server.job.view())

    def api_process_stop(self):
        self.server.job.stop()
        self._json(self.server.job.view())

    def pdf(self, file_id):
        _store, rows = records.open_library()
        path = records.pdf_path(records.find(rows, file_id))
        self._file(path, "application/pdf")

    def thumb(self, file_id):
        _store, rows = records.open_library()
        try:
            path = thumbs.thumbnail(records.find(rows, file_id))
        except thumbs.NoThumbnail as e:
            raise records.EditError(str(e), status=404)
        self._file(path, "image/png")

    # -- responses ------------------------------------------------------------ #

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            raise BadRequest("body is not valid JSON")
        if not isinstance(body, dict):
            raise BadRequest("body must be a JSON object")
        return body

    def _json(self, data, status=HTTPStatus.OK):
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _file(self, path, content_type=None):
        content_type = content_type or STATIC_TYPES[os.path.splitext(path)[1]]
        with open(path, "rb") as f:
            payload = f.read()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)


class BadRequest(Exception):
    pass


def make_server(port: int = 0, host: str = "127.0.0.1", verbose: bool = False):
    """The app's HTTP server, bound to localhost only. port=0 picks a free port."""
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.verbose = verbose
    server.job = jobs.ProcessJob()
    return server

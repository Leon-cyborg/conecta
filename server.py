"""ICE Conecta. Simulador local sin autenticación, exclusivamente para datos de prueba."""
import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3


ROOT = Path(__file__).resolve().parent
FILES = {
    "/index.html": "text/html",
    "/app.js": "text/javascript",
    "/style.css": "text/css",
    "/openapi.json": "application/json",
}
AGENCIES = ("ICE", "CNFL", "RACSA")
PRIORITIES = ("Alta", "Media", "Baja")
NEXT = {"Pendiente": "En curso", "En curso": "Resuelto"}
CASES = "/api/v1/cases"


class Problem(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message


def timestamp(value=None):
    return (value or datetime.now(timezone.utc)).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def connect(path):
    db = sqlite3.connect(path, timeout=8)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def add_case(db, origin, title, target, priority, note, at, key=None):
    row = db.execute("""
        INSERT INTO cases (origin,title,target,priority,status,created_at,updated_at,request_key)
        VALUES (?,?,?,?,'Pendiente',?,?,?)
    """, (origin, title, target, priority, at, at, key))
    db.execute("INSERT INTO events VALUES (?,?, 'Pendiente',?,?)",
               (row.lastrowid, origin, note, at))
    return row.lastrowid


def advance(db, case_id, agency, status, note, at):
    case = db.execute("SELECT target,status FROM cases WHERE id=?", (case_id,)).fetchone()
    if not case:
        raise Problem(404, "No se encontró la solicitud.")
    if agency != case["target"]:
        raise Problem(403, "Solo la entidad destinataria puede cambiar el estado.")
    if NEXT.get(case["status"]) != status:
        raise Problem(409, "Transición inválida. Actualice la solicitud y revise su estado.")
    db.execute("UPDATE cases SET status=?,updated_at=? WHERE id=?", (status, at, case_id))
    db.execute("INSERT INTO events VALUES (?,?,?,?,?)", (case_id, agency, status, note, at))


def initialize(path):
    with closing(connect(path)) as db, db:
        db.executescript("""
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS cases (
                id INTEGER PRIMARY KEY, origin TEXT NOT NULL, title TEXT NOT NULL,
                target TEXT NOT NULL, priority TEXT NOT NULL, status TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL, request_key TEXT,
                UNIQUE(origin, request_key), CHECK(origin <> target)
            );
            CREATE TABLE IF NOT EXISTS events (
                case_id INTEGER NOT NULL REFERENCES cases(id), agency TEXT NOT NULL,
                status TEXT NOT NULL, note TEXT NOT NULL, at TEXT NOT NULL,
                UNIQUE(case_id,status)
            );
        """)
        if db.execute("SELECT 1 FROM cases LIMIT 1").fetchone():
            return
        # Antigüedad en horas, horas hasta el cierre (0 en curso, None pendiente).
        samples = [
            (128, 20, "ICE", "CNFL", "Media", "Validación de inventario de postes", "Cotejar el lote de prueba 01."),
            (102, 36, "CNFL", "RACSA", "Alta", "Revisión del enlace de respaldo", "Confirmar disponibilidad del enlace alterno."),
            (83, 12, "RACSA", "ICE", "Media", "Ampliación de capacidad de transporte", "Validar la capacidad del tramo norte."),
            (62, 22, "ICE", "RACSA", "Baja", "Reporte de disponibilidad mensual", "Consolidar las mediciones del mes anterior."),
            (54, 18, "RACSA", "CNFL", "Media", "Inspección de acometida eléctrica", "Coordinar revisión del sitio piloto."),
            (32, 0, "CNFL", "ICE", "Alta", "Coordinación de mantenimiento de red", "Confirmar ventana de trabajo conjunta."),
            (26, 9, "CNFL", "RACSA", "Media", "Prueba de telemetría", "Verificar la recepción de eventos simulados."),
            (18, None, "ICE", "CNFL", "Baja", "Actualización del mapa de cobertura", "Compartir zonas de servicio del piloto."),
            (11, 0, "ICE", "RACSA", "Media", "Sincronización del catálogo de servicios", "Validar los códigos del ambiente de pruebas."),
            (8, None, "RACSA", "ICE", "Media", "Acceso a infraestructura compartida", "Revisar la visita técnica propuesta."),
            (5, 0, "RACSA", "CNFL", "Alta", "Verificación de suministro eléctrico", "Comprobar continuidad en el nodo de prueba."),
            (1, None, "CNFL", "ICE", "Alta", "Intermitencia en enlace de fibra óptica", "Revisar alertas del corredor central."),
        ]
        now = datetime.now(timezone.utc)
        for age, duration, origin, target, priority, title, note in samples:
            start = now - timedelta(hours=age)
            cid = add_case(db, origin, title, target, priority, note, timestamp(start))
            if duration is not None:
                advance(db, cid, target, "En curso", "Asignada al equipo técnico de prueba.",
                        timestamp(start + timedelta(hours=2)))
            if duration:
                advance(db, cid, target, "Resuelto", "Validación completada en el simulador.",
                        timestamp(start + timedelta(hours=duration)))


def read_cases(db, cid=None):
    where = "" if cid is None else " WHERE id=?"
    args = () if cid is None else (cid,)
    rows = db.execute("""
        SELECT id,title,origin,target,status,priority,created_at,updated_at FROM cases
    """ + where + " ORDER BY updated_at DESC,id DESC", args)
    cases = {r["id"]: dict(r, history=[]) for r in rows}
    events = db.execute("SELECT case_id,agency,status,note,at FROM events" +
                        ("" if cid is None else " WHERE case_id=?") + " ORDER BY rowid", args)
    for event in events:
        data = dict(event)
        cases[data.pop("case_id")]["history"].append(data)
    return list(cases.values())


def kpis(db):
    return dict(db.execute("""
        SELECT count(*) AS total, count(*) FILTER (WHERE status='Pendiente') AS pending,
               count(*) FILTER (WHERE status='En curso') AS in_progress,
               count(*) FILTER (WHERE status='Resuelto') AS resolved,
               coalesce(round(100.0 * sum(status='Resuelto') / count(*), 1), 0) AS resolution_rate,
               round(avg(CASE WHEN status='Resuelto' THEN
                 (julianday(updated_at) - julianday(created_at)) * 24 END), 2) AS avg_resolution_hours
        FROM cases
    """).fetchone())


def field(data, name, maximum, default=None):
    value = data.get(name, default)
    if not isinstance(value, str) or len(value) > maximum or (default is None and not value.strip()):
        raise Problem(400, f"Valor inválido para {name} (máximo {maximum} caracteres).")
    value.encode("utf-8")
    return value.strip()


def create_case(db, agency, data, key):
    if data.keys() - {"title", "target", "priority", "note"}:
        raise Problem(400, "La solicitud contiene campos desconocidos.")
    title = field(data, "title", 160)
    target = data.get("target")
    priority = data.get("priority", "Media")
    note = field(data, "note", 2000, "")
    if target not in AGENCIES or target == agency:
        raise Problem(400, "Seleccione otra entidad como destino.")
    if priority not in PRIORITIES:
        raise Problem(400, "Prioridad inválida.")
    if key is not None:
        if not re.fullmatch(r"[!-~]{1,128}", key):
            raise Problem(400, "Idempotency-Key inválida.")
        prior = db.execute("SELECT id FROM cases WHERE origin=? AND request_key=?", (agency, key)).fetchone()
        if prior:
            case = read_cases(db, prior["id"])[0]
            if (case["title"], case["target"], case["priority"], case["history"][0]["note"]) != (
                    title, target, priority, note):
                raise Problem(409, "Ya se utilizó esta clave para otra solicitud.")
            return 200, case
    cid = add_case(db, agency, title, target, priority, note, timestamp(), key)
    return 201, read_cases(db, cid)[0]


class Handler(BaseHTTPRequestHandler):
    server_version = "ConectaDemo"
    timeout = 10

    def send_data(self, code, payload, mime="application/json"):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def read_body(self):
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch("[0-9]+", length) or len(self.headers.get_all("Content-Length", [])) != 1 or "Transfer-Encoding" in self.headers:
            raise Problem(400, "Longitud inválida.")
        size = int(length)
        if size > 32768:
            # Evitar que Windows reinicie la conexión antes de entregar el error.
            self.rfile.read(min(size, 1024 * 1024))
            raise Problem(413, "El máximo permitido es 32 KiB.")
        raw = self.rfile.read(size)
        if len(raw) != size:
            raise Problem(400, "Cuerpo incompleto.")
        return raw

    def body(self, raw):
        if self.headers.get_content_type() != "application/json":
            raise Problem(415, "Se requiere application/json.")
        data = json.loads(raw.decode())
        if not isinstance(data, dict):
            raise Problem(400, "Se esperaba un objeto JSON.")
        return data

    def route(self):
        if self.command in ("POST", "PATCH"):
            raw = self.read_body()
        hosts = {f"{host}:{self.server.server_port}" for host in ("127.0.0.1", "localhost")}
        host = self.headers.get("Host", "").lower()
        if host not in hosts or self.headers.get("Origin", "http://" + host) != "http://" + host:
            raise Problem(403, "Origen no permitido.")
        path = self.path.partition("?")[0]
        if self.command == "GET":
            if path == "/":
                path = "/index.html"
            if path in FILES and (ROOT / path[1:]).is_file():
                return 200, (ROOT / path[1:]).read_bytes(), FILES[path]
            with closing(connect(self.server.db_path)) as db:
                db.execute("BEGIN")
                if path == CASES:
                    return 200, read_cases(db)
                if path == "/api/v1/kpis":
                    return 200, kpis(db)
        elif self.command in ("PATCH", "POST"):
            match = re.fullmatch(CASES + r"/([1-9][0-9]{0,18})", path)
            if (self.command == "POST" and path != CASES) or (self.command == "PATCH" and not match):
                raise Problem(404, "Ruta desconocida.")
            agency = self.headers.get("X-Agency")
            if agency not in AGENCIES:
                raise Problem(400, "X-Agency debe indicar ICE, CNFL o RACSA.")
            data = self.body(raw)
            with closing(connect(self.server.db_path)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                if self.command == "POST":
                    return create_case(db, agency, data, self.headers.get("Idempotency-Key"))
                if data.keys() - {"status", "note"} or data.get("status") not in ("Pendiente", "En curso", "Resuelto"):
                    raise Problem(400, "Revise el estado y los campos enviados.")
                cid = int(match[1])
                if cid > 2**63 - 1:
                    raise Problem(404, "Identificador desconocido.")
                advance(db, cid, agency, data["status"], field(data, "note", 2000, ""), timestamp())
                return 200, read_cases(db, cid)[0]
        raise Problem(404, "Ruta desconocida.")

    def dispatch(self):
        try:
            response = self.route()
        except Problem as error:
            response = error.code, {"error": error.message}
        except (ValueError, RecursionError):
            response = 400, {"error": "Contenido JSON inválido."}
        except (sqlite3.Error, OSError) as exc:
            self.log_error("%s", exc)
            response = 503, {"error": "Almacenamiento local no disponible."}
        self.send_data(*response)

    do_GET = do_POST = do_PATCH = dispatch


def create_server(port=8765, db_path=ROOT / "demo.sqlite3"):
    initialize(db_path)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.db_path = db_path
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", type=Path, default=ROOT / "demo.sqlite3")
    args = parser.parse_args()
    with create_server(args.port, args.db) as server:
        print(f"ICE Conecta · demo local en http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

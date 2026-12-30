"""Ejecutar desde ice-conecta con python -B -m unittest -v test_api."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import unittest

import server


class ApiTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "demo.sqlite"
        self.start_server()

    def start_server(self):
        httpd = server.create_server(port=0, db_path=str(self.db))
        self.address = httpd.server_address
        worker = threading.Thread(target=httpd.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(httpd.shutdown)

    def call(self, method="GET", path="/api/v1/cases", body=None, expected=200,
             agency=None, **headers):
        if agency:
            headers["X-Agency"] = agency
        if body is not None:
            headers.setdefault("Content-Type", "application/json")
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
        conn = HTTPConnection(*self.address, timeout=5)
        try:
            conn.request(method, path, body, headers)
            response = conn.getresponse()
            raw = response.read()
            self.assertIn(response.status, expected if isinstance(expected, tuple)
                          else (expected,), raw[:250])
            result = json.loads(raw)
            if response.status >= 400:
                self.assertTrue(result["error"])
            return result
        finally:
            conn.close()

    def create(self, **extra):
        return self.call("POST", body={"title": "Prueba de conexión", "target": "CNFL",
                                       "note": "Coordinar revisión.", **extra},
                         expected=201, agency="ICE")

    def test_workflow_and_kpis(self):
        before = self.call(path="/api/v1/kpis")
        case = self.create()
        self.assertEqual((case["origin"], case["target"], case["priority"], case["status"]),
                         ("ICE", "CNFL", "Media", "Pendiente"))
        path = f"/api/v1/cases/{case['id']}"
        self.assertEqual(self.call(path="/api/v1/kpis")["pending"], before["pending"] + 1)
        change = {"status": "En curso", "note": "Revisión iniciada"}
        for other in ("ICE", "RACSA"):
            self.call("PATCH", path, change, 403, other)
        self.call("PATCH", path, {"status": "Resuelto"}, 409, "CNFL")
        self.call("PATCH", path, change, 200, "CNFL")
        self.call("PATCH", path, change, 409, "CNFL")
        done = self.call("PATCH", path, {"status": "Resuelto", "note": "Listo"}, 200, "CNFL")
        self.call("PATCH", path, change, 409, "CNFL")
        self.assertEqual([(e["agency"], e["status"], e["note"]) for e in done["history"]],
                         [("ICE", "Pendiente", "Coordinar revisión."),
                          ("CNFL", "En curso", "Revisión iniciada"),
                          ("CNFL", "Resuelto", "Listo")])
        self.assertIn(done, self.call())
        after = self.call(path="/api/v1/kpis")
        self.assertEqual(after["total"], before["total"] + 1)
        self.assertEqual(after["resolved"], before["resolved"] + 1)
        self.assertEqual(after["in_progress"] + after["pending"] + after["resolved"], after["total"])
        self.assertAlmostEqual(after["resolution_rate"], 100 * after["resolved"] / after["total"], delta=.051)
        self.assertGreaterEqual(after["avg_resolution_hours"], 0)

    def test_retries_and_persistence(self):
        before = len(self.call())
        body = {"title": "Enlace", "target": "RACSA"}
        headers = {"Idempotency-Key": "prueba-001"}

        def submit(_):
            return self.call("POST", body=body, expected=(200, 201), agency="ICE", **headers)

        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(submit, range(3)))
        self.assertEqual(len({case["id"] for case in results}), 1)
        self.assertEqual(len(self.call()), before + 1)
        self.start_server()  # Otra instancia sobre el mismo archivo temporal.
        self.assertEqual(self.call("POST", body=body, agency="ICE", **headers), results[0])
        self.call("POST", body={**body, "title": "Otro"}, expected=409, agency="ICE", **headers)
        self.call("POST", body=body, expected=201, agency="CNFL", **headers)
        self.assertEqual(len(self.call()), before + 2)

    def test_concurrent_transitions(self):
        case = self.create()
        path = f"/api/v1/cases/{case['id']}"

        def advance(_):
            return self.call("PATCH", path, {"status": "En curso"}, (200, 409), "CNFL")

        with ThreadPoolExecutor(max_workers=3) as pool:
            updates = list(pool.map(advance, range(3)))
        self.assertEqual(sum("error" in update for update in updates), 2)
        saved = next(row for row in self.call() if row["id"] == case["id"])
        self.assertEqual([step["status"] for step in saved["history"]], ["Pendiente", "En curso"])

    def test_validation(self):
        before = self.call()
        body = {"title": "Enlace", "target": "RACSA"}
        for invalid in (None, "OTRA"):
            self.call("POST", body=body, expected=400, agency=invalid)
        for invalid in ({"title": " "}, {"title": "x" * 161}, {"target": "ICE"},
                        {"target": "OTRA"}, {"priority": "Urgente"}, {"note": "x" * 2001},
                        {"origin": "CNFL"}, {"status": "Resuelto"}):
            self.call("POST", body={**body, **invalid}, expected=400, agency="ICE")
        self.call("POST", body=b"{", expected=400, agency="ICE")
        self.call("POST", body=b"x" * 32769, expected=413, agency="ICE")
        self.call("POST", body=body, expected=415, agency="ICE", **{"Content-Type": "text/plain"})
        self.call("PATCH", "/api/v1/cases/999999999", {"status": "En curso"}, 404, "CNFL")
        self.call(expected=403, Host="otro.invalid")
        self.call(expected=403, Origin="https://otro.invalid")
        self.call(path="/server.py", expected=404)
        self.assertEqual(self.call(), before)

    def test_contract(self):
        doc = self.call(path="/openapi.json")
        self.assertEqual(doc, json.loads(Path(__file__).with_name("openapi.json").read_text("utf-8")))
        schemas = doc["components"]["schemas"]
        for case in self.call() + [self.create()]:
            self.assertEqual(set(case), set(schemas["Case"]["required"]))
            self.assertTrue(case["history"])
            for entry in case["history"]:
                self.assertEqual(set(entry), set(schemas["Entry"]["required"]))
        self.assertEqual(set(self.call(path="/api/v1/kpis")), set(schemas["Kpis"]["required"]))


if __name__ == "__main__":
    unittest.main()

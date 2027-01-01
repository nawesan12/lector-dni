import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from lector_dni_cliente import ErrorLector, Lector


class _Falso(BaseHTTPRequestHandler):
    respuesta = (200, {})
    ultimo: dict = {}

    def do_POST(self):
        largo = int(self.headers["Content-Length"])
        _Falso.ultimo = {"ruta": self.path, "auth": self.headers.get("Authorization"),
                         "cuerpo": self.rfile.read(largo).decode("latin-1")}
        estado, cuerpo = _Falso.respuesta
        b = json.dumps(cuerpo).encode()
        self.send_response(estado)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


class Pruebas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), _Falso)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}/"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_lee(self):
        _Falso.respuesta = (200, {"ok": True, "confianza": "alta", "datos": {"numero": "30123456", "extra": 1},
                                  "edad": 41, "avisos": [{"codigo": "reflejo", "mensaje": "x"}],
                                  "imagenes": [{"indice": 0, "lado": "frente", "nuevo": True}],
                                  "recortes": {"cara": "data:image/jpeg;base64,/9j/"}})
        l = Lector(self.url, token="secreto").leer(b"%PDF-1", frente=b"\xff\xd8", dorso=b"\x89PNG\r\n\x1a\nx",
                                                    exhaustivo=True, recortes=True)
        self.assertTrue(l.ok and l.al_menos("media") and l.tiene("reflejo") and not l.tiene("dni_vencido"))
        self.assertEqual((l.datos.numero, l.datos.apellido, l.edad), ("30123456", "", 41))
        self.assertEqual(l.imagenes[0].lado, "frente")
        u = _Falso.ultimo
        self.assertEqual(u["ruta"], "/v1/leer?exhaustivo=1&recortes=1")
        self.assertEqual(l.recorte("cara"), b"\xff\xd8\xff")
        self.assertIsNone(l.recorte("dorso"))
        self.assertEqual(u["auth"], "Bearer secreto")
        for parte in ('name="frente"', 'name="dorso"', 'name="fotos"', "image/png", "application/pdf"):
            self.assertIn(parte, u["cuerpo"])

    def test_esperado_en_el_cuerpo(self):
        _Falso.respuesta = (200, {"ok": True, "comparacion": {"coincide": True, "campos": {"numero": "si"}}})
        l = Lector(self.url).leer(b"x", esperado={"numero": "30123456", "apellido": "Gómez"})
        self.assertTrue(l.comparacion["coincide"])
        u = _Falso.ultimo
        self.assertEqual(u["ruta"], "/v1/leer")
        cuerpo = u["cuerpo"].encode("latin-1").decode()
        self.assertIn('name="esperado"', cuerpo)
        self.assertIn('{"numero": "30123456", "apellido": "Gómez"}', cuerpo)

    def test_error(self):
        _Falso.respuesta = (413, {"codigo": "foto_muy_pesada", "mensaje": "Cada foto puede pesar hasta 10 MB."})
        with self.assertRaises(ErrorLector) as e:
            Lector(self.url).leer(b"x")
        self.assertEqual((e.exception.estado, e.exception.codigo), (413, "foto_muy_pesada"))
        self.assertIsNone(_Falso.ultimo["auth"])

    def test_sin_fotos(self):
        with self.assertRaises(ErrorLector) as e:
            Lector(self.url).leer()
        self.assertEqual(e.exception.codigo, "sin_fotos")


if __name__ == "__main__":
    unittest.main()

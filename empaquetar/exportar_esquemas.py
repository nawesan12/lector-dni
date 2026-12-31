"""Regenera esquema/lectura.schema.json y esquema/openapi.json desde lector_dni/modelos.py.
Uso: python empaquetar/exportar_esquemas.py  (la prueba test_esquemas_al_dia avisa si te olvidaste)."""

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


def esquemas() -> dict[str, str]:
    from lector_dni import modelos, servidor

    lectura = modelos.Lectura.model_json_schema()
    lectura = {"$schema": "https://json-schema.org/draft/2020-12/schema",
               "$id": "https://github.com/nawesan12/lector-dni/esquema/lectura.schema.json", **lectura}
    servidor.app.openapi_schema = None
    return {
        "esquema/lectura.schema.json": json.dumps(lectura, ensure_ascii=False, indent=2) + "\n",
        "esquema/openapi.json": json.dumps(servidor.app.openapi(), ensure_ascii=False, indent=2) + "\n",
    }


if __name__ == "__main__":
    for ruta, texto in esquemas().items():
        (RAIZ / ruta).write_text(texto, encoding="utf-8")
        print("escrito", ruta)

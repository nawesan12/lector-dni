import json

from lector_dni.__main__ import main

from . import sinteticos as s


def test_cli_compara_y_sale_segun_coincida(tmp_path, capsys):
    foto = tmp_path / "frente.jpg"
    foto.write_bytes(s.foto(s.frente(s.Persona()), semilla=41))
    assert main([str(foto), "--esperado", '{"numero": "30123456", "apellido": "gomez"}']) == 0
    assert json.loads(capsys.readouterr().out)["comparacion"]["coincide"] is True
    assert main([str(foto), "--esperado", '{"numero": "30123457"}']) == 1
    assert json.loads(capsys.readouterr().out)["comparacion"]["campos"] == {"numero": "no"}
    assert main([str(foto), "--esperado", '{"dni": "1"}']) == 2
    assert "--esperado" in capsys.readouterr().err

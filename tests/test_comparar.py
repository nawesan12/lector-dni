import pytest

from lector_dni import comparar

DATOS = {"numero": "30123456", "apellido": "GONZÁLEZ RODRÍGUEZ", "nombres": "MARÍA FLORENCIA",
         "sexo": "F", "nacimiento": "1983-12-10", "cuil": "27301234564"}


def _campos(esperado, datos=DATOS, ok=True):
    return comparar.comparar(datos, ok, comparar.validar(esperado))


def test_todo_igual_aunque_cambie_la_forma():
    r = _campos({"numero": "30.123.456", "apellido": "gonzalez rodriguez", "nombres": "Florencia María",
                 "sexo": "f", "nacimiento": "10/12/1983", "cuil": "27-30123456-4"})
    assert r == {"coincide": True, "campos": {k: "si" for k in
                                              ("numero", "apellido", "nombres", "sexo", "nacimiento", "cuil")}}


def test_nombre_de_menos_o_de_mas_es_parcial():
    assert _campos({"nombres": "María"})["campos"]["nombres"] == "parcial"
    assert _campos({"nombres": "María Florencia Sol"})["campos"]["nombres"] == "parcial"
    assert _campos({"nombres": "María"})["coincide"] is False


def test_una_letra_en_un_nombre_largo_es_parcial_y_en_uno_corto_no():
    assert _campos({"apellido": "Gonzales Rodriguez"})["campos"]["apellido"] == "parcial"
    assert _campos({"nombres": "Mario Florencia"})["campos"]["nombres"] == "no"


def test_mrz_cortada():
    datos = dict(DATOS, nombres="MARIA FLOR")
    assert _campos({"nombres": "María Florencia"}, datos)["campos"]["nombres"] == "parcial"


def test_distinto_y_sin_leer():
    r = _campos({"numero": "30123457", "apellido": "Pérez"}, dict(DATOS, apellido=""))
    assert r == {"coincide": False, "campos": {"numero": "no", "apellido": "sin_leer"}}


def test_lectura_no_confiable_no_coincide():
    assert _campos({"numero": "30123456"}, ok=False) == {"coincide": False, "campos": {"numero": "si"}}


@pytest.mark.parametrize("malo", [[], {"dni": "1"}, {"numero": " "}, {"nacimiento": "ayer"}])
def test_esperado_invalido(malo):
    with pytest.raises(comparar.EsperadoInvalido):
        comparar.validar(malo)

from datetime import date

from lector_dni import frente, mrz, pdf417

HOY = date(2026, 12, 31)


# ---------------------------------------------------------------- MRZ


def test_digito_control_ejemplo_oaci():
    # Ejemplo TD1 del Doc 9303 de la OACI.
    assert mrz.digito_control("D23145890") == 7
    assert mrz.digito_control("740812") == 2
    assert mrz.digito_control("120415") == 9


R = ["IDARG30123456<2<<<<<<<<<<<<<<<", "8505121F3108206ARG<<<<<<<<<<<6", "GOMEZ<<MARIA<LAURA<<<<<<<<<<<<"]


def test_mrz_limpia():
    m = mrz.parsear_td1(*R, hoy=HOY)
    assert m.valido
    assert (m.numero, m.nacimiento, m.vencimiento, m.sexo) == ("30123456", date(1985, 5, 12), date(2031, 8, 20), "F")
    assert (m.apellido, m.nombres, m.nacionalidad) == ("GOMEZ", "MARIA LAURA", "ARG")


def test_mrz_con_confusiones_del_ocr():
    # O por 0, l por 1, espacios, «<» leído como «K» y basura alrededor.
    texto = "REPUBLICA ARGENTINA\nIDARG3O123456K2<<<<<<<<<<<<<<<\n85O5l2lF31O82O6ARG<<<< <<<<<<<6\nGOMEZ<<MARIA<LAURA<<<<KKK<<<<<\n"
    m = mrz.buscar(texto, HOY)
    assert m and m.valido
    assert m.numero == "30123456"
    assert m.nombres == "MARIA LAURA"


def test_mrz_un_digito_mal_queda_como_candidato():
    r2 = R[1].replace("850512", "860512")  # un 5 leído como 6
    m = mrz.parsear_td1(R[0], r2, R[2], hoy=HOY)
    assert not m.controles["nacimiento"] and not m.valido
    assert "1985-05-12" in m.candidatos["nacimiento"]


def test_mrz_un_digito_mal_siempre_se_detecta():
    import itertools
    for i, alt in itertools.product(range(6), "0123456789"):
        nac = "850512"
        if nac[i] != alt:
            m = mrz.parsear_td1(R[0], R[1].replace(nac, nac[:i] + alt + nac[i + 1:]), R[2], hoy=HOY)
            assert not m.controles["nacimiento"] and not m.valido, (i, alt)


def test_mrz_numero_ambiguo_no_se_adivina():
    r1 = R[0].replace("30123456", "30123458")  # un 6 leído como 8: hay dos salidas que cierran
    m = mrz.parsear_td1(r1, R[1], R[2], hoy=HOY)
    assert not m.controles["numero"] and not m.corregido
    assert "30123456" in m.candidatos["numero"]


def test_mrz_que_no_cierra_no_es_valida():
    r2 = R[1].replace("850512", "850513")
    m = mrz.parsear_td1(R[0], r2, R[2], hoy=HOY)
    assert not m.valido


def test_mrz_de_otro_pais_no_sirve():
    assert mrz.parsear_td1("I<UTOD231458907<<<<<<<<<<<<<<<", "7408122F1204159UTO<<<<<<<<<<<6",
                           "ERIKSSON<<ANNA<MARIA<<<<<<<<<<", hoy=HOY) is None


def test_mrz_siglo_del_nacimiento():
    nac = "050101"
    r2 = f"{nac}{mrz.digito_control(nac)}M3108206ARG<<<<<<<<<<<0"
    m = mrz.parsear_td1(R[0], r2, R[2], hoy=HOY)
    assert m.nacimiento == date(2005, 1, 1)
    nac = "300101"
    r2 = f"{nac}{mrz.digito_control(nac)}M3108206ARG<<<<<<<<<<<0"
    assert mrz.parsear_td1(R[0], r2, R[2], hoy=HOY).nacimiento == date(1930, 1, 1)


# ---------------------------------------------------------------- PDF417


def test_pdf417_2012():
    c = pdf417.parsear("00412345678@GOMEZ@MARIA LAURA@F@30123456@A@12/05/1985@20/08/2016@277")
    assert c.formato == "2012"
    assert (c.numero, c.apellido, c.nombres, c.sexo) == ("30123456", "GOMEZ", "MARIA LAURA", "F")
    assert (c.nacimiento, c.emision, c.tramite, c.ejemplar) == (date(1985, 5, 12), date(2016, 8, 20), "00412345678", "A")


def test_pdf417_2012_sin_codigo_final_y_con_enie():
    c = pdf417.parsear("00498765432@MUÑOZ DE LA PEÑA@JOSÉ@M@8765432@B@01/02/1970@03/04/2019")
    assert c.numero == "8765432" and c.apellido == "MUÑOZ DE LA PEÑA" and c.nombres == "JOSÉ"


def test_pdf417_2009():
    c = pdf417.parsear("@30123456    @A@1@GOMEZ@MARIA LAURA@ARGENTINA@12/05/1985@F@20/08/2011@00012345678@7051 "
                       "@20/08/2026@412@0@ILR:2.01 C:110708.02 (GM/EXE-MOVE-HM)@UNIDAD #02 || S/N: 0040>2008>>0019@")
    assert c.formato == "2009"
    assert (c.numero, c.apellido, c.nacionalidad, c.sexo) == ("30123456", "GOMEZ", "ARGENTINA", "F")
    assert (c.nacimiento, c.vencimiento) == (date(1985, 5, 12), date(2026, 8, 20))


def test_pdf417_con_comillas_en_vez_de_arroba():
    c = pdf417.parsear('00412345678"GOMEZ"MARIA LAURA"F"30123456"A"12/05/1985"20/08/2016"277')
    assert c and c.numero == "30123456"


def test_pdf417_que_no_es_un_dni():
    assert pdf417.parsear("https://ejemplo.com") is None
    assert pdf417.parsear("a@b@c@d@e@f") is None


def test_pdf417_por_forma():
    c = pdf417.parsear("X@GOMEZ@MARIA@30123456@F@12/05/1985@20/08/2016@00412345678@Y")
    assert c and c.numero == "30123456" and c.nacimiento == date(1985, 5, 12)


# ---------------------------------------------------------------- texto del frente


def test_texto_frente():
    t = """REPUBLICA ARGENTINA - MERCOSUR
    DOCUMENTO NACIONAL DE IDENTIDAD
    Apellido / Surname
    GOMEZ
    Nombre / Name
    MARIA LAURA
    Sexo / Sex
    F
    Fecha de nacimiento / Date of birth
    12 MAY/ MAY 1985
    Fecha de emisión / Date of issue
    20 AGO/ AUG 2016
    Fecha de vencimiento / Date of expiry
    20 AGO/ AUG 2031
    Documento / Document
    30.123.456
    Trámite N° 00412345678"""
    f = frente.parsear(t, HOY)
    assert (f.numero, f.apellido, f.nombres, f.sexo) == ("30123456", "GOMEZ", "MARIA LAURA", "F")
    assert (f.nacimiento, f.emision, f.vencimiento) == (date(1985, 5, 12), date(2016, 8, 20), date(2031, 8, 20))
    assert f.tramite == "00412345678"


def test_mrz_sin_el_renglon_de_los_nombres():
    m = mrz.buscar(f"basura\n{R[0]}\n{R[1]}\nEYY\n", HOY)
    assert m and m.controles["numero"] and m.controles["nacimiento"] and m.controles["compuesto"]
    assert m.apellido == ""


def test_fusion_toma_los_nombres_de_otra_lectura():
    a = mrz.buscar(f"{R[0]}\n{R[1]}\n", HOY)
    b = mrz.buscar(f"{R[0]}\n{R[1].replace('850512', '850612')}\n{R[2]}\n", HOY)
    f = mrz.fusionar([a, b], HOY)
    assert f.valido and f.apellido == "GOMEZ" and f.nacimiento == date(1985, 5, 12)


# ---------------------------------------------------------------- CUIL

from lector_dni import cuil  # noqa: E402


def test_cuil_digito():
    assert cuil.digito("2030123456") is not None
    assert cuil.valido(cuil.formatear("20" + "30123456" + str(cuil.digito("2030123456"))))
    assert not cuil.valido("20-30123456-0") or cuil.digito("2030123456") == 0


def test_cuil_en_el_ocr_del_dorso():
    d = cuil.digito("2730123456")
    # Guiones leídos como «4» o perdidos, «O» por cero: igual aparece.
    for texto in (f"CUIL: 27-30123456-{d}", f"CUL274301234564{d}", f"CUIL 27301234S6{d}"):
        assert cuil.buscar([texto], "30123456") == f"2730123456{d}", texto
    assert cuil.buscar(["CUIL: 27-30123456-X"], "30123456") == ""
    assert cuil.buscar([f"CUIL: 27-30123456-{d}"], "11111111") == ""

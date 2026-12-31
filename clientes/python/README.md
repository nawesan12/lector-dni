# lector-dni-cliente (Python)

Cliente liviano de la API del [lector de DNI argentino](https://github.com/nawesan12/lector-dni): sólo la biblioteca estándar, Python 3.9+. Sirve para Django, Flask, FastAPI, Lambda, etc., cuando el lector corre en otro lado (Docker). Para leer en la misma máquina sin servidor, instalá el motor: `pip install lector-dni`.

```bash
pip install "git+https://github.com/nawesan12/lector-dni#subdirectory=clientes/python"
```

```python
from lector_dni_cliente import Lector, ErrorLector

lector = Lector("https://lector.ejemplo.com", token="…")
try:
    l = lector.leer(frente="frente.jpg", dorso="dorso.jpg")  # rutas o bytes; JPG, PNG, WebP, HEIC o PDF
except ErrorLector as e:
    print(e.codigo, e.mensaje)  # token_invalido, foto_muy_pesada, ocupado…
else:
    if l.ok:
        print(l.datos.numero, l.datos.nacimiento, l.datos.cuil)
    if l.tiene("fuentes_no_coinciden"):
        ...
```

También acepta las fotos sueltas en cualquier orden (`lector.leer(foto1, foto2)`), las dos caras en una sola foto, o un PDF. `exhaustivo=True` además lee el texto del frente para cruzarlo. `l.crudo` tiene el JSON tal cual vino.

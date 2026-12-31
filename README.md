# lector-dni

Lee los datos del **DNI argentino** a partir de fotos del frente y el dorso: número, apellido, nombres,
sexo, nacimiento, emisión, vencimiento, trámite y ejemplar. Cruza tres fuentes y te dice cuánto
confiar en la lectura.

| Fuente | Dónde está | Cómo se lee | Qué tan confiable |
|---|---|---|---|
| **Código PDF417** | frente (DNI tarjeta desde 2012) o dorso (2009-2012) | [zxing-cpp](https://github.com/zxing-cpp/zxing-cpp) | alta: tiene corrección de errores propia |
| **MRZ** (las 3 líneas con `<<<`) | dorso | Tesseract con un modelo OCR-B | alta: cada campo trae su dígito de control |
| **Texto impreso** | frente | Tesseract | baja: sólo de respaldo |

Las fotos pueden llegar en cualquier orden, torcidas, en perspectiva, con fondo y en JPG, PNG, WebP o
HEIC (iPhone). El lector busca la tarjeta, la endereza, prueba las cuatro orientaciones y detecta solo
qué foto es el frente y cuál el dorso.

```
$ lector-dni frente.jpg dorso.heic
{
  "ok": true,
  "confianza": "alta",
  "datos": { "numero": "30123456", "apellido": "GOMEZ", "nombres": "MARIA LAURA", "sexo": "F",
             "nacimiento": "1985-05-12", "emision": "2016-08-20", "vencimiento": "2031-08-20",
             "tramite": "00412345678", "ejemplar": "A", "nacionalidad": "ARG" },
  "fuentes": { "numero": "pdf417", "vencimiento": "mrz", ... },
  "edad": 41,
  "vencido": false,
  "verificaciones": { "pdf417": true, "mrz": true, "coinciden": { "numero": true, "nacimiento": true, ... } },
  "avisos": [],
  ...
}
```

(Datos inventados. El esquema completo está en [`esquema/lectura.schema.json`](esquema/lectura.schema.json).)

## Confianza

- **alta**: dos fuentes independientes (código y MRZ) coinciden en número y nacimiento.
- **media**: una sola fuente con verificación propia (el código, o la MRZ con sus 4 controles). Sumá la
  otra cara para llegar a alta.
- **baja**: sólo se leyó el texto impreso, o **las fuentes se contradicen** (aviso `fuentes_no_coinciden`).
  Puede ser el frente de un DNI y el dorso de otro, o un documento adulterado.
- **nula**: no se encontró un DNI.

`ok` es `true` cuando hay número y nacimiento con confianza alta o media.

Qué **no** hace: no comprueba que el DNI sea auténtico, no compara la foto con una selfie y no consulta
al RENAPER. Te da los datos impresos bien leídos y te avisa si no cierran entre sí.

### Decisiones de diseño

- **No adivina.** Cuando un campo de la MRZ no cierra su dígito de control, las variantes que sí
  cerrarían quedan como *candidatos*. Sólo se usan si coinciden con otra fuente (el código o el
  frente), nunca solas: cambiar un carácter puede dar un valor equivocado que igual cierra el campo y
  el compuesto. Hay una prueba que lo verifica con todos los dígitos posibles.
- **Varias lecturas, campo por campo.** La MRZ se lee con distintas escalas y segmentaciones de
  Tesseract, y de cada campo se toma la lectura que cierra su control. Al final, el control compuesto
  se recalcula sobre la unión.
- **Un control de módulo 10 cierra de casualidad 1 de cada 10 veces.** Por eso un campo con más de 2
  letras convertidas a número no cuenta como verificado, y el número tiene que tener la forma del DNI
  (7 u 8 dígitos).
- **Los nombres de la MRZ no tienen control**: si salen sólo de ahí, va el aviso `nombres_sin_verificar`.

## Cómo usarlo

### 1. Docker (lo más simple: trae todo)

```bash
docker run --rm -p 8080:8080 ghcr.io/nawesan12/lector-dni
# abrí http://localhost:8080 para la mini web, o:
curl -F frente=@frente.jpg -F dorso=@dorso.jpg http://localhost:8080/v1/leer
```

Variables de entorno: `LECTOR_DNI_TOKEN` (exige `Authorization: Bearer …`), `LECTOR_DNI_CONCURRENCIA`
(lecturas a la vez, 2 por defecto), `LECTOR_DNI_MAX_MB` (10 por defecto) y `LECTOR_DNI_SIN_WEB=1`
(apaga la mini web). La documentación interactiva de la API está en `/docs`.

### 2. Ejecutable portable (sin instalar Python)

Bajalo de [Releases](https://github.com/nawesan12/lector-dni/releases): `lector-dni-linux-x64`,
`lector-dni-macos-arm64` o `lector-dni-windows-x64.exe`. Es un solo archivo con Python, OpenCV,
zxing-cpp, la mini web y el modelo OCR-B.

```bash
chmod +x lector-dni-macos-arm64
./lector-dni-macos-arm64 frente.jpg dorso.jpg      # JSON por stdout; sale con 0 si ok, 1 si no
./lector-dni-macos-arm64 servir --abrir             # mini web en http://127.0.0.1:8080
```

Para leer la MRZ (el dorso) hace falta Tesseract en el sistema: `brew install tesseract`,
`sudo apt install tesseract-ocr` o el [instalador de Windows](https://github.com/UB-Mannheim/tesseract/wiki)
(o indicá la ruta con `LECTOR_DNI_TESSERACT`). Sin Tesseract igual lee el código PDF417. El primer
arranque tarda unos segundos porque el ejecutable se descomprime.

### 3. Python

```bash
pip install "lector-dni[servidor,heic] @ git+https://github.com/nawesan12/lector-dni"
```

```python
from lector_dni import leer

l = leer([open("frente.jpg", "rb").read(), open("dorso.jpg", "rb").read()])
if l.ok:
    print(l.datos["numero"], l.datos["nacimiento"], l.confianza)
print(l.a_dict())  # lo mismo que devuelve la API
```

### 4. Desde otros lenguajes

Hay clientes oficiales de la API con tipos:

**JavaScript / TypeScript** (navegador, Node 18+, Bun, Deno), en [`clientes/js`](clientes/js):

```js
import { crearLector } from 'lector-dni';

const lector = crearLector({ url: 'http://localhost:8080', token: process.env.LECTOR_DNI_TOKEN });
const l = await lector.leer({ frente: archivoFrente, dorso: archivoDorso }); // File, Blob, Buffer…
if (l.ok) console.log(l.datos.numero);

// Sin servidor, con la CLI instalada:
import { leerLocal } from 'lector-dni/local';
const l2 = await leerLocal(['frente.jpg', 'dorso.jpg']);
```

**Go**, en [`clientes/go`](clientes/go):

```go
import lectordni "github.com/nawesan12/lector-dni/clientes/go"

c := lectordni.Nuevo("http://localhost:8080", os.Getenv("LECTOR_DNI_TOKEN"))
l, err := c.Leer(ctx, lectordni.Foto{Campo: "frente", Datos: frente}, lectordni.Foto{Campo: "dorso", Datos: dorso})
if err == nil && l.OK && !l.Tiene("fuentes_no_coinciden") { fmt.Println(l.Datos.Numero) }

// Sin servidor: lectordni.LeerLocal(ctx, "frente.jpg", "dorso.jpg")
```

**PHP 8.1+**, en [`clientes/php`](clientes/php):

```php
$lector = new LectorDni\Cliente('http://localhost:8080', getenv('LECTOR_DNI_TOKEN'));
$l = $lector->leer(['frente' => '/tmp/frente.jpg', 'dorso' => '/tmp/dorso.jpg']);
if ($l['ok']) echo $l['datos']['numero'];
```

**Cualquier otro lenguaje**: `POST /v1/leer` con `multipart/form-data` (campos `frente`, `dorso` o
`fotos`), o la CLI con salida JSON. La respuesta cumple [`esquema/lectura.schema.json`](esquema/lectura.schema.json).

## Mini web de prueba

`lector-dni servir --abrir` (o el contenedor Docker) sirve en `/` una página para subir o sacar las
fotos con el celular y ver el resultado: confianza, de dónde salió cada dato, cruces y avisos. Para
probarlo desde el teléfono en la misma red: `lector-dni servir --host 0.0.0.0` y entrá a
`http://<ip-de-tu-compu>:8080`.

## Privacidad

Un DNI es un dato personal (en Argentina, Ley 25.326). El lector procesa las fotos **en memoria**: no
las guarda, no las manda a ningún lado y no registra datos del documento en los logs. La respuesta de
la API va con `Cache-Control: no-store`. Si lo exponés en internet, ponelo detrás de HTTPS y con
`LECTOR_DNI_TOKEN`. Las pruebas usan sólo DNI sintéticos con datos inventados
([`tests/sinteticos.py`](tests/sinteticos.py)), y el `.gitignore` bloquea imágenes para que nunca se
suba una foto real.

## Desarrollo

```bash
python -m venv .venv && .venv/bin/pip install -e ".[servidor,heic,dev]"
.venv/bin/python -m pytest -q          # necesita tesseract instalado (las pruebas de OCR se saltean si no está)
./empaquetar/construir.sh              # ejecutable portable en dist/
docker build -t lector-dni .
```

Rendimiento orientativo: de 1 a 3 s por par de fotos en un núcleo (el código PDF417 solo tarda menos de
1 s). Para un servidor chico, `LECTOR_DNI_CONCURRENCIA` igual a la cantidad de núcleos.

## Licencias

Código: MIT. El modelo `lector_dni/tessdata/ocrb.traineddata` es de
[Shreeshrii/tessdata_ocrb](https://github.com/Shreeshrii/tessdata_ocrb), bajo Apache-2.0
([`LICENSE-ocrb`](lector_dni/tessdata/LICENSE-ocrb)).

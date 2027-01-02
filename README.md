# lector-dni

Lee los datos del **DNI argentino** a partir de fotos del frente y el dorso: número, apellido, nombres,
sexo, nacimiento, emisión, vencimiento, trámite, ejemplar y CUIL. Cruza tres fuentes y te dice cuánto
confiar en la lectura.

Se usa como **API HTTP** (Docker), **ejecutable portable**, **librería de Python**, **CLI** o **servidor
MCP**, y tiene clientes oficiales para **JavaScript/TypeScript, Python, Go, PHP, C#/.NET, Java/Kotlin,
Swift, Rust y Ruby**. Cualquier otro lenguaje puede generar el suyo desde el [OpenAPI](esquema/openapi.json).

**Documentación:** https://nawesan12.github.io/lector-dni/

| Fuente | Dónde está | Cómo se lee | Qué tan confiable |
|---|---|---|---|
| **Código PDF417** | frente (DNI tarjeta desde 2012) o dorso (2009-2012) | [zxing-cpp](https://github.com/zxing-cpp/zxing-cpp) | alta: tiene corrección de errores propia |
| **MRZ** (las 3 líneas con `<<<`) | dorso | Tesseract con un modelo OCR-B | alta: cada campo trae su dígito de control |
| **Texto impreso** | frente | Tesseract (varias pasadas que votan) | baja sola; en el DNI nuevo confirma la MRZ |

Las fotos pueden llegar en cualquier orden, torcidas, en perspectiva, con fondo y en JPG, PNG, WebP o
HEIC (iPhone). También sirven **las dos caras en una misma foto** y **PDF escaneados**. El lector busca
cada tarjeta, la endereza, prueba las cuatro orientaciones y detecta solo qué es frente y qué es dorso.
El **CUIL** impreso en el dorso se valida con su dígito verificador y tiene que contener el número de DNI.

**DNI nuevo** (el que no trae PDF417 en el frente y tiene un QR en el dorso): se lee la MRZ y el texto
impreso del frente, y si coinciden número y nacimiento la confianza es alta. También se toman el ejemplar
del frente y el número de trámite del dorso. `formato` vale `"nuevo"`. El contenido del QR todavía no se
usa.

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
- **Los recortes sólo salen si se piden**: son datos biométricos y pesan (~100 KB cada uno).
- **Los nombres de la MRZ no tienen control**: si salen sólo de ahí, va el aviso `nombres_sin_verificar`.

## Cómo usarlo

### 1. Docker (lo más simple: trae todo)

```bash
docker run --rm -p 8080:8080 ghcr.io/nawesan12/lector-dni
# abrí http://localhost:8080 para la mini web, o:
curl -F frente=@frente.jpg -F dorso=@dorso.jpg http://localhost:8080/v1/leer
```

También acepta JSON con las fotos en base64 (o data URL), cómodo desde mobile o serverless:

```bash
curl -H 'Content-Type: application/json' \
  -d "{\"frente\": \"$(base64 < frente.jpg)\", \"dorso\": \"$(base64 < dorso.jpg)\"}" \
  http://localhost:8080/v1/leer
```

**Opciones** (en la URL, o como campo en el JSON):

- `?exhaustivo=1` además lee el texto impreso del frente para cruzarlo con el código (más lento).
- `?recortes=1` devuelve también `recortes.frente` y `recortes.dorso` (la tarjeta enderezada y
  derecha) y `recortes.cara` (la foto de la persona, 3:4), en JPEG como data URL. Sirve para guardar
  una imagen limpia del documento o para comparar la cara con una selfie. La cara se busca con
  [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), que viene
  incluido. En la CLI: `lector-dni frente.jpg dorso.jpg --recortes carpeta/`.

**Comparar con lo que declaró la persona.** Si tu formulario ya pidió número, nombre o nacimiento,
mandalos en el campo `esperado` (JSON, en el cuerpo: nunca en la URL) y la respuesta trae `comparacion`:

```bash
curl -F frente=@frente.jpg -F dorso=@dorso.jpg \
  -F 'esperado={"numero": "30.123.456", "apellido": "Gómez", "nombres": "María", "nacimiento": "12/05/1985"}' \
  http://localhost:8080/v1/leer
```

```json
"comparacion": {
  "coincide": false,
  "campos": {"numero": "si", "apellido": "si", "nombres": "parcial", "nacimiento": "si"}
}
```

Por campo: `si` (igual, sin importar mayúsculas, tildes, puntos, guiones ni el orden de los nombres),
`parcial` (uno contenido en el otro: declaró «María» y el DNI dice «María Laura», o un nombre largo
que la MRZ cortó, o una letra de diferencia en un nombre de 6 letras o más), `no`, o `sin_leer`.
`coincide` es verdadero sólo si la lectura es confiable (alta o media) y todos dan `si`: un `parcial`
lo decidís vos. Acepta `numero`, `apellido`, `nombres`, `sexo`, `nacimiento` (AAAA-MM-DD o
DD/MM/AAAA) y `cuil`. En la CLI: `--esperado '{"numero": "30123456"}'`, y sale con 0 sólo si coincide.

| Variable | Para qué | Por defecto |
|---|---|---|
| `LECTOR_DNI_TOKEN` | exige `Authorization: Bearer …` | sin token |
| `LECTOR_DNI_CORS` | orígenes que pueden llamarla desde el navegador (`https://miapp.com,https://otra.com` o `*`) | ninguno |
| `LECTOR_DNI_CONCURRENCIA` | lecturas a la vez | 2 |
| `LECTOR_DNI_MAX_MB` | tamaño máximo por archivo | 10 |
| `LECTOR_DNI_PRESUPUESTO` | segundos máximos de OCR por lectura | 12 |
| `LECTOR_DNI_SIN_WEB` | `1` apaga la mini web | prendida |

La documentación interactiva está en `/docs` y el OpenAPI en `/openapi.json` (copia en
[`esquema/openapi.json`](esquema/openapi.json)).

**Errores** — siempre `{"codigo", "mensaje", "detail"}`. El `codigo` es estable; el mensaje, en castellano, para mostrar:

| HTTP | `codigo` |
|---|---|
| 400 | `sin_fotos`, `demasiadas_fotos` (más de 4), `base64_invalido`, `pedido_invalido`, `esperado_invalido` |
| 401 | `token_invalido` |
| 413 | `foto_muy_pesada` |
| 415 | `formato_no_soportado` (ni multipart ni JSON) |
| 503 | `ocupado` (todas las lecturas en curso; reintentá) |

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

Clientes oficiales de la API, con tipos, el `codigo` de los errores y pruebas en CI:

| Lenguaje | Carpeta | Cómo sumarlo hoy |
|---|---|---|
| JavaScript / TypeScript | [`clientes/js`](clientes/js) | copiá `clientes/js/src` (sin dependencias) |
| C# / .NET 8 y .NET Standard 2.0 | [`clientes/dotnet`](clientes/dotnet) | `dotnet add reference clientes/dotnet/LectorDni` |
| Java 11+ / Kotlin | [`clientes/java`](clientes/java) | JitPack: repo `https://jitpack.io` + `com.github.nawesan12:lector-dni:v0.6.0` |
| Go | [`clientes/go`](clientes/go) | `go get github.com/nawesan12/lector-dni/clientes/go` |
| PHP 8.1+ | [`clientes/php`](clientes/php) | Composer con el repo como `vcs` |
| Swift (iOS 15+, macOS, Linux) | [`clientes/swift`](clientes/swift) | Swift Package Manager: `https://github.com/nawesan12/lector-dni` |
| Rust | [`clientes/rust`](clientes/rust) | `lector-dni = { git = "https://github.com/nawesan12/lector-dni", tag = "v0.6.0" }` |
| Python (sólo la API, sin OpenCV) | [`clientes/python`](clientes/python) | `pip install "git+https://github.com/nawesan12/lector-dni#subdirectory=clientes/python"` |
| Ruby 2.6+ | [`clientes/ruby`](clientes/ruby) | Bundler: `git:` el repo + `glob: "clientes/ruby/*.gemspec"` |

**JavaScript / TypeScript** (navegador, Node 18+, Bun, Deno):

```js
import { crearLector } from 'lector-dni';

const lector = crearLector({ url: 'http://localhost:8080', token: process.env.LECTOR_DNI_TOKEN });
const l = await lector.leer({ frente: archivoFrente, dorso: archivoDorso }); // File, Blob, Buffer…
if (l.ok) console.log(l.datos.numero, l.datos.cuil);

// Sin servidor, con la CLI instalada:
import { leerLocal } from 'lector-dni/local';
const l2 = await leerLocal(['frente.jpg', 'dorso.jpg']);
```

**Sacar la foto con la cámara** (navegador): `<lector-dni-camara>` muestra un marco con la forma del DNI,
avisa si falta el documento, si está movido, si hay reflejo o poca luz, y saca la foto sola cuando está nítida
y quieta. La entrega recortada al DNI, como JPEG. Todo pasa en el navegador. Sin cámara (o sin permiso),
ofrece elegir una foto. Demostración en la [documentación](https://nawesan12.github.io/lector-dni/#camara).

```js
import 'lector-dni/camara';
// <lector-dni-camara lado="frente"></lector-dni-camara>
camara.addEventListener('captura', (e) => lector.leer({ frente: e.detail.archivo }));
```

Atributos `lado` (`frente` o `dorso`), `automatico="no"` (sólo con el botón) y `umbral-nitidez`. Eventos
`captura`, `estado` y `error` (`inseguro`, `sin_camara`, `sin_permiso`, `camara`). Los textos se cambian en
`camara.textos`. `revisarFoto(archivo)` aplica las mismas revisiones a una foto ya elegida.

**C# / .NET**:

```csharp
using LectorDni;

using var lector = new LectorDniCliente("http://localhost:8080", token);
var l = await lector.LeerAsync(Foto.Frente(File.ReadAllBytes("frente.jpg")), Foto.Dorso(File.ReadAllBytes("dorso.jpg")));
if (l.Ok && !l.Tiene("fuentes_no_coinciden")) Console.WriteLine(l.Datos.Numero);
```

**Java / Kotlin**:

```java
LectorDni lector = new LectorDni("http://localhost:8080", token);
Lectura l = lector.leer(LectorDni.Foto.frente(frente), LectorDni.Foto.dorso(dorso));
if (l.ok && !l.tiene("fuentes_no_coinciden")) System.out.println(l.datos.numero);
```

**Go**:

```go
import lectordni "github.com/nawesan12/lector-dni/clientes/go"

c := lectordni.Nuevo("http://localhost:8080", os.Getenv("LECTOR_DNI_TOKEN"))
l, err := c.Leer(ctx, lectordni.Foto{Campo: "frente", Datos: frente}, lectordni.Foto{Campo: "dorso", Datos: dorso})
if err == nil && l.OK && !l.Tiene("fuentes_no_coinciden") { fmt.Println(l.Datos.Numero) }

// Sin servidor: lectordni.LeerLocal(ctx, "frente.jpg", "dorso.jpg")
```

**PHP**:

```php
$lector = new LectorDni\Cliente('http://localhost:8080', getenv('LECTOR_DNI_TOKEN'));
$l = $lector->leer(['frente' => '/tmp/frente.jpg', 'dorso' => '/tmp/dorso.jpg']);
if ($l['ok']) echo $l['datos']['numero'];
```

**Swift** (iOS / macOS):

```swift
let lector = LectorDNI(url: URL(string: "https://lector.ejemplo.com")!, token: token)
let l = try await lector.leer(.frente(frenteJPEG), .dorso(dorsoJPEG))
if l.ok && l.confianza >= .media { print(l.datos.numero) }
```

**Rust**:

```rust
let lector = lector_dni::Lector::new("http://localhost:8080", Some(&token));
let l = lector.leer(&[Foto::frente(frente), Foto::dorso(dorso)]).await?;
if l.ok && !l.tiene("fuentes_no_coinciden") { println!("{}", l.datos.numero); }
```

**Python** (cliente liviano, para cuando el lector corre en otro lado):

```python
from lector_dni_cliente import Lector
l = Lector("http://localhost:8080", token=token).leer(frente="frente.jpg", dorso="dorso.jpg")
if l.ok: print(l.datos.numero)
```

**Ruby**:

```ruby
l = LectorDni::Cliente.new("http://localhost:8080", token: token).leer(frente: File.binread("frente.jpg"))
puts l.datos.numero if l.ok?
```

**Comparar con lo declarado** (ver arriba), en cada cliente:

| Lenguaje | Cómo |
|---|---|
| JS / TS | `lector.leer(fotos, { esperado: { numero, apellido } })` → `l.comparacion.coincide` |
| .NET | `LeerAsync(fotos, false, false, new Esperado { Numero = "30123456" })` → `l.Comparacion` |
| Java / Kotlin | `leer(fotos, false, false, new Esperado().numero("30123456"))` → `l.comparacion` |
| Go | `LeerCon(ctx, lectordni.Opciones{Esperado: &lectordni.Esperado{Numero: "30123456"}}, fotos...)` |
| PHP | `$lector->leer($fotos, esperado: ['numero' => '30123456'])` → `$l['comparacion']` |
| Swift | `leer(fotos, esperado: Esperado(numero: "30123456"))` → `l.comparacion` |
| Rust | `leer_y_comparar(&fotos, Opciones::default(), &Esperado { numero: Some(..), ..Default::default() })` |
| Python | `leer(frente=..., esperado={"numero": "30123456"})` → `l.comparacion` |
| Ruby | `leer(frente: ..., esperado: { numero: "30123456" })` → `l.comparacion` |

En apps móviles, no pongas el token dentro de la app: que la app le mande las fotos a tu backend y el
backend llame al lector.

**Cualquier otro lenguaje**: generá un cliente desde [`esquema/openapi.json`](esquema/openapi.json)
(`openapi-generator`, `oapi-codegen`, NSwag…), o llamá `POST /v1/leer` con multipart (campos `frente`,
`dorso` o `fotos`) o JSON con base64. También podés usar la CLI, que imprime JSON. La respuesta cumple
[`esquema/lectura.schema.json`](esquema/lectura.schema.json).

### 5. Desde un agente de IA (MCP)

`lector-dni mcp` es un servidor [MCP](https://modelcontextprotocol.io) por stdio con la herramienta
`leer_dni`: el agente le pasa rutas de fotos y recibe la lectura en JSON. Las fotos se leen en tu
máquina; al modelo sólo le llegan los datos leídos.

```bash
claude mcp add lector-dni -- lector-dni mcp          # Claude Code
```

```json
{ "mcpServers": { "lector-dni": { "command": "lector-dni", "args": ["mcp"] } } }
```

(Claude Desktop, Cursor y otros: el mismo bloque en su configuración de MCP.) Con Docker:
`"command": "docker", "args": ["run", "-i", "--rm", "-v", "/ruta/a/fotos:/fotos:ro", "ghcr.io/nawesan12/lector-dni", "lector-dni", "mcp"]`.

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
1 s). Con fotos muy malas, el tope de `LECTOR_DNI_PRESUPUESTO` corta a los 12 s. Para un servidor chico,
`LECTOR_DNI_CONCURRENCIA` igual a la cantidad de núcleos.

Si cambiás `lector_dni/modelos.py`, regenerá los esquemas con `python empaquetar/exportar_esquemas.py`
(una prueba avisa si quedaron desactualizados).

## Licencias

Código: MIT. El modelo `lector_dni/tessdata/ocrb.traineddata` es de
[Shreeshrii/tessdata_ocrb](https://github.com/Shreeshrii/tessdata_ocrb), bajo Apache-2.0
([`LICENSE-ocrb`](lector_dni/tessdata/LICENSE-ocrb)).
El modelo de caras `lector_dni/modelos_cv/yunet.onnx` es YuNet de
[OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), bajo MIT
([`LICENSE-yunet`](lector_dni/modelos_cv/LICENSE-yunet)).

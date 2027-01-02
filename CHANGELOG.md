# Cambios

El formato de la respuesta sólo suma campos entre versiones: lo que ya existe no cambia de nombre ni
de tipo. Los clientes ignoran los campos que no conocen.

## 0.6.0

- **`<lector-dni-camara>`** (`import 'lector-dni/camara'`): componente web para sacar la foto del DNI. Marco con
  la forma del documento; revisa cada cuadro en el navegador (sin documento, movida, reflejo, poca luz, en
  movimiento) y saca la foto sola cuando está nítida y quieta, recortada al DNI. Sin cámara, ofrece elegir una
  foto. También `analizar()` y `revisarFoto()` para usar las mismas revisiones por separado.
- La documentación tiene una demostración del componente con una cámara simulada, y se puede probar con la
  cámara propia.

## 0.5.0

- **Comparar con lo que declaró la persona**: el campo `esperado` (`numero`, `apellido`, `nombres`, `sexo`,
  `nacimiento`, `cuil`) en el multipart o en el JSON, `--esperado` en la CLI o `esperado` en la herramienta MCP.
  La respuesta trae `comparacion`: por campo `si`, `parcial`, `no` o `sin_leer`, y `coincide` sólo si la
  lectura es confiable y todo da `si`. Los nombres se comparan sin tildes, mayúsculas ni orden, y toleran
  un nombre de menos, uno cortado por la MRZ o una letra de diferencia en nombres largos (`parcial`).
  Error nuevo `esperado_invalido` (400), antes de leer las fotos.
- Los 9 clientes aceptan `esperado` y leen `comparacion`.
- La CLI, con `--esperado`, sale con 0 sólo si coincide.

## 0.4.0

- **DNI nuevo** (sin PDF417 en el frente, con QR en el dorso): el texto del frente se lee en varias pasadas
  que votan campo por campo (en gris, para su fondo de colores, y binarizada) y confirma la MRZ, así que frente y
  dorso dan confianza alta. `formato: "nuevo"`, sin el aviso `sin_pdf417`. Se leen el ejemplar del frente y el
  número de trámite del dorso.
- La fecha de nacimiento del frente sale de su etiqueta, y una fecha que comparte día y mes con el vencimiento
  se toma como emisión: antes, si el OCR no leía el nacimiento, podía ponerse la emisión en su lugar.
- CUIL: la franja del dorso se lee también en gris.

## 0.3.2

- CUIL: se busca en una franja más amplia del dorso, para tarjetas con el CUIL más arriba de lo habitual.
- Documentación nueva en https://nawesan12.github.io/lector-dni/.

## 0.3.1

- Cliente Java: vuelve a compilar en JitPack (su Maven es más viejo que el que pedía el plugin del compilador).

## 0.3.0

- **Recortes** (`?recortes=1`, `"recortes": true` en el JSON o `--recortes carpeta/` en la CLI): la
  tarjeta enderezada y derecha de cada lado, y la cara de la persona recortada del frente, para
  compararla con una selfie. La cara se busca con YuNet (OpenCV Zoo, MIT), que viene incluido.
- La mini web muestra los recortes.
- **Servidor MCP** (`lector-dni mcp`): la herramienta `leer_dni` para agentes como Claude Code,
  Claude Desktop o Cursor. Las fotos se leen en la máquina.
- Clientes nuevos: **Swift** (iOS, macOS, Linux; Swift Package Manager), **Rust** (reqwest + rustls),
  **Python liviano** (sólo la biblioteca estándar, para llamar a la API sin instalar OpenCV) y
  **Ruby** (sin dependencias). Los nueve clientes aceptan la opción de recortes.

## 0.2.1

- Cliente Java instalable desde JitPack (`com.github.nawesan12:lector-dni`).

## 0.2.0

- PDF escaneados (hasta 4 páginas) y las dos caras en una misma foto o página.
- **CUIL** del dorso, validado con su dígito verificador y con el número de DNI.
- Tope de tiempo por lectura (`LECTOR_DNI_PRESUPUESTO`) y abandono temprano de las fotos sin MRZ.
- API más estándar: OpenAPI tipado, fotos en JSON con base64 o data URL, CORS configurable
  (`LECTOR_DNI_CORS`) y errores `{codigo, mensaje, detail}` con códigos estables.
- Clientes C#/.NET (.NET 8 y .NET Standard 2.0) y Java/Kotlin.

## 0.1.0

- Primera versión: PDF417 del frente, MRZ del dorso con Tesseract (modelo OCR-B incluido) y texto
  impreso del frente, cruzados entre sí, con niveles de confianza.
- La MRZ nunca se corrige a ciegas: un valor corregido sólo vale si lo confirma otra fuente.
- API (Docker en GHCR), CLI, ejecutables portables para Linux, macOS y Windows, mini web local, y
  clientes JS/TS, Go y PHP.

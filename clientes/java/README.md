# lector-dni (Java / Kotlin)

Cliente Java 11+ de [lector-dni](https://github.com/nawesan12/lector-dni). Sirve también desde Kotlin y
Android (API 26+ con desugaring, o usá OkHttp y el mismo modelo `Lectura`).

```java
LectorDni lector = new LectorDni("http://localhost:8080", System.getenv("LECTOR_DNI_TOKEN"));
Lectura l = lector.leer(LectorDni.Foto.frente(Files.readAllBytes(Path.of("frente.jpg"))),
                        LectorDni.Foto.dorso(Files.readAllBytes(Path.of("dorso.jpg"))));
if (l.ok && !l.tiene("fuentes_no_coinciden")) System.out.println(l.datos.numero + " " + l.confianza);
```

Kotlin:

```kotlin
val l = LectorDni(url, token).leer(LectorDni.Foto.frente(frente), LectorDni.Foto.dorso(dorso))
if (l.ok) println("${l.datos.apellido}, ${l.datos.nombres}")
```

Errores: `LectorDni.LectorDniException` con `estado` (HTTP) y `codigo` estable (`token_invalido`, `ocupado`…).

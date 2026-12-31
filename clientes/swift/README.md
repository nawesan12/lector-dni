# LectorDNI (Swift)

Cliente de la API del [lector de DNI argentino](https://github.com/nawesan12/lector-dni) para iOS 15+, macOS 12+ y Linux. `async/await`, sin dependencias, y con sesión efímera: nada del DNI queda en la caché de `URLSession`.

En Xcode: **File › Add Package Dependencies…** → `https://github.com/nawesan12/lector-dni`. O en `Package.swift`:

```swift
.package(url: "https://github.com/nawesan12/lector-dni", from: "0.3.2")
// y en el target: .product(name: "LectorDNI", package: "lector-dni")
```

```swift
import LectorDNI

let lector = LectorDNI(url: URL(string: "https://lector.ejemplo.com")!, token: "…")
do {
    let l = try await lector.leer(.frente(frenteJPEG), .dorso(dorsoJPEG))
    if l.ok { print(l.datos.numero, l.datos.nacimiento, l.datos.cuil) }
    if l.confianza >= .media && !l.tiene("fuentes_no_coinciden") { /* … */ }
} catch let e as ErrorLector {
    print(e.codigo, e.mensaje)  // token_invalido, foto_muy_pesada, ocupado…
}
```

Con una foto de `UIImage`: `.frente(imagen.jpegData(compressionQuality: 0.9)!)`. También `Foto(datos:)` para un lado cualquiera o las dos caras juntas, y `.pdf(datos)`.

> No pongas el token de la API dentro de la app: cualquiera lo saca del binario. Lo normal es que la app le mande las fotos a tu backend y tu backend llame al lector.

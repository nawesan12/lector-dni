# lector-dni (Rust)

Cliente async de la API del [lector de DNI argentino](https://github.com/nawesan12/lector-dni) (reqwest + rustls, serde).

```toml
[dependencies]
lector-dni = { git = "https://github.com/nawesan12/lector-dni", tag = "v0.3.1" }
```

```rust
use lector_dni::{Confianza, Error, Foto, Lector};

let lector = Lector::new("https://lector.ejemplo.com", Some(&token));
match lector.leer(&[Foto::frente(frente), Foto::dorso(dorso)]).await {
    Ok(l) if l.ok => println!("{} {} {}", l.datos.numero, l.datos.nacimiento, l.datos.cuil),
    Ok(l) => println!("confianza {:?}, avisos {:?}", l.confianza, l.avisos),
    Err(Error::Api { codigo, mensaje, .. }) => eprintln!("{codigo}: {mensaje}"),
    Err(e) => eprintln!("{e}"),
}
```

`Confianza` se puede comparar (`l.confianza >= Confianza::Media`). Sin servidor, con la CLI instalada: `lector_dni::leer_local(&["frente.jpg", "dorso.jpg"])`.

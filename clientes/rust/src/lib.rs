//! Cliente Rust del [lector de DNI argentino](https://github.com/nawesan12/lector-dni).
//!
//! ```no_run
//! # async fn ejemplo(frente: Vec<u8>, dorso: Vec<u8>) -> Result<(), lector_dni::Error> {
//! let lector = lector_dni::Lector::new("https://lector.ejemplo.com", Some("token"));
//! let l = lector.leer(&[lector_dni::Foto::frente(frente), lector_dni::Foto::dorso(dorso)]).await?;
//! if l.ok {
//!     println!("{} {}", l.datos.numero, l.datos.nacimiento);
//! }
//! # Ok(()) }
//! ```
//!
//! Sin servidor, con la CLI instalada (`pip install lector-dni`): [`leer_local`].

use std::collections::HashMap;
use std::fmt;
use std::time::Duration;

use serde::{Deserialize, Serialize};

/// Respuesta de `POST /v1/leer` (esquema/lectura.schema.json).
#[derive(Debug, Clone, Deserialize, Default)]
#[serde(default)]
pub struct Lectura {
    /// Hay número y nacimiento con confianza alta o media.
    pub ok: bool,
    pub confianza: Confianza,
    pub datos: Datos,
    /// Campo → de dónde salió: `pdf417`, `mrz` u `ocr`.
    pub fuentes: HashMap<String, String>,
    pub edad: Option<u32>,
    pub vencido: Option<bool>,
    /// `2012` (código en el frente), `2009` (código en el dorso), `nuevo` (sin PDF417: QR en el dorso),
    /// `desconocido` o vacío.
    pub formato: String,
    pub verificaciones: Verificaciones,
    pub imagenes: Vec<Imagen>,
    pub avisos: Vec<Aviso>,
    /// Milisegundos que tardó la lectura.
    pub ms: u64,
    /// Sólo si se pidieron ([`Opciones::recortes`]).
    pub recortes: Option<Recortes>,
    /// Sólo con [`Lector::leer_y_comparar`]: lo leído contra lo declarado.
    pub comparacion: Option<Comparacion>,
}

/// Lo que declaró la persona, para compararlo con lo leído. Lo que queda en `None` no se compara.
#[derive(Debug, Clone, Serialize, Default)]
pub struct Esperado {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub numero: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub apellido: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub nombres: Option<String>,
    /// `M`, `F` o `X`.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub sexo: Option<String>,
    /// `AAAA-MM-DD` o `DD/MM/AAAA`.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub nacimiento: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub cuil: Option<String>,
}

/// Lo leído contra lo declarado.
#[derive(Debug, Clone, Deserialize, Default)]
#[serde(default)]
pub struct Comparacion {
    /// La lectura es confiable (alta o media) y todos los campos declarados dan `si`.
    pub coincide: bool,
    /// Por campo declarado: `si`, `parcial`, `no` o `sin_leer`.
    pub campos: HashMap<String, String>,
}

/// La tarjeta enderezada de cada lado y la cara del frente, como data URL JPEG.
#[derive(Debug, Clone, Deserialize, Default)]
#[serde(default)]
pub struct Recortes {
    pub frente: Option<String>,
    pub dorso: Option<String>,
    /// La foto de la persona (3:4).
    pub cara: Option<String>,
}

/// Opciones de la lectura.
#[derive(Debug, Clone, Copy, Default)]
pub struct Opciones {
    /// Leer también el texto del frente para cruzarlo (más lento).
    pub exhaustivo: bool,
    /// Devolver la tarjeta enderezada y la cara.
    pub recortes: bool,
}

impl Lectura {
    /// Si la lectura trae el aviso (p. ej. `"fuentes_no_coinciden"`).
    pub fn tiene(&self, codigo: &str) -> bool {
        self.avisos.iter().any(|a| a.codigo == codigo)
    }
}

/// `alta`: dos fuentes independientes coinciden. `media`: una con verificación propia.
/// `baja`: sólo OCR o fuentes que se contradicen. `nula`: nada.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Default)]
pub enum Confianza {
    #[default]
    Nula,
    Baja,
    Media,
    Alta,
}

impl<'de> Deserialize<'de> for Confianza {
    fn deserialize<D: serde::Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        Ok(match String::deserialize(d)?.as_str() {
            "alta" => Confianza::Alta,
            "media" => Confianza::Media,
            "baja" => Confianza::Baja,
            _ => Confianza::Nula,
        })
    }
}

/// Datos impresos. Fechas AAAA-MM-DD; lo que no se leyó, vacío.
#[derive(Debug, Clone, Deserialize, Default)]
#[serde(default)]
pub struct Datos {
    pub numero: String,
    pub apellido: String,
    pub nombres: String,
    pub sexo: String,
    pub nacimiento: String,
    pub emision: String,
    pub vencimiento: String,
    pub tramite: String,
    pub ejemplar: String,
    pub nacionalidad: String,
    /// CUIL del dorso (11 dígitos), validado con su verificador.
    pub cuil: String,
}

#[derive(Debug, Clone, Deserialize, Default)]
#[serde(default)]
pub struct Verificaciones {
    pub pdf417: bool,
    pub mrz: bool,
    pub mrz_controles: HashMap<String, bool>,
    pub mrz_corregida: bool,
    pub ocr_frente: bool,
    pub cuil: bool,
    pub coinciden: HashMap<String, bool>,
}

#[derive(Debug, Clone, Deserialize, Default)]
#[serde(default)]
pub struct Imagen {
    pub indice: u32,
    /// `frente`, `dorso`, `ambos` o `desconocido`.
    pub lado: String,
    pub tarjeta_encontrada: bool,
    pub tarjetas: u32,
    pub paginas: u32,
    pub nitidez: f64,
    pub reflejo: f64,
    pub hallazgos: Vec<String>,
}

#[derive(Debug, Clone, Deserialize, Default)]
#[serde(default)]
pub struct Aviso {
    pub codigo: String,
    pub mensaje: String,
}

/// Foto a mandar. `campo`: `frente`, `dorso` o `fotos` (cualquier lado).
#[derive(Debug, Clone)]
pub struct Foto {
    pub campo: &'static str,
    pub datos: Vec<u8>,
    pub tipo: &'static str,
}

impl Foto {
    pub fn frente(datos: Vec<u8>) -> Self {
        Foto {
            campo: "frente",
            datos,
            tipo: "image/jpeg",
        }
    }
    pub fn dorso(datos: Vec<u8>) -> Self {
        Foto {
            campo: "dorso",
            datos,
            tipo: "image/jpeg",
        }
    }
    /// Una foto de cualquier lado, o las dos caras juntas.
    pub fn cualquiera(datos: Vec<u8>) -> Self {
        Foto {
            campo: "fotos",
            datos,
            tipo: "image/jpeg",
        }
    }
    pub fn pdf(datos: Vec<u8>) -> Self {
        Foto {
            campo: "fotos",
            datos,
            tipo: "application/pdf",
        }
    }
}

/// Errores del cliente.
#[derive(Debug)]
pub enum Error {
    /// La API respondió con error. `codigo` es estable (token_invalido, sin_fotos, ocupado…).
    Api {
        estado: u16,
        codigo: String,
        mensaje: String,
    },
    /// No se pudo hablar con la API.
    Red(reqwest::Error),
    /// La CLI local falló o no devolvió JSON.
    Local(String),
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Error::Api {
                estado, mensaje, ..
            } => write!(f, "lector-dni: {estado} {mensaje}"),
            Error::Red(e) => write!(f, "lector-dni: {e}"),
            Error::Local(e) => write!(f, "lector-dni: {e}"),
        }
    }
}

impl std::error::Error for Error {}

impl From<reqwest::Error> for Error {
    fn from(e: reqwest::Error) -> Self {
        Error::Red(e)
    }
}

/// Cliente de la API (la imagen Docker o `lector-dni servir`).
#[derive(Debug, Clone)]
pub struct Lector {
    url: String,
    token: Option<String>,
    http: reqwest::Client,
}

impl Lector {
    pub fn new(url: &str, token: Option<&str>) -> Self {
        let http = reqwest::Client::builder()
            .timeout(Duration::from_secs(60))
            .build()
            .expect("cliente HTTP");
        Self::con_cliente(url, token, http)
    }

    /// Con un `reqwest::Client` propio (proxy, otra espera…).
    pub fn con_cliente(url: &str, token: Option<&str>, http: reqwest::Client) -> Self {
        Lector {
            url: url.trim_end_matches('/').to_string(),
            token: token.filter(|t| !t.is_empty()).map(String::from),
            http,
        }
    }

    /// Lee el DNI (frente y dorso en cualquier orden; alcanza con una foto).
    pub async fn leer(&self, fotos: &[Foto]) -> Result<Lectura, Error> {
        self.pedir(fotos, Opciones::default()).await
    }

    /// Con opciones (exhaustivo, recortes).
    pub async fn leer_con(&self, fotos: &[Foto], opciones: Opciones) -> Result<Lectura, Error> {
        self.pedir(fotos, opciones).await
    }

    /// Además lee el texto del frente para cruzarlo (más lento).
    pub async fn leer_exhaustivo(&self, fotos: &[Foto]) -> Result<Lectura, Error> {
        self.pedir(
            fotos,
            Opciones {
                exhaustivo: true,
                ..Default::default()
            },
        )
        .await
    }

    /// Lee y compara con lo que declaró la persona ([`Lectura::comparacion`]).
    pub async fn leer_y_comparar(
        &self,
        fotos: &[Foto],
        opciones: Opciones,
        esperado: &Esperado,
    ) -> Result<Lectura, Error> {
        self.pedir_con(fotos, opciones, Some(esperado)).await
    }

    async fn pedir(&self, fotos: &[Foto], o: Opciones) -> Result<Lectura, Error> {
        self.pedir_con(fotos, o, None).await
    }

    async fn pedir_con(
        &self,
        fotos: &[Foto],
        o: Opciones,
        esperado: Option<&Esperado>,
    ) -> Result<Lectura, Error> {
        if fotos.is_empty() {
            return Err(Error::Api {
                estado: 0,
                codigo: "sin_fotos".into(),
                mensaje: "Mandá al menos una foto.".into(),
            });
        }
        let mut form = reqwest::multipart::Form::new();
        for (i, f) in fotos.iter().enumerate() {
            let ext = if f.tipo == "application/pdf" {
                "pdf"
            } else {
                "jpg"
            };
            let parte = reqwest::multipart::Part::bytes(f.datos.clone())
                .file_name(format!("foto{i}.{ext}"))
                .mime_str(f.tipo)?;
            form = form.part(f.campo, parte);
        }
        if let Some(e) = esperado {
            let json =
                serde_json::to_string(e).map_err(|e| Error::Local(format!("esperado: {e}")))?;
            form = form.part(
                "esperado",
                reqwest::multipart::Part::text(json).mime_str("application/json")?,
            );
        }
        let mut url = format!("{}/v1/leer", self.url);
        let q: Vec<&str> = [(o.exhaustivo, "exhaustivo=1"), (o.recortes, "recortes=1")]
            .iter()
            .filter(|(si, _)| *si)
            .map(|(_, p)| *p)
            .collect();
        if !q.is_empty() {
            url.push('?');
            url.push_str(&q.join("&"));
        }
        let mut pedido = self.http.post(url).multipart(form);
        if let Some(t) = &self.token {
            pedido = pedido.bearer_auth(t);
        }
        let res = pedido.send().await?;
        let estado = res.status().as_u16();
        let cuerpo = res.bytes().await?;
        if estado != 200 {
            #[derive(Deserialize, Default)]
            #[serde(default)]
            struct E {
                codigo: String,
                mensaje: String,
                detail: String,
            }
            let e: E = serde_json::from_slice(&cuerpo).unwrap_or_default();
            let mensaje = if e.mensaje.is_empty() {
                e.detail
            } else {
                e.mensaje
            };
            return Err(Error::Api {
                estado,
                codigo: e.codigo,
                mensaje,
            });
        }
        serde_json::from_slice(&cuerpo)
            .map_err(|e| Error::Local(format!("respuesta inválida: {e}")))
    }
}

/// Corre la CLI instalada en la máquina (`pip install lector-dni`), sin servidor.
pub fn leer_local(rutas: &[&str]) -> Result<Lectura, Error> {
    leer_local_con("lector-dni", rutas)
}

/// Como [`leer_local`], con la ruta del binario (p. ej. el ejecutable de la release).
pub fn leer_local_con(binario: &str, rutas: &[&str]) -> Result<Lectura, Error> {
    let salida = std::process::Command::new(binario)
        .args(rutas)
        .output()
        .map_err(|e| Error::Local(format!("no se pudo correr {binario}: {e}")))?;
    // Sale con 1 cuando la lectura no es confiable: igual hay JSON.
    if !matches!(salida.status.code(), Some(0) | Some(1)) {
        return Err(Error::Local(
            String::from_utf8_lossy(&salida.stderr).trim().to_string(),
        ));
    }
    serde_json::from_slice(&salida.stdout)
        .map_err(|e| Error::Local(format!("la CLI no devolvió JSON: {e}")))
}

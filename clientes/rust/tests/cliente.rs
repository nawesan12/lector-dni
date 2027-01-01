use lector_dni::{Confianza, Error, Esperado, Foto, Lector, Opciones};
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::TcpListener;

/// Servidor de una sola respuesta; devuelve la URL y el pedido crudo que recibió.
async fn falso(estado: u16, cuerpo: &'static str) -> (String, tokio::task::JoinHandle<String>) {
    let l = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("http://{}", l.local_addr().unwrap());
    let h = tokio::spawn(async move {
        let (mut s, _) = l.accept().await.unwrap();
        let mut pedido = Vec::new();
        let mut buf = [0u8; 8192];
        loop {
            let n = s.read(&mut buf).await.unwrap();
            pedido.extend_from_slice(&buf[..n]);
            let t = String::from_utf8_lossy(&pedido);
            if n == 0 || t.contains("--\r\n") {
                break;
            }
        }
        let r = format!("HTTP/1.1 {estado} X\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{cuerpo}", cuerpo.len());
        s.write_all(r.as_bytes()).await.unwrap();
        String::from_utf8_lossy(&pedido).to_string()
    });
    (url, h)
}

#[tokio::test]
async fn lee() {
    let (url, h) = falso(200, r#"{"ok":true,"confianza":"alta","datos":{"numero":"30123456","cuil":"27301234568"},"edad":41,
        "verificaciones":{"pdf417":true,"coinciden":{"numero":true}},"avisos":[{"codigo":"reflejo","mensaje":"x"}]}"#).await;
    let l = Lector::new(&format!("{url}/"), Some("secreto"))
        .leer_exhaustivo(&[Foto::frente(vec![1]), Foto::dorso(vec![2])])
        .await
        .unwrap();
    assert!(l.ok && l.confianza == Confianza::Alta && l.confianza >= Confianza::Media);
    assert_eq!(l.datos.numero, "30123456");
    assert_eq!(l.datos.apellido, "");
    assert_eq!(l.edad, Some(41));
    assert_eq!(l.verificaciones.coinciden.get("numero"), Some(&true));
    assert!(l.tiene("reflejo") && !l.tiene("dni_vencido"));
    let pedido = h.await.unwrap();
    assert!(pedido.starts_with("POST /v1/leer?exhaustivo=1 "));
    assert!(pedido
        .to_lowercase()
        .contains("authorization: bearer secreto"));
    assert!(pedido.contains(r#"name="frente""#) && pedido.contains(r#"name="dorso""#));
}

#[tokio::test]
async fn error_con_codigo() {
    let (url, _) = falso(
        401,
        r#"{"codigo":"token_invalido","mensaje":"Falta el token o no es válido.","detail":"x"}"#,
    )
    .await;
    match Lector::new(&url, None)
        .leer(&[Foto::cualquiera(vec![1])])
        .await
    {
        Err(Error::Api {
            estado: 401,
            codigo,
            ..
        }) => assert_eq!(codigo, "token_invalido"),
        otro => panic!("{otro:?}"),
    }
}

#[tokio::test]
async fn sin_fotos() {
    assert!(matches!(
        Lector::new("http://x", None).leer(&[]).await,
        Err(Error::Api { estado: 0, .. })
    ));
}

#[test]
fn confianza_desconocida_es_nula() {
    let l: lector_dni::Lectura = serde_json::from_str(r#"{"confianza":"rarísima"}"#).unwrap();
    assert_eq!(l.confianza, Confianza::Nula);
}

#[tokio::test]
async fn esperado_en_el_cuerpo() {
    let (url, h) = falso(
        200,
        r#"{"ok":true,"comparacion":{"coincide":true,"campos":{"numero":"si"}}}"#,
    )
    .await;
    let e = Esperado {
        numero: Some("30123456".into()),
        apellido: Some("Gómez".into()),
        ..Default::default()
    };
    let l = Lector::new(&url, None)
        .leer_y_comparar(&[Foto::frente(vec![1])], Opciones::default(), &e)
        .await
        .unwrap();
    let c = l.comparacion.unwrap();
    assert!(c.coincide && c.campos["numero"] == "si");
    let pedido = h.await.unwrap();
    assert!(pedido.starts_with("POST /v1/leer "));
    assert!(pedido.contains(r#"name="esperado""#));
    assert!(pedido.contains(r#"{"numero":"30123456","apellido":"Gómez"}"#));
}

import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

/// Foto a mandar. `campo`: "frente", "dorso" o "fotos" (cualquier lado, el lector lo detecta).
public struct Foto: Sendable {
    public let campo: String
    public let datos: Data
    public let tipo: String

    public init(campo: String = "fotos", datos: Data, tipo: String = "image/jpeg") {
        self.campo = campo; self.datos = datos; self.tipo = tipo
    }

    public static func frente(_ datos: Data, tipo: String = "image/jpeg") -> Foto { Foto(campo: "frente", datos: datos, tipo: tipo) }
    public static func dorso(_ datos: Data, tipo: String = "image/jpeg") -> Foto { Foto(campo: "dorso", datos: datos, tipo: tipo) }
    public static func pdf(_ datos: Data) -> Foto { Foto(campo: "fotos", datos: datos, tipo: "application/pdf") }
}

/// Error de la API. `codigo` es estable (token_invalido, sin_fotos, foto_muy_pesada, ocupado…).
public struct ErrorLector: Error, LocalizedError, Sendable {
    public let estado: Int
    public let codigo: String
    public let mensaje: String
    public var errorDescription: String? { mensaje }
}

/// Cliente de la API del lector (la imagen Docker o `lector-dni servir`).
///
///     let lector = LectorDNI(url: URL(string: "https://lector.ejemplo.com")!, token: "…")
///     let l = try await lector.leer(.frente(frente), .dorso(dorso))
///     if l.ok { print(l.datos.numero, l.datos.nacimiento) }
public final class LectorDNI: @unchecked Sendable {
    public let url: URL
    public let token: String?
    let sesion: URLSession

    public init(url: URL, token: String? = nil, sesion: URLSession? = nil) {
        self.url = url
        self.token = token?.isEmpty == true ? nil : token
        if let sesion {
            self.sesion = sesion
        } else {
            let config = URLSessionConfiguration.ephemeral  // nada del DNI queda en caché
            config.timeoutIntervalForRequest = 60
            self.sesion = URLSession(configuration: config)
        }
    }

    /// Lee el DNI de una o más fotos (frente y dorso en cualquier orden; alcanza con una).
    /// `recortes`: devolver también la tarjeta enderezada y la cara (`Lectura.recortes`).
    /// `esperado`: lo que declaró la persona, para compararlo (`Lectura.comparacion`).
    public func leer(_ fotos: Foto..., exhaustivo: Bool = false, recortes: Bool = false,
                     esperado: Esperado? = nil) async throws -> Lectura {
        try await leer(fotos, exhaustivo: exhaustivo, recortes: recortes, esperado: esperado)
    }

    public func leer(_ fotos: [Foto], exhaustivo: Bool = false, recortes: Bool = false,
                     esperado: Esperado? = nil) async throws -> Lectura {
        guard !fotos.isEmpty else {
            throw ErrorLector(estado: 0, codigo: "sin_fotos", mensaje: "Mandá al menos una foto.")
        }
        let limite = "lector-dni-\(UUID().uuidString)"
        var cuerpo = Data()
        for (i, f) in fotos.enumerated() {
            let ext = f.tipo == "application/pdf" ? "pdf" : "jpg"
            cuerpo.append("--\(limite)\r\nContent-Disposition: form-data; name=\"\(f.campo)\"; filename=\"foto\(i).\(ext)\"\r\n"
                          + "Content-Type: \(f.tipo)\r\n\r\n")
            cuerpo.append(f.datos)
            cuerpo.append("\r\n")
        }
        if let esperado {
            cuerpo.append("--\(limite)\r\nContent-Disposition: form-data; name=\"esperado\"\r\n"
                          + "Content-Type: application/json; charset=utf-8\r\n\r\n")
            let codificador = JSONEncoder()
            codificador.outputFormatting = .sortedKeys
            cuerpo.append(try codificador.encode(esperado))
            cuerpo.append("\r\n")
        }
        cuerpo.append("--\(limite)--\r\n")

        var comp = URLComponents(url: url.appendingPathComponent("v1/leer"), resolvingAgainstBaseURL: false)!
        var q: [URLQueryItem] = []
        if exhaustivo { q.append(URLQueryItem(name: "exhaustivo", value: "1")) }
        if recortes { q.append(URLQueryItem(name: "recortes", value: "1")) }
        if !q.isEmpty { comp.queryItems = q }
        var pedido = URLRequest(url: comp.url!)
        pedido.httpMethod = "POST"
        pedido.setValue("multipart/form-data; boundary=\(limite)", forHTTPHeaderField: "Content-Type")
        pedido.setValue("application/json", forHTTPHeaderField: "Accept")
        if let token { pedido.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
        pedido.httpBody = cuerpo

        let (datos, respuesta) = try await sesion.data(for: pedido)
        let estado = (respuesta as? HTTPURLResponse)?.statusCode ?? 0
        guard estado == 200 else {
            let e = try? JSONDecoder().decode(CuerpoError.self, from: datos)
            throw ErrorLector(estado: estado, codigo: e?.codigo ?? "", mensaje: e?.mensaje ?? e?.detail ?? "Error \(estado)")
        }
        return try JSONDecoder().decode(Lectura.self, from: datos)
    }

    private struct CuerpoError: Decodable { let codigo: String?; let mensaje: String?; let detail: String? }
}

private extension Data {
    mutating func append(_ s: String) { append(s.data(using: .utf8)!) }
}

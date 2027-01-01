import Foundation

/// Respuesta de `POST /v1/leer` (esquema/lectura.schema.json). Lo que no vino se completa con vacío.
public struct Lectura: Decodable, Sendable {
    /// Hay número y nacimiento con confianza alta o media.
    public let ok: Bool
    /// alta | media | baja | nula
    public let confianza: Confianza
    public let datos: Datos
    /// Campo → de dónde salió: pdf417 | mrz | ocr.
    public let fuentes: [String: String]
    public let edad: Int?
    public let vencido: Bool?
    /// 2012 (código en el frente), 2009 (código en el dorso), nuevo (sin PDF417: QR en el dorso), desconocido o vacío.
    public let formato: String
    public let verificaciones: Verificaciones
    public let imagenes: [Imagen]
    public let avisos: [Aviso]
    /// Milisegundos que tardó la lectura.
    public let ms: Int
    /// Sólo si se pidieron (`recortes: true`).
    public let recortes: Recortes?
    /// Sólo si se pasó `esperado`: lo leído contra lo declarado.
    public let comparacion: Comparacion?

    /// Si la lectura trae el aviso (p. ej. `"fuentes_no_coinciden"`).
    public func tiene(_ codigo: String) -> Bool { avisos.contains { $0.codigo == codigo } }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: Claves.self)
        ok = try c.decodeIfPresent(Bool.self, forKey: .ok) ?? false
        confianza = try c.decodeIfPresent(Confianza.self, forKey: .confianza) ?? .nula
        datos = try c.decodeIfPresent(Datos.self, forKey: .datos) ?? Datos()
        fuentes = try c.decodeIfPresent([String: String].self, forKey: .fuentes) ?? [:]
        edad = try c.decodeIfPresent(Int.self, forKey: .edad)
        vencido = try c.decodeIfPresent(Bool.self, forKey: .vencido)
        formato = try c.decodeIfPresent(String.self, forKey: .formato) ?? ""
        verificaciones = try c.decodeIfPresent(Verificaciones.self, forKey: .verificaciones) ?? Verificaciones()
        imagenes = try c.decodeIfPresent([Imagen].self, forKey: .imagenes) ?? []
        avisos = try c.decodeIfPresent([Aviso].self, forKey: .avisos) ?? []
        ms = try c.decodeIfPresent(Int.self, forKey: .ms) ?? 0
        recortes = try c.decodeIfPresent(Recortes.self, forKey: .recortes)
        comparacion = try c.decodeIfPresent(Comparacion.self, forKey: .comparacion)
    }

    private enum Claves: String, CodingKey {
        case ok, confianza, datos, fuentes, edad, vencido, formato, verificaciones, imagenes, avisos, ms, recortes, comparacion
    }
}

public enum Confianza: String, Decodable, Sendable, Comparable {
    case nula, baja, media, alta

    private var orden: Int { [.nula, .baja, .media, .alta].firstIndex(of: self)! }
    public static func < (a: Confianza, b: Confianza) -> Bool { a.orden < b.orden }

    public init(from decoder: Decoder) throws {
        self = Confianza(rawValue: try decoder.singleValueContainer().decode(String.self)) ?? .nula
    }
}

/// Datos impresos del DNI. Fechas AAAA-MM-DD; lo que no se leyó, cadena vacía.
public struct Datos: Decodable, Sendable {
    public var numero = "", apellido = "", nombres = "", sexo = ""
    public var nacimiento = "", emision = "", vencimiento = ""
    public var tramite = "", ejemplar = "", nacionalidad = ""
    /// CUIL del dorso (11 dígitos), validado con su verificador.
    public var cuil = ""

    public init() {}

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: Claves.self)
        func s(_ k: Claves) throws -> String { try c.decodeIfPresent(String.self, forKey: k) ?? "" }
        numero = try s(.numero); apellido = try s(.apellido); nombres = try s(.nombres); sexo = try s(.sexo)
        nacimiento = try s(.nacimiento); emision = try s(.emision); vencimiento = try s(.vencimiento)
        tramite = try s(.tramite); ejemplar = try s(.ejemplar); nacionalidad = try s(.nacionalidad)
        cuil = try s(.cuil)
    }

    private enum Claves: String, CodingKey {
        case numero, apellido, nombres, sexo, nacimiento, emision, vencimiento, tramite, ejemplar, nacionalidad, cuil
    }
}

public struct Verificaciones: Decodable, Sendable {
    public var pdf417 = false, mrz = false
    public var mrzControles: [String: Bool] = [:]
    public var mrzCorregida = false, ocrFrente = false, cuil = false
    public var coinciden: [String: Bool] = [:]

    public init() {}

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: Claves.self)
        func b(_ k: Claves) throws -> Bool { try c.decodeIfPresent(Bool.self, forKey: k) ?? false }
        pdf417 = try b(.pdf417); mrz = try b(.mrz); mrzCorregida = try b(.mrz_corregida)
        ocrFrente = try b(.ocr_frente); cuil = try b(.cuil)
        mrzControles = try c.decodeIfPresent([String: Bool].self, forKey: .mrz_controles) ?? [:]
        coinciden = try c.decodeIfPresent([String: Bool].self, forKey: .coinciden) ?? [:]
    }

    private enum Claves: String, CodingKey {
        case pdf417, mrz, mrz_controles, mrz_corregida, ocr_frente, cuil, coinciden
    }
}

public struct Imagen: Decodable, Sendable {
    public let indice: Int
    /// frente | dorso | ambos | desconocido
    public let lado: String
    public let tarjetaEncontrada: Bool
    public let tarjetas: Int
    public let paginas: Int
    public let nitidez: Double
    public let reflejo: Double
    public let hallazgos: [String]

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: Claves.self)
        indice = try c.decodeIfPresent(Int.self, forKey: .indice) ?? 0
        lado = try c.decodeIfPresent(String.self, forKey: .lado) ?? "desconocido"
        tarjetaEncontrada = try c.decodeIfPresent(Bool.self, forKey: .tarjeta_encontrada) ?? false
        tarjetas = try c.decodeIfPresent(Int.self, forKey: .tarjetas) ?? 0
        paginas = try c.decodeIfPresent(Int.self, forKey: .paginas) ?? 1
        nitidez = try c.decodeIfPresent(Double.self, forKey: .nitidez) ?? 0
        reflejo = try c.decodeIfPresent(Double.self, forKey: .reflejo) ?? 0
        hallazgos = try c.decodeIfPresent([String].self, forKey: .hallazgos) ?? []
    }

    private enum Claves: String, CodingKey {
        case indice, lado, tarjeta_encontrada, tarjetas, paginas, nitidez, reflejo, hallazgos
    }
}

public struct Aviso: Decodable, Sendable {
    /// Código estable: sin_pdf417, sin_mrz, fuentes_no_coinciden, dni_vencido, foto_movida, reflejo…
    public let codigo: String
    /// Explicación en castellano, para mostrar.
    public let mensaje: String
}

/// La tarjeta enderezada de cada lado y la cara del frente, como data URL JPEG.
public struct Recortes: Decodable, Sendable {
    public let frente: String?
    public let dorso: String?
    /// La foto de la persona (3:4).
    public let cara: String?

    /// Los bytes JPEG de un recorte (para `UIImage(data:)`).
    public static func datos(_ dataURL: String?) -> Data? {
        guard let dataURL, let coma = dataURL.firstIndex(of: ",") else { return nil }
        return Data(base64Encoded: String(dataURL[dataURL.index(after: coma)...]))
    }
}

/// Lo que declaró la persona, para compararlo con lo leído. Lo que queda en nil no se compara.
public struct Esperado: Encodable, Sendable {
    public var numero: String?
    public var apellido: String?
    public var nombres: String?
    /// M, F o X.
    public var sexo: String?
    /// AAAA-MM-DD o DD/MM/AAAA.
    public var nacimiento: String?
    public var cuil: String?

    public init(numero: String? = nil, apellido: String? = nil, nombres: String? = nil, sexo: String? = nil,
                nacimiento: String? = nil, cuil: String? = nil) {
        self.numero = numero; self.apellido = apellido; self.nombres = nombres
        self.sexo = sexo; self.nacimiento = nacimiento; self.cuil = cuil
    }
}

/// Lo leído contra lo declarado.
public struct Comparacion: Decodable, Sendable {
    /// La lectura es confiable (alta o media) y todos los campos declarados dan «si».
    public let coincide: Bool
    /// Por campo declarado: "si", "parcial", "no" o "sin_leer".
    public let campos: [String: String]
}

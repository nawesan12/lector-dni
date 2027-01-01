import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif
import XCTest
@testable import LectorDNI

/// Servidor falso: responde lo que diga `respuesta` y guarda el último pedido.
final class Falso: URLProtocol {
    nonisolated(unsafe) static var respuesta: (Int, String) = (200, "{}")
    nonisolated(unsafe) static var ultimo: URLRequest?
    nonisolated(unsafe) static var cuerpo = Data()

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func startLoading() {
        Falso.ultimo = request
        Falso.cuerpo = request.httpBody ?? leer(request.httpBodyStream)
        let r = HTTPURLResponse(url: request.url!, statusCode: Falso.respuesta.0, httpVersion: nil,
                                headerFields: ["Content-Type": "application/json"])!
        client?.urlProtocol(self, didReceive: r, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Falso.respuesta.1.data(using: .utf8)!)
        client?.urlProtocolDidFinishLoading(self)
    }
    override func stopLoading() {}

    private func leer(_ s: InputStream?) -> Data {
        guard let s else { return Data() }
        s.open(); defer { s.close() }
        var d = Data(), buf = [UInt8](repeating: 0, count: 4096)
        while s.hasBytesAvailable { let n = s.read(&buf, maxLength: buf.count); if n <= 0 { break }; d.append(buf, count: n) }
        return d
    }
}

final class LectorDNITests: XCTestCase {
    func lector(token: String? = "secreto") -> LectorDNI {
        let c = URLSessionConfiguration.ephemeral
        c.protocolClasses = [Falso.self]
        return LectorDNI(url: URL(string: "http://lector.local")!, token: token, sesion: URLSession(configuration: c))
    }

    func testLee() async throws {
        Falso.respuesta = (200, #"{"ok":true,"confianza":"alta","datos":{"numero":"30123456","nacimiento":"1985-05-12","cuil":"27301234568"},"#
                               + #""edad":41,"vencido":false,"verificaciones":{"pdf417":true,"mrz":true,"coinciden":{"numero":true}},"#
                               + #""imagenes":[{"indice":0,"lado":"frente","tarjeta_encontrada":true,"nitidez":300,"reflejo":0,"hallazgos":["pdf417"]}],"#
                               + #""avisos":[{"codigo":"reflejo","mensaje":"x"}],"ms":2400}"#)
        let l = try await lector().leer(.frente(Data([1])), .dorso(Data([2])), exhaustivo: true)
        XCTAssertTrue(l.ok)
        XCTAssertEqual(l.confianza, .alta)
        XCTAssertTrue(l.confianza >= .media)
        XCTAssertEqual(l.datos.numero, "30123456")
        XCTAssertEqual(l.datos.cuil, "27301234568")
        XCTAssertEqual(l.datos.apellido, "")
        XCTAssertEqual(l.edad, 41)
        XCTAssertEqual(l.verificaciones.coinciden["numero"], true)
        XCTAssertEqual(l.imagenes.first?.lado, "frente")
        XCTAssertTrue(l.tiene("reflejo"))
        XCTAssertFalse(l.tiene("dni_vencido"))

        let p = try XCTUnwrap(Falso.ultimo)
        XCTAssertEqual(p.url?.absoluteString, "http://lector.local/v1/leer?exhaustivo=1")
        XCTAssertEqual(p.value(forHTTPHeaderField: "Authorization"), "Bearer secreto")
        let cuerpo = String(decoding: Falso.cuerpo, as: UTF8.self)
        XCTAssertTrue(cuerpo.contains(#"name="frente""#) && cuerpo.contains(#"name="dorso""#))
    }

    func testEsperado() async throws {
        Falso.respuesta = (200, #"{"ok":true,"comparacion":{"coincide":true,"campos":{"numero":"si"}}}"#)
        let l = try await lector().leer(.frente(Data([1])), esperado: Esperado(numero: "30123456", apellido: "Gómez"))
        XCTAssertEqual(l.comparacion?.coincide, true)
        XCTAssertEqual(l.comparacion?.campos["numero"], "si")
        XCTAssertEqual(Falso.ultimo?.url?.absoluteString, "http://lector.local/v1/leer")
        let cuerpo = String(decoding: Falso.cuerpo, as: UTF8.self)
        XCTAssertTrue(cuerpo.contains(#"name="esperado""#))
        XCTAssertTrue(cuerpo.contains(#"{"apellido":"Gómez","numero":"30123456"}"#))
    }

    func testError() async {
        Falso.respuesta = (401, #"{"codigo":"token_invalido","mensaje":"Falta el token o no es válido.","detail":"x"}"#)
        do {
            _ = try await lector(token: nil).leer(Foto(datos: Data([1])))
            XCTFail("tendría que fallar")
        } catch let e as ErrorLector {
            XCTAssertEqual(e.estado, 401)
            XCTAssertEqual(e.codigo, "token_invalido")
            XCTAssertNil(Falso.ultimo?.value(forHTTPHeaderField: "Authorization"))
        } catch { XCTFail("\(error)") }
    }

    func testSinFotos() async {
        do { _ = try await lector().leer([]); XCTFail() } catch let e as ErrorLector { XCTAssertEqual(e.codigo, "sin_fotos") } catch { XCTFail() }
    }
}

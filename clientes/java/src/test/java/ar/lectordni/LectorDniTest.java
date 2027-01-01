package ar.lectordni;

import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.jupiter.api.Assertions.*;

class LectorDniTest {
    static final String LECTURA = "{\"ok\":true,\"confianza\":\"alta\",\"datos\":{\"numero\":\"30123456\",\"cuil\":\"27301234568\"},"
            + "\"fuentes\":{\"numero\":\"pdf417\"},\"edad\":41,\"vencido\":false,\"formato\":\"2012\","
            + "\"verificaciones\":{\"pdf417\":true,\"mrz\":true,\"mrz_controles\":{\"numero\":true},\"coinciden\":{\"numero\":true},\"campo_nuevo\":1},"
            + "\"imagenes\":[{\"indice\":0,\"lado\":\"frente\",\"tarjeta_encontrada\":true,\"nitidez\":300.5,\"reflejo\":0.0,\"hallazgos\":[\"pdf417\"]}],"
            + "\"avisos\":[{\"codigo\":\"reflejo\",\"mensaje\":\"x\"}],\"ms\":2100}";

    HttpServer srv;
    final AtomicReference<String> visto = new AtomicReference<>();

    @BeforeEach
    void levantar() throws Exception {
        srv = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        srv.createContext("/v1/leer", ex -> {
            String cuerpo = new String(ex.getRequestBody().readAllBytes(), StandardCharsets.ISO_8859_1);
            visto.set(ex.getRequestURI() + "|" + ex.getRequestHeaders().getFirst("Authorization") + "|" + cuerpo);
            boolean ok = "Bearer secreto".equals(ex.getRequestHeaders().getFirst("Authorization"));
            byte[] r = (ok ? LECTURA : "{\"codigo\":\"token_invalido\",\"mensaje\":\"Falta el token o no es válido.\"}")
                    .getBytes(StandardCharsets.UTF_8);
            ex.sendResponseHeaders(ok ? 200 : 401, r.length);
            try (OutputStream o = ex.getResponseBody()) { o.write(r); }
        });
        srv.start();
    }

    @AfterEach
    void bajar() { srv.stop(0); }

    String url() { return "http://127.0.0.1:" + srv.getAddress().getPort() + "/"; }

    @Test
    void mandaLasFotosYLeeLaRespuesta() throws Exception {
        Lectura l = new LectorDni(url(), "secreto").leer(
                List.of(LectorDni.Foto.frente(new byte[]{1}), LectorDni.Foto.dorso(new byte[]{2})), true);
        assertTrue(l.ok);
        assertEquals("alta", l.confianza);
        assertEquals("30123456", l.datos.numero);
        assertEquals("27301234568", l.datos.cuil);
        assertEquals(41, l.edad);
        assertTrue(l.verificaciones.coinciden.get("numero"));
        assertEquals("frente", l.imagenes.get(0).lado);
        assertTrue(l.tiene("reflejo"));
        assertFalse(l.tiene("dni_vencido"));
        String v = visto.get();
        assertTrue(v.startsWith("/v1/leer?exhaustivo=1|Bearer secreto|"));
        assertTrue(v.contains("name=\"frente\"") && v.contains("name=\"dorso\""));
    }

    @Test
    void esperadoVaEnElCuerpoSinNulos() throws Exception {
        new LectorDni(url(), "secreto").leer(List.of(LectorDni.Foto.cualquiera(new byte[]{1})), false, false,
                new Esperado().numero("30123456").apellido("Gomez"));
        String v = visto.get();
        assertTrue(v.startsWith("/v1/leer|"));
        assertTrue(v.contains("name=\"esperado\""));
        assertTrue(v.contains("{\"numero\":\"30123456\",\"apellido\":\"Gomez\"}"));
    }

    @Test
    void unErrorTraeElCodigo() {
        LectorDni.LectorDniException e = assertThrows(LectorDni.LectorDniException.class,
                () -> new LectorDni(url(), "otro").leer(LectorDni.Foto.cualquiera(new byte[]{1})));
        assertEquals(401, e.estado);
        assertEquals("token_invalido", e.codigo);
    }

    @Test
    void sinFotosNoLlama() {
        assertThrows(IllegalArgumentException.class, () -> new LectorDni(url()).leer());
    }
}

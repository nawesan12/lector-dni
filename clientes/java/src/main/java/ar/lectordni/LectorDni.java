package ar.lectordni;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.Objects;
import java.util.UUID;

/**
 * Cliente de la API del lector de DNI (POST /v1/leer). Java 11+, también desde Kotlin.
 *
 * <pre>{@code
 * LectorDni lector = new LectorDni("http://localhost:8080", System.getenv("LECTOR_DNI_TOKEN"));
 * Lectura l = lector.leer(Foto.frente(bytesFrente), Foto.dorso(bytesDorso));
 * if (l.ok && !l.tiene("fuentes_no_coinciden")) System.out.println(l.datos.numero);
 * }</pre>
 */
public final class LectorDni {
    private static final ObjectMapper JSON = new ObjectMapper();
    private final String base;
    private final String token;
    private final HttpClient http;
    private Duration espera = Duration.ofSeconds(60);

    public LectorDni(String url) { this(url, null, null); }

    public LectorDni(String url, String token) { this(url, token, null); }

    public LectorDni(String url, String token, HttpClient http) {
        if (url == null || url.isBlank()) throw new IllegalArgumentException("Falta la url del lector.");
        this.base = url.replaceAll("/+$", "");
        this.token = token == null || token.isEmpty() ? null : token;
        this.http = http != null ? http : HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).build();
    }

    public LectorDni conEspera(Duration espera) { this.espera = Objects.requireNonNull(espera); return this; }

    /** Una foto (o PDF) a mandar. Campo: "frente", "dorso" o "fotos" (cualquier lado). */
    public static final class Foto {
        final String campo;
        final byte[] datos;
        final String nombre;

        public Foto(String campo, byte[] datos, String nombre) {
            this.campo = campo == null || campo.isEmpty() ? "fotos" : campo;
            this.datos = Objects.requireNonNull(datos);
            this.nombre = nombre == null ? "foto.jpg" : nombre;
        }

        public static Foto frente(byte[] datos) { return new Foto("frente", datos, "frente.jpg"); }
        public static Foto dorso(byte[] datos) { return new Foto("dorso", datos, "dorso.jpg"); }
        /** Sin decir qué lado es: el lector lo detecta. */
        public static Foto cualquiera(byte[] datos) { return new Foto("fotos", datos, "foto.jpg"); }
        public static Foto desdeArchivo(Path ruta) throws IOException {
            return new Foto("fotos", Files.readAllBytes(ruta), ruta.getFileName().toString());
        }
    }

    /** Error que devolvió la API. {@code codigo} es estable (p. ej. "token_invalido"). */
    public static final class LectorDniException extends IOException {
        public final int estado;
        public final String codigo;

        public LectorDniException(int estado, String codigo, String mensaje) {
            super(mensaje);
            this.estado = estado;
            this.codigo = codigo;
        }
    }

    /** Lee el DNI: frente y dorso en cualquier orden; alcanza con una foto o un PDF. */
    public Lectura leer(Foto... fotos) throws IOException, InterruptedException {
        return leer(List.of(fotos), false);
    }

    /** @param exhaustivo leer también el texto impreso del frente para cruzarlo (más lento) */
    public Lectura leer(List<Foto> fotos, boolean exhaustivo) throws IOException, InterruptedException {
        return leer(fotos, exhaustivo, false);
    }

    /**
     * @param exhaustivo leer también el texto impreso del frente para cruzarlo (más lento)
     * @param recortes devolver también la tarjeta enderezada y la cara ({@link Lectura#recortes})
     */
    public Lectura leer(List<Foto> fotos, boolean exhaustivo, boolean recortes) throws IOException, InterruptedException {
        return leer(fotos, exhaustivo, recortes, null);
    }

    /**
     * @param exhaustivo leer también el texto impreso del frente para cruzarlo (más lento)
     * @param recortes devolver también la tarjeta enderezada y la cara ({@link Lectura#recortes})
     * @param esperado lo que declaró la persona, para compararlo ({@link Lectura#comparacion}); puede ser null
     */
    public Lectura leer(List<Foto> fotos, boolean exhaustivo, boolean recortes, Esperado esperado)
            throws IOException, InterruptedException {
        if (fotos.isEmpty()) throw new IllegalArgumentException("Mandá al menos una foto.");
        String limite = "----lectordni" + UUID.randomUUID();
        ByteArrayOutputStream cuerpo = new ByteArrayOutputStream();
        for (Foto f : fotos) {
            String cab = "--" + limite + "\r\nContent-Disposition: form-data; name=\"" + f.campo + "\"; filename=\""
                    + f.nombre.replace("\"", "") + "\"\r\nContent-Type: application/octet-stream\r\n\r\n";
            cuerpo.write(cab.getBytes(StandardCharsets.UTF_8));
            cuerpo.write(f.datos);
            cuerpo.write("\r\n".getBytes(StandardCharsets.UTF_8));
        }
        if (esperado != null) {
            String cab = "--" + limite + "\r\nContent-Disposition: form-data; name=\"esperado\"\r\n"
                    + "Content-Type: application/json; charset=utf-8\r\n\r\n";
            cuerpo.write(cab.getBytes(StandardCharsets.UTF_8));
            cuerpo.write(JSON.writeValueAsBytes(esperado));
            cuerpo.write("\r\n".getBytes(StandardCharsets.UTF_8));
        }
        cuerpo.write(("--" + limite + "--\r\n").getBytes(StandardCharsets.UTF_8));

        HttpRequest.Builder pedido = HttpRequest.newBuilder(URI.create(base + "/v1/leer" + consulta(exhaustivo, recortes)))
                .timeout(espera)
                .header("Content-Type", "multipart/form-data; boundary=" + limite)
                .POST(HttpRequest.BodyPublishers.ofByteArray(cuerpo.toByteArray()));
        if (token != null) pedido.header("Authorization", "Bearer " + token);
        HttpResponse<String> r = http.send(pedido.build(), HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
        if (r.statusCode() != 200) throw error(r);
        return JSON.readValue(r.body(), Lectura.class);
    }

    private static LectorDniException error(HttpResponse<String> r) {
        String codigo = "", mensaje = "El lector respondió " + r.statusCode() + ".";
        try {
            JsonNode j = JSON.readTree(r.body());
            if (j.hasNonNull("codigo")) codigo = j.get("codigo").asText();
            if (j.hasNonNull("mensaje")) mensaje = j.get("mensaje").asText();
            else if (j.hasNonNull("detail")) mensaje = j.get("detail").asText();
        } catch (IOException ignorado) {
            // cuerpo que no es JSON: queda el mensaje genérico
        }
        return new LectorDniException(r.statusCode(), codigo, mensaje);
    }

    private static String consulta(boolean exhaustivo, boolean recortes) {
        if (exhaustivo && recortes) return "?exhaustivo=1&recortes=1";
        if (exhaustivo) return "?exhaustivo=1";
        return recortes ? "?recortes=1" : "";
    }
}

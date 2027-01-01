package ar.lectordni;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** Resultado de una lectura (esquema/lectura.schema.json). Los campos desconocidos se ignoran. */
@JsonIgnoreProperties(ignoreUnknown = true)
public class Lectura {
    /** Hay número y nacimiento con confianza alta o media. */
    public boolean ok;
    /** alta | media | baja | nula. */
    public String confianza = "nula";
    public Datos datos = new Datos();
    /** De dónde salió cada dato: pdf417 | mrz | ocr. */
    public Map<String, String> fuentes = new HashMap<>();
    public Integer edad;
    public Boolean vencido;
    public String formato = "";
    public Verificaciones verificaciones = new Verificaciones();
    public List<Imagen> imagenes = new ArrayList<>();
    public List<Aviso> avisos = new ArrayList<>();
    /** Milisegundos que tardó la lectura. */
    public int ms;
    /** Sólo si se pidieron: JPEG en data URL ("data:image/jpeg;base64,…"). Si no, null. */
    public Recortes recortes;
    /** Sólo si se pasó un {@link Esperado}: lo leído contra lo declarado. Si no, null. */
    public Comparacion comparacion;

    /** Por campo declarado: "si", "parcial", "no" o "sin_leer". */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class Comparacion {
        /** La lectura es confiable (alta o media) y todos los campos declarados dan "si". */
        public boolean coincide;
        public Map<String, String> campos = new HashMap<>();
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class Recortes {
        /** El frente enderezado y derecho. */
        public String frente;
        /** El dorso enderezado y derecho. */
        public String dorso;
        /** La foto de la persona, recortada del frente (3:4). */
        public String cara;
    }

    /** ¿Trae este aviso? (p. ej. "fuentes_no_coinciden"). */
    public boolean tiene(String codigo) {
        return avisos.stream().anyMatch(a -> codigo.equals(a.codigo));
    }

    /** Datos impresos. Fechas en AAAA-MM-DD; lo que no se leyó va vacío. */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class Datos {
        public String numero = "", apellido = "", nombres = "", sexo = "", nacimiento = "", emision = "",
                vencimiento = "", tramite = "", ejemplar = "", nacionalidad = "", cuil = "";
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class Verificaciones {
        public boolean pdf417, mrz;
        @JsonProperty("mrz_controles") public Map<String, Boolean> mrzControles = new HashMap<>();
        @JsonProperty("mrz_corregida") public boolean mrzCorregida;
        @JsonProperty("ocr_frente") public boolean ocrFrente;
        public boolean cuil;
        public Map<String, Boolean> coinciden = new HashMap<>();
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class Imagen {
        public int indice;
        /** frente | dorso | ambos | desconocido. */
        public String lado = "desconocido";
        @JsonProperty("tarjeta_encontrada") public boolean tarjetaEncontrada;
        public int tarjetas;
        public int paginas = 1;
        public double nitidez, reflejo;
        public List<String> hallazgos = new ArrayList<>();
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class Aviso {
        public String codigo = "", mensaje = "";
    }
}

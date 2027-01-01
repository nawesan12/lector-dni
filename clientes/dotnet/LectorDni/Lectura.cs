using System.Collections.Generic;
using System.Linq;
using System.Text.Json.Serialization;

namespace LectorDni;

/// <summary>Resultado de una lectura (esquema/lectura.schema.json).</summary>
public sealed class Lectura
{
    /// <summary>Hay número y nacimiento con confianza alta o media.</summary>
    [JsonPropertyName("ok")] public bool Ok { get; set; }

    /// <summary>alta | media | baja | nula.</summary>
    [JsonPropertyName("confianza")] public string Confianza { get; set; } = "nula";

    [JsonPropertyName("datos")] public DatosDni Datos { get; set; } = new();

    /// <summary>De dónde salió cada dato: pdf417 | mrz | ocr.</summary>
    [JsonPropertyName("fuentes")] public Dictionary<string, string> Fuentes { get; set; } = new();

    [JsonPropertyName("edad")] public int? Edad { get; set; }
    [JsonPropertyName("vencido")] public bool? Vencido { get; set; }

    /// <summary>2012 (código en el frente), 2009 (código en el dorso), nuevo (sin PDF417: QR en el dorso), desconocido o vacío.</summary>
    [JsonPropertyName("formato")] public string Formato { get; set; } = "";

    [JsonPropertyName("verificaciones")] public Verificaciones Verificaciones { get; set; } = new();
    [JsonPropertyName("imagenes")] public List<InfoImagen> Imagenes { get; set; } = new();
    [JsonPropertyName("avisos")] public List<Aviso> Avisos { get; set; } = new();

    /// <summary>Milisegundos que tardó la lectura.</summary>
    [JsonPropertyName("ms")] public int Ms { get; set; }

    /// <summary>Sólo si se pidieron: JPEG en data URL ("data:image/jpeg;base64,…"). Si no, null.</summary>
    [JsonPropertyName("recortes")] public Recortes? Recortes { get; set; }

    /// <summary>Sólo si se pasó <see cref="Esperado"/>: lo leído contra lo declarado. Si no, null.</summary>
    [JsonPropertyName("comparacion")] public Comparacion? Comparacion { get; set; }

    /// <summary>Confianza alta: dos fuentes independientes coinciden.</summary>
    [JsonIgnore] public bool EsConfiable => Confianza == "alta";

    /// <summary>¿La lectura trae este aviso? (p. ej. "fuentes_no_coinciden").</summary>
    public bool Tiene(string codigo) => Avisos.Any(a => a.Codigo == codigo);
}

/// <summary>Datos impresos del DNI. Fechas en AAAA-MM-DD; lo que no se leyó va vacío.</summary>
public sealed class DatosDni
{
    [JsonPropertyName("numero")] public string Numero { get; set; } = "";
    [JsonPropertyName("apellido")] public string Apellido { get; set; } = "";
    [JsonPropertyName("nombres")] public string Nombres { get; set; } = "";
    [JsonPropertyName("sexo")] public string Sexo { get; set; } = "";
    [JsonPropertyName("nacimiento")] public string Nacimiento { get; set; } = "";
    [JsonPropertyName("emision")] public string Emision { get; set; } = "";
    [JsonPropertyName("vencimiento")] public string Vencimiento { get; set; } = "";
    [JsonPropertyName("tramite")] public string Tramite { get; set; } = "";
    [JsonPropertyName("ejemplar")] public string Ejemplar { get; set; } = "";
    [JsonPropertyName("nacionalidad")] public string Nacionalidad { get; set; } = "";
    /// <summary>CUIL impreso en el dorso, validado con su dígito verificador (11 dígitos).</summary>
    [JsonPropertyName("cuil")] public string Cuil { get; set; } = "";
}

public sealed class Verificaciones
{
    [JsonPropertyName("pdf417")] public bool Pdf417 { get; set; }
    [JsonPropertyName("mrz")] public bool Mrz { get; set; }
    [JsonPropertyName("mrz_controles")] public Dictionary<string, bool> MrzControles { get; set; } = new();
    [JsonPropertyName("mrz_corregida")] public bool MrzCorregida { get; set; }
    [JsonPropertyName("ocr_frente")] public bool OcrFrente { get; set; }
    [JsonPropertyName("cuil")] public bool Cuil { get; set; }
    [JsonPropertyName("coinciden")] public Dictionary<string, bool> Coinciden { get; set; } = new();
}

public sealed class InfoImagen
{
    [JsonPropertyName("indice")] public int Indice { get; set; }
    /// <summary>frente | dorso | ambos | desconocido.</summary>
    [JsonPropertyName("lado")] public string Lado { get; set; } = "desconocido";
    [JsonPropertyName("tarjeta_encontrada")] public bool TarjetaEncontrada { get; set; }
    [JsonPropertyName("tarjetas")] public int Tarjetas { get; set; }
    [JsonPropertyName("paginas")] public int Paginas { get; set; } = 1;
    [JsonPropertyName("nitidez")] public double Nitidez { get; set; }
    [JsonPropertyName("reflejo")] public double Reflejo { get; set; }
    [JsonPropertyName("hallazgos")] public List<string> Hallazgos { get; set; } = new();
}

public sealed class Aviso
{
    [JsonPropertyName("codigo")] public string Codigo { get; set; } = "";
    [JsonPropertyName("mensaje")] public string Mensaje { get; set; } = "";
}

/// <summary>La tarjeta enderezada de cada lado y la cara del frente, como data URL JPEG.</summary>
public sealed class Recortes
{
    [JsonPropertyName("frente")] public string? Frente { get; set; }
    [JsonPropertyName("dorso")] public string? Dorso { get; set; }
    /// <summary>La foto de la persona, recortada del frente (3:4).</summary>
    [JsonPropertyName("cara")] public string? Cara { get; set; }
}

/// <summary>Lo que declaró la persona, para compararlo con lo leído. Lo que queda en null no se compara.</summary>
public sealed class Esperado
{
    [JsonPropertyName("numero")] public string? Numero { get; set; }
    [JsonPropertyName("apellido")] public string? Apellido { get; set; }
    [JsonPropertyName("nombres")] public string? Nombres { get; set; }
    /// <summary>M, F o X.</summary>
    [JsonPropertyName("sexo")] public string? Sexo { get; set; }
    /// <summary>AAAA-MM-DD o DD/MM/AAAA.</summary>
    [JsonPropertyName("nacimiento")] public string? Nacimiento { get; set; }
    [JsonPropertyName("cuil")] public string? Cuil { get; set; }
}

/// <summary>Por campo declarado: "si", "parcial", "no" o "sin_leer".</summary>
public sealed class Comparacion
{
    /// <summary>La lectura es confiable (alta o media) y todos los campos declarados dan "si".</summary>
    [JsonPropertyName("coincide")] public bool Coincide { get; set; }
    [JsonPropertyName("campos")] public Dictionary<string, string> Campos { get; set; } = new();
}

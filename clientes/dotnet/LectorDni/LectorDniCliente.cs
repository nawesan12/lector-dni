using System;
using System.Collections.Generic;
using System.IO;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;

namespace LectorDni;

/// <summary>Error que devolvió la API del lector.</summary>
public sealed class LectorDniException : Exception
{
    public int Estado { get; }
    public LectorDniException(string mensaje, int estado) : base(mensaje) => Estado = estado;
}

/// <summary>Una foto a mandar. Campo: "frente", "dorso" o "fotos" (cualquier lado).</summary>
public sealed class Foto
{
    public string Campo { get; }
    public byte[] Datos { get; }
    public string NombreArchivo { get; }

    public Foto(string campo, byte[] datos, string? nombreArchivo = null)
    {
        Campo = string.IsNullOrEmpty(campo) ? "fotos" : campo;
        Datos = datos ?? throw new ArgumentNullException(nameof(datos));
        NombreArchivo = nombreArchivo ?? "foto.jpg";
    }

    public static Foto Frente(byte[] datos) => new("frente", datos, "frente.jpg");
    public static Foto Dorso(byte[] datos) => new("dorso", datos, "dorso.jpg");
    /// <summary>Una foto o PDF sin decir qué lado es (el lector lo detecta).</summary>
    public static Foto Cualquiera(byte[] datos, string? nombre = null) => new("fotos", datos, nombre);
    public static Foto DesdeArchivo(string ruta, string campo = "fotos") => new(campo, File.ReadAllBytes(ruta), Path.GetFileName(ruta));
}

/// <summary>
/// Cliente de la API del lector de DNI (POST /v1/leer).
/// <code>
/// using var lector = new LectorDniCliente("http://localhost:8080", token);
/// var l = await lector.LeerAsync(Foto.Frente(frente), Foto.Dorso(dorso));
/// if (l.Ok &amp;&amp; !l.Tiene("fuentes_no_coinciden")) Console.WriteLine(l.Datos.Numero);
/// </code>
/// Con IHttpClientFactory, pasá tu HttpClient al constructor.
/// </summary>
public sealed class LectorDniCliente : IDisposable
{
    private static readonly JsonSerializerOptions Json = new() { PropertyNameCaseInsensitive = true };
    private static readonly JsonSerializerOptions SinNulos = new()
        { DefaultIgnoreCondition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull };
    private readonly HttpClient _http;
    private readonly bool _propio;
    private readonly string _base;
    private readonly string? _token;

    public LectorDniCliente(string url, string? token = null, HttpClient? http = null)
    {
        if (string.IsNullOrWhiteSpace(url)) throw new ArgumentException("Falta la url del lector.", nameof(url));
        _base = url.TrimEnd('/');
        _token = string.IsNullOrEmpty(token) ? null : token;
        _propio = http is null;
        _http = http ?? new HttpClient { Timeout = TimeSpan.FromSeconds(60) };
    }

    /// <summary>Lee el DNI. Frente y dorso en cualquier orden; alcanza con una foto o un PDF.</summary>
    public Task<Lectura> LeerAsync(params Foto[] fotos) => LeerAsync(fotos, false, CancellationToken.None);

    /// <param name="fotos">Fotos o PDF: frente y dorso en cualquier orden.</param>
    /// <param name="exhaustivo">Leer también el texto impreso del frente para cruzarlo (más lento).</param>
    /// <param name="ct">Cancelación.</param>
    public Task<Lectura> LeerAsync(IEnumerable<Foto> fotos, bool exhaustivo, CancellationToken ct = default)
        => LeerAsync(fotos, exhaustivo, false, ct);

    /// <param name="fotos">Fotos o PDF: frente y dorso en cualquier orden.</param>
    /// <param name="exhaustivo">Leer también el texto impreso del frente para cruzarlo (más lento).</param>
    /// <param name="recortes">Devolver también la tarjeta enderezada y la cara (<see cref="Lectura.Recortes"/>).</param>
    /// <param name="ct">Cancelación.</param>
    public Task<Lectura> LeerAsync(IEnumerable<Foto> fotos, bool exhaustivo, bool recortes, CancellationToken ct = default)
        => LeerAsync(fotos, exhaustivo, recortes, null, ct);

    /// <param name="fotos">Fotos o PDF: frente y dorso en cualquier orden.</param>
    /// <param name="exhaustivo">Leer también el texto impreso del frente para cruzarlo (más lento).</param>
    /// <param name="recortes">Devolver también la tarjeta enderezada y la cara (<see cref="Lectura.Recortes"/>).</param>
    /// <param name="esperado">Lo que declaró la persona, para compararlo (<see cref="Lectura.Comparacion"/>).</param>
    /// <param name="ct">Cancelación.</param>
    public async Task<Lectura> LeerAsync(IEnumerable<Foto> fotos, bool exhaustivo, bool recortes, Esperado? esperado,
                                         CancellationToken ct = default)
    {
        using var form = new MultipartFormDataContent();
        var hay = false;
        foreach (var f in fotos)
        {
            var parte = new ByteArrayContent(f.Datos);
            parte.Headers.ContentType = new MediaTypeHeaderValue("application/octet-stream");
            form.Add(parte, f.Campo, f.NombreArchivo);
            hay = true;
        }
        if (!hay) throw new ArgumentException("Mandá al menos una foto.", nameof(fotos));
        if (esperado != null)
            form.Add(new StringContent(JsonSerializer.Serialize(esperado, SinNulos), System.Text.Encoding.UTF8, "application/json"), "esperado");

        using var pedido = new HttpRequestMessage(HttpMethod.Post, _base + "/v1/leer" + (exhaustivo && recortes ? "?exhaustivo=1&recortes=1" : exhaustivo ? "?exhaustivo=1" : recortes ? "?recortes=1" : "")) { Content = form };
        if (_token != null) pedido.Headers.Authorization = new AuthenticationHeaderValue("Bearer", _token);
        using var resp = await _http.SendAsync(pedido, ct).ConfigureAwait(false);
        var cuerpo = await resp.Content.ReadAsStringAsync().ConfigureAwait(false);
        if (!resp.IsSuccessStatusCode)
            throw new LectorDniException(Detalle(cuerpo) ?? $"El lector respondió {(int)resp.StatusCode}.", (int)resp.StatusCode);
        return JsonSerializer.Deserialize<Lectura>(cuerpo, Json)
               ?? throw new LectorDniException("El lector no devolvió una lectura.", (int)resp.StatusCode);
    }

    /// <summary>Estado del servidor (GET /salud).</summary>
    public async Task<JsonElement> SaludAsync(CancellationToken ct = default)
    {
        var cuerpo = await _http.GetStringAsync(_base + "/salud").ConfigureAwait(false);
        return JsonDocument.Parse(cuerpo).RootElement.Clone();
    }

    private static string? Detalle(string cuerpo)
    {
        try
        {
            using var doc = JsonDocument.Parse(cuerpo);
            var raiz = doc.RootElement;
            if (raiz.ValueKind != JsonValueKind.Object) return null;
            foreach (var clave in new[] { "mensaje", "detail" })
                if (raiz.TryGetProperty(clave, out var v) && v.ValueKind == JsonValueKind.String) return v.GetString();
        }
        catch (JsonException) { }
        return null;
    }

    public void Dispose()
    {
        if (_propio) _http.Dispose();
    }
}

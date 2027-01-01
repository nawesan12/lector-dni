using System;
using System.Net;
using System.Net.Http;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using LectorDni;
using Xunit;

public class ClienteTests
{
    private sealed class Falso : HttpMessageHandler
    {
        public HttpRequestMessage? Pedido;
        public string Cuerpo = "";
        private readonly HttpStatusCode _estado;
        private readonly string _respuesta;
        public Falso(HttpStatusCode estado, string respuesta) { _estado = estado; _respuesta = respuesta; }

        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage req, CancellationToken ct)
        {
            Pedido = req;
            Cuerpo = req.Content is null ? "" : await req.Content.ReadAsStringAsync();
            return new HttpResponseMessage(_estado) { Content = new StringContent(_respuesta, Encoding.UTF8, "application/json") };
        }
    }

    private const string Lectura = @"{""ok"":true,""confianza"":""alta"",""datos"":{""numero"":""30123456"",""nacimiento"":""1985-05-12"",""cuil"":""27301234568""},
        ""fuentes"":{""numero"":""pdf417""},""edad"":41,""vencido"":false,""formato"":""2012"",
        ""verificaciones"":{""pdf417"":true,""mrz"":true,""mrz_controles"":{""numero"":true},""mrz_corregida"":false,""ocr_frente"":false,""cuil"":true,""coinciden"":{""numero"":true}},
        ""imagenes"":[{""indice"":0,""lado"":""frente"",""tarjeta_encontrada"":true,""tarjetas"":1,""paginas"":1,""nitidez"":300.5,""reflejo"":0.001,""hallazgos"":[""pdf417""]}],
        ""avisos"":[{""codigo"":""reflejo"",""mensaje"":""x""}],""ms"":2100}";

    [Fact]
    public async Task Manda_las_fotos_y_lee_la_respuesta()
    {
        var falso = new Falso(HttpStatusCode.OK, Lectura);
        using var lector = new LectorDniCliente("http://lector/", "secreto", new HttpClient(falso));
        var l = await lector.LeerAsync(new[] { Foto.Frente(new byte[] { 1 }), Foto.Dorso(new byte[] { 2 }) }, exhaustivo: true);

        Assert.True(l.Ok);
        Assert.True(l.EsConfiable);
        Assert.Equal("30123456", l.Datos.Numero);
        Assert.Equal("27301234568", l.Datos.Cuil);
        Assert.Equal(41, l.Edad);
        Assert.True(l.Verificaciones.Coinciden["numero"]);
        Assert.Equal("frente", l.Imagenes[0].Lado);
        Assert.True(l.Tiene("reflejo"));
        Assert.False(l.Tiene("dni_vencido"));

        Assert.Equal("http://lector/v1/leer?exhaustivo=1", falso.Pedido!.RequestUri!.ToString());
        Assert.Equal("Bearer secreto", falso.Pedido.Headers.Authorization!.ToString());
        Assert.Contains("name=frente", falso.Cuerpo);
        Assert.Contains("name=dorso", falso.Cuerpo);
    }

    [Fact]
    public async Task Esperado_va_en_el_cuerpo_y_se_lee_la_comparacion()
    {
        var falso = new Falso(HttpStatusCode.OK, @"{""ok"":true,""comparacion"":{""coincide"":true,""campos"":{""numero"":""si""}}}");
        using var lector = new LectorDniCliente("http://lector", null, new HttpClient(falso));
        var l = await lector.LeerAsync(new[] { Foto.Cualquiera(new byte[] { 1 }) }, false, false,
                                       new Esperado { Numero = "30123456", Apellido = "Gomez" });
        Assert.True(l.Comparacion!.Coincide);
        Assert.Equal("si", l.Comparacion.Campos["numero"]);
        Assert.Equal("http://lector/v1/leer", falso.Pedido!.RequestUri!.ToString());
        Assert.Contains("name=esperado", falso.Cuerpo);
        Assert.Contains(@"{""numero"":""30123456"",""apellido"":""Gomez""}", falso.Cuerpo);
    }

    [Fact]
    public async Task Un_error_de_la_API_es_LectorDniException()
    {
        var falso = new Falso(HttpStatusCode.Unauthorized, @"{""codigo"":""token_invalido"",""mensaje"":""Falta el token o no es válido.""}");
        using var lector = new LectorDniCliente("http://lector", null, new HttpClient(falso));
        var e = await Assert.ThrowsAsync<LectorDniException>(() => lector.LeerAsync(Foto.Cualquiera(new byte[] { 1 })));
        Assert.Equal(401, e.Estado);
        Assert.Contains("token", e.Message);
    }

    [Fact]
    public async Task Sin_fotos_no_llama()
    {
        using var lector = new LectorDniCliente("http://lector", null, new HttpClient(new Falso(HttpStatusCode.OK, Lectura)));
        await Assert.ThrowsAsync<ArgumentException>(() => lector.LeerAsync(Array.Empty<Foto>()));
    }
}

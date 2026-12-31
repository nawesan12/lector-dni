# LectorDni (.NET)

Cliente .NET de [lector-dni](https://github.com/nawesan12/lector-dni): lee los datos del DNI argentino
(número, nombres, fechas, CUIL) desde fotos del frente y el dorso, o un PDF escaneado.

Compila para **.NET 8** y **.NET Standard 2.0** (.NET Framework 4.6.1+, .NET Core, Xamarin, Unity).

```csharp
using LectorDni;

using var lector = new LectorDniCliente("http://localhost:8080", Environment.GetEnvironmentVariable("LECTOR_DNI_TOKEN"));
var l = await lector.LeerAsync(Foto.Frente(File.ReadAllBytes("frente.jpg")), Foto.Dorso(File.ReadAllBytes("dorso.jpg")));

if (l.Ok && !l.Tiene("fuentes_no_coinciden"))
    Console.WriteLine($"{l.Datos.Numero} · {l.Datos.Apellido}, {l.Datos.Nombres} · {l.Confianza}");
```

En ASP.NET Core, con `IHttpClientFactory`:

```csharp
builder.Services.AddHttpClient("lector-dni");
// ...
var lector = new LectorDniCliente(url, token, factory.CreateClient("lector-dni"));
```

El servidor se levanta con `docker run -p 8080:8080 ghcr.io/nawesan12/lector-dni`.

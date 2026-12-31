# lector_dni (Ruby)

Cliente de la API del [lector de DNI argentino](https://github.com/nawesan12/lector-dni). Sólo biblioteca estándar, Ruby 2.6+ (Rails, Sinatra, Hanami…).

```ruby
# Gemfile
gem "lector_dni", git: "https://github.com/nawesan12/lector-dni", glob: "clientes/ruby/*.gemspec", tag: "v0.3.2"
```

```ruby
require "lector_dni"

lector = LectorDni::Cliente.new("https://lector.ejemplo.com", token: ENV["LECTOR_DNI_TOKEN"])
begin
  l = lector.leer(frente: File.binread("frente.jpg"), dorso: File.binread("dorso.jpg"))
  puts l.datos.numero, l.datos.nacimiento if l.ok?
  warn "no coinciden" if l.tiene?("fuentes_no_coinciden")
rescue LectorDni::Error => e
  puts e.codigo # token_invalido, foto_muy_pesada, ocupado…
end
```

Las fotos también pueden ir sueltas y en cualquier orden (`lector.leer(foto1, foto2)`), las dos caras en una sola foto, o un PDF. `exhaustivo: true` además lee el texto del frente. `l.crudo` es el JSON como Hash.

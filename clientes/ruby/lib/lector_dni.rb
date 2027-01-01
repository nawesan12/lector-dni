# frozen_string_literal: true

require "json"
require "net/http"
require "securerandom"
require "uri"

# Cliente de la API del lector de DNI argentino (sólo biblioteca estándar).
#
#   lector = LectorDni::Cliente.new("https://lector.ejemplo.com", token: ENV["LECTOR_DNI_TOKEN"])
#   l = lector.leer(frente: File.binread("frente.jpg"), dorso: File.binread("dorso.jpg"))
#   puts l.datos.numero if l.ok?
module LectorDni
  VERSION = "0.5.0"
  ORDEN = { "nula" => 0, "baja" => 1, "media" => 2, "alta" => 3 }.freeze

  # Error de la API. +codigo+ es estable (token_invalido, sin_fotos, foto_muy_pesada, ocupado…).
  class Error < StandardError
    attr_reader :estado, :codigo, :mensaje

    def initialize(estado, codigo, mensaje)
      super(estado.zero? ? mensaje : "#{estado} #{mensaje}")
      @estado = estado
      @codigo = codigo
      @mensaje = mensaje
    end
  end

  CAMPOS = %w[numero apellido nombres sexo nacimiento emision vencimiento tramite ejemplar nacionalidad cuil].freeze
  # Datos impresos. Fechas AAAA-MM-DD; lo que no se leyó, cadena vacía.
  Datos = Struct.new(*CAMPOS.map(&:to_sym)) do
    def self.desde(h)
      h ||= {}
      new(*CAMPOS.map { |c| h[c].to_s })
    end
  end
  Aviso = Struct.new(:codigo, :mensaje)

  # Respuesta de POST /v1/leer. +crudo+ es el JSON (Hash) tal cual vino.
  class Lectura
    attr_reader :confianza, :datos, :fuentes, :edad, :vencido, :formato, :verificaciones, :imagenes, :avisos, :ms,
                :crudo, :recortes, :comparacion

    def initialize(h)
      @crudo = h
      @ok = h["ok"] == true
      @confianza = h["confianza"] || "nula"
      @datos = Datos.desde(h["datos"])
      @fuentes = h["fuentes"] || {}
      @edad = h["edad"]
      @vencido = h["vencido"]
      @formato = h["formato"].to_s
      @verificaciones = h["verificaciones"] || {}
      @imagenes = h["imagenes"] || []
      @avisos = (h["avisos"] || []).map { |a| Aviso.new(a["codigo"], a["mensaje"]) }
      @ms = h["ms"].to_i
      @recortes = h["recortes"] # frente, dorso y cara como data URL JPEG (si se pidieron)
      # Con esperado: {"coincide" => bool, "campos" => {campo => "si" | "parcial" | "no" | "sin_leer"}}
      @comparacion = h["comparacion"]
    end

    def ok?
      @ok
    end

    # Si la lectura trae el aviso (p. ej. "fuentes_no_coinciden").
    def tiene?(codigo)
      @avisos.any? { |a| a.codigo == codigo }
    end

    # Los bytes JPEG de un recorte: "frente", "dorso" o "cara".
    def recorte(nombre)
      url = (@recortes || {})[nombre.to_s]
      url && url.split(",", 2)[1].unpack1("m")
    end

    def al_menos?(confianza)
      ORDEN.fetch(@confianza, 0) >= ORDEN.fetch(confianza.to_s)
    end
  end

  # Cliente de la API (la imagen Docker o `lector-dni servir`).
  class Cliente
    def initialize(url, token: nil, espera: 60)
      @url = URI(url.to_s.chomp("/"))
      @token = token.to_s.empty? ? nil : token
      @espera = espera
    end

    # Fotos (bytes) en cualquier orden, o frente:/dorso:. JPG, PNG, WebP, HEIC o PDF.
    # esperado: lo que declaró la persona ({numero:, apellido:, nombres:, sexo:, nacimiento:, cuil:}) para
    # compararlo con lo leído; la respuesta trae comparacion.
    def leer(*fotos, frente: nil, dorso: nil, exhaustivo: false, recortes: false, esperado: nil)
      partes = [["frente", frente], ["dorso", dorso]] + fotos.map { |f| ["fotos", f] }
      partes.reject! { |_, f| f.nil? }
      raise Error.new(0, "sin_fotos", "Mandá al menos una foto.") if partes.empty?

      limite = "lector-dni-#{SecureRandom.hex(12)}"
      cuerpo = +"".b
      partes.each_with_index do |(campo, datos), i|
        tipo, ext = tipo_de(datos)
        cuerpo << "--#{limite}\r\nContent-Disposition: form-data; name=\"#{campo}\"; filename=\"foto#{i}.#{ext}\"\r\n" \
                  "Content-Type: #{tipo}\r\n\r\n".b
        cuerpo << datos.b << "\r\n".b
      end
      if esperado
        cuerpo << "--#{limite}\r\nContent-Disposition: form-data; name=\"esperado\"\r\n" \
                  "Content-Type: application/json; charset=utf-8\r\n\r\n".b
        cuerpo << JSON.generate(esperado).b << "\r\n".b
      end
      cuerpo << "--#{limite}--\r\n".b

      q = [("exhaustivo=1" if exhaustivo), ("recortes=1" if recortes)].compact.join("&")
      uri = URI("#{@url}/v1/leer#{q.empty? ? '' : "?#{q}"}")
      pedido = Net::HTTP::Post.new(uri)
      pedido["Content-Type"] = "multipart/form-data; boundary=#{limite}"
      pedido["Accept"] = "application/json"
      pedido["Authorization"] = "Bearer #{@token}" if @token
      pedido.body = cuerpo
      res = Net::HTTP.start(uri.host, uri.port, use_ssl: uri.scheme == "https",
                                                open_timeout: 10, read_timeout: @espera) { |h| h.request(pedido) }
      cuerpo_res = begin
        JSON.parse(res.body.to_s)
      rescue JSON::ParserError
        {}
      end
      unless res.code.to_i == 200
        raise Error.new(res.code.to_i, cuerpo_res["codigo"].to_s,
                        cuerpo_res["mensaje"] || cuerpo_res["detail"] || "Error #{res.code}")
      end
      Lectura.new(cuerpo_res)
    end

    private

    def tipo_de(d)
      return ["application/pdf", "pdf"] if d.start_with?("%PDF".b)
      return ["image/png", "png"] if d.start_with?("\x89PNG".b)
      return ["image/heic", "heic"] if %w[heic heix mif1].include?(d.b[8, 4])
      return ["image/webp", "webp"] if d.start_with?("RIFF".b) && d.b[8, 4] == "WEBP"

      ["image/jpeg", "jpg"]
    end
  end
end

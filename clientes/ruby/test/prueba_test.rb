require "minitest/autorun"
require "socket"
require_relative "../lib/lector_dni"

# Servidor de una respuesta; deja el pedido crudo en la cola.
def falso(estado, cuerpo)
  srv = TCPServer.new("127.0.0.1", 0)
  cola = Queue.new
  Thread.new do
    s = srv.accept
    cab = +""
    cab << s.gets while cab !~ /\r\n\r\n\z/
    largo = cab[/content-length: (\d+)/i, 1].to_i
    cola << cab + s.read(largo)
    s.write "HTTP/1.1 #{estado} X\r\nContent-Type: application/json\r\nContent-Length: #{cuerpo.bytesize}\r\n" \
            "Connection: close\r\n\r\n#{cuerpo}"
    s.close
    srv.close
  end
  ["http://127.0.0.1:#{srv.addr[1]}/", cola]
end

class PruebaLector < Minitest::Test
  def test_lee
    url, cola = falso(200, '{"ok":true,"confianza":"alta","datos":{"numero":"30123456"},"edad":41,' \
                           '"avisos":[{"codigo":"reflejo","mensaje":"x"}],"recortes":{"cara":"data:image/jpeg;base64,/9j/"}}')
    l = LectorDni::Cliente.new(url, token: "secreto").leer("%PDF-1", frente: "\xFF\xD8".b, dorso: "x", exhaustivo: true, recortes: true)
    assert l.ok? && l.al_menos?(:media) && l.tiene?("reflejo") && !l.tiene?("dni_vencido")
    assert_equal ["30123456", "", 41], [l.datos.numero, l.datos.apellido, l.edad]
    p = cola.pop
    assert p.start_with?("POST /v1/leer?exhaustivo=1&recortes=1 ")
    assert_equal "\xFF\xD8\xFF".b, l.recorte(:cara)
    assert_nil l.recorte("dorso")
    assert_match(/Authorization: Bearer secreto/i, p)
    ['name="frente"', 'name="dorso"', 'name="fotos"', "application/pdf"].each { |x| assert_includes p, x }
  end

  def test_esperado_en_el_cuerpo
    url, cola = falso(200, '{"ok":true,"comparacion":{"coincide":true,"campos":{"numero":"si"}}}')
    l = LectorDni::Cliente.new(url).leer("x", esperado: { numero: "30123456", apellido: "Gómez" })
    assert l.comparacion["coincide"]
    p = cola.pop.force_encoding("UTF-8")
    assert p.start_with?("POST /v1/leer ")
    assert_includes p, "name=\"esperado\""
    assert_includes p, '{"numero":"30123456","apellido":"Gómez"}'
  end

  def test_error
    url, = falso(503, '{"codigo":"ocupado","mensaje":"Hay muchas lecturas en curso."}')
    e = assert_raises(LectorDni::Error) { LectorDni::Cliente.new(url).leer("x") }
    assert_equal [503, "ocupado"], [e.estado, e.codigo]
  end

  def test_sin_fotos
    e = assert_raises(LectorDni::Error) { LectorDni::Cliente.new("http://x").leer }
    assert_equal "sin_fotos", e.codigo
  end
end

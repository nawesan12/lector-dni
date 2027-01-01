<?php

declare(strict_types=1);

namespace LectorDni;

/**
 * Cliente de la API del lector de DNI (POST /v1/leer).
 *
 *   $lector = new \LectorDni\Cliente('https://lector.ejemplo.com', getenv('LECTOR_DNI_TOKEN'));
 *   $l = $lector->leer(['frente' => '/tmp/frente.jpg', 'dorso' => '/tmp/dorso.jpg']);
 *   if ($l['ok']) echo $l['datos']['numero'];
 *
 * La respuesta es un array con la forma de esquema/lectura.schema.json.
 */
final class Cliente
{
    private string $url;

    public function __construct(string $url, private ?string $token = null, private int $espera = 60)
    {
        $this->url = rtrim($url, '/');
    }

    /**
     * @param array<string|int, string> $fotos ['frente' => ruta, 'dorso' => ruta] o [ruta, ruta] (cualquier orden)
     * @param bool $recortes devolver también la tarjeta enderezada y la cara (JPEG en data URL)
     * @param array<string, string|int>|null $esperado lo que declaró la persona (numero, apellido, nombres,
     *        sexo, nacimiento, cuil) para compararlo con lo leído: la respuesta trae «comparacion»
     * @return array<string, mixed>
     */
    public function leer(array $fotos, bool $exhaustivo = false, bool $recortes = false, ?array $esperado = null): array
    {
        if ($fotos === []) {
            throw new \InvalidArgumentException('Mandá al menos una foto.');
        }
        $campos = [];
        $i = 0;
        foreach ($fotos as $clave => $ruta) {
            if (!is_readable($ruta)) {
                throw new \InvalidArgumentException("No se puede leer $ruta.");
            }
            $campo = is_string($clave) ? $clave : 'fotos';
            // Varios archivos con el mismo campo: el índice evita que curl los pise.
            $campos[$campo === 'fotos' ? 'fotos[' . $i++ . ']' : $campo] = new \CURLFile($ruta, 'image/jpeg', basename($ruta));
        }
        if ($esperado !== null) {
            $campos['esperado'] = json_encode($esperado, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
        }
        $q = http_build_query(array_filter(['exhaustivo' => $exhaustivo ? 1 : null, 'recortes' => $recortes ? 1 : null]));
        return $this->pedir('/v1/leer' . ($q !== '' ? '?' . $q : ''), $campos);
    }

    /** @return array<string, mixed> */
    public function salud(): array
    {
        return $this->pedir('/salud', null);
    }

    /** @return array<string, mixed> */
    private function pedir(string $ruta, ?array $campos): array
    {
        $ch = curl_init($this->url . $ruta);
        $cabeceras = $this->token ? ['Authorization: Bearer ' . $this->token] : [];
        curl_setopt_array($ch, [
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT => $this->espera,
            CURLOPT_HTTPHEADER => $cabeceras,
        ]);
        if ($campos !== null) {
            curl_setopt($ch, CURLOPT_POST, true);
            curl_setopt($ch, CURLOPT_POSTFIELDS, $campos);
        }
        $cuerpo = curl_exec($ch);
        if ($cuerpo === false) {
            $e = curl_error($ch);
            curl_close($ch);
            throw new ErrorLector("No se pudo hablar con el lector: $e", 0);
        }
        $estado = (int) curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
        curl_close($ch);
        $json = json_decode((string) $cuerpo, true);
        if ($estado !== 200) {
            $mensaje = is_array($json) ? (string) ($json['mensaje'] ?? $json['detail'] ?? '') : '';
            throw new ErrorLector($mensaje !== '' ? $mensaje : "El lector respondió $estado.", $estado,
                is_array($json) ? (string) ($json['codigo'] ?? '') : '');
        }
        if (!is_array($json)) {
            throw new ErrorLector('El lector no devolvió JSON.', $estado);
        }
        return $json;
    }
}

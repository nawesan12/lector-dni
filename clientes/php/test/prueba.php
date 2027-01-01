<?php
// Prueba contra un servidor de mentira (php -S). Uso: php test/prueba.php
declare(strict_types=1);
require __DIR__ . '/../src/ErrorLector.php';
require __DIR__ . '/../src/Cliente.php';

$doc = sys_get_temp_dir() . '/lector-dni-prueba';
@mkdir($doc);
file_put_contents("$doc/index.php", <<<'PHP'
<?php
header('Content-Type: application/json');
if (($_SERVER['HTTP_AUTHORIZATION'] ?? '') !== 'Bearer secreto') { http_response_code(401); echo '{"codigo":"token_invalido","mensaje":"Falta el token o no es válido."}'; return; }
echo json_encode(['ok' => isset($_FILES['frente'], $_FILES['dorso']), 'confianza' => 'alta', 'datos' => ['numero' => '30123456'], 'q' => $_SERVER['QUERY_STRING'] ?? '', 'esperado' => json_decode($_POST['esperado'] ?? 'null', true)]);
PHP);
$srv = proc_open(['php', '-S', '127.0.0.1:8765', "$doc/index.php"], [1 => ['file', '/dev/null', 'w'], 2 => ['file', '/dev/null', 'w']], $p);
usleep(400000);
$foto = tempnam(sys_get_temp_dir(), 'f');
file_put_contents($foto, "\xFF\xD8\xFF");
$falla = 0;
try {
    $l = (new LectorDni\Cliente('http://127.0.0.1:8765/', 'secreto'))->leer(['frente' => $foto, 'dorso' => $foto], true);
    if (!$l['ok'] || $l['datos']['numero'] !== '30123456' || $l['q'] !== 'exhaustivo=1') { echo "FALLA lectura\n"; $falla = 1; }
    $l = (new LectorDni\Cliente('http://127.0.0.1:8765', 'secreto'))->leer(['frente' => $foto, 'dorso' => $foto], esperado: ['numero' => '30123456', 'apellido' => 'Gómez']);
    if ($l['esperado'] !== ['numero' => '30123456', 'apellido' => 'Gómez'] || $l['q'] !== '') { echo "FALLA esperado\n"; $falla = 1; }
    try {
        (new LectorDni\Cliente('http://127.0.0.1:8765', 'otro'))->leer([$foto]);
        echo "FALLA sin error\n"; $falla = 1;
    } catch (LectorDni\ErrorLector $e) {
        if ($e->estado !== 401 || $e->codigo !== 'token_invalido') { echo "FALLA estado\n"; $falla = 1; }
    }
} finally {
    proc_terminate($srv);
}
echo $falla ? "falló\n" : "ok\n";
exit($falla);

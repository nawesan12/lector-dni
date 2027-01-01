/**
 * Sin servidor: corre la CLI `lector-dni` instalada en la máquina (pip install lector-dni). Sólo Node.
 *
 *   import { leerLocal } from 'lector-dni/local';
 *   const r = await leerLocal(['frente.jpg', 'dorso.jpg']);
 */
import { execFile } from 'node:child_process';

export function leerLocal(rutas, { binario = 'lector-dni', exhaustivo = false, esperado, espera = 60_000 } = {}) {
	const args = [...rutas, ...(exhaustivo ? ['--exhaustivo'] : []), ...(esperado ? ['--esperado', JSON.stringify(esperado)] : [])];
	return new Promise((resolver, rechazar) => {
		execFile(binario, args, { timeout: espera, maxBuffer: 4 << 20 }, (err, stdout, stderr) => {
			// Sale con 1 cuando la lectura no es confiable (o no coincide con lo esperado): igual hay JSON.
			if (err && err.code !== 1) return rechazar(new Error(stderr.trim() || err.message));
			try {
				resolver(JSON.parse(stdout));
			} catch {
				rechazar(new Error('La CLI no devolvió JSON: ' + stdout.slice(0, 200)));
			}
		});
	});
}

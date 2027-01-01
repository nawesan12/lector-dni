import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { crearLector, ErrorLector } from '../src/index.js';

const LECTURA = { ok: true, confianza: 'alta', datos: { numero: '30123456', nacimiento: '1985-05-12' } };

function servidor(manejar) {
	return new Promise((res) => {
		const s = createServer(manejar).listen(0, '127.0.0.1', () => res(s));
	});
}

test('manda las fotos en multipart con el token', async () => {
	let visto;
	const s = await servidor((req, res) => {
		let cuerpo = '';
		req.on('data', (c) => (cuerpo += c));
		req.on('end', () => {
			visto = { url: req.url, auth: req.headers.authorization, tipo: req.headers['content-type'], cuerpo };
			res.setHeader('content-type', 'application/json');
			res.end(JSON.stringify(LECTURA));
		});
	});
	const { port } = s.address();
	const lector = crearLector({ url: `http://127.0.0.1:${port}/`, token: 'secreto' });
	const r = await lector.leer({ frente: new Uint8Array([1, 2, 3]), dorso: Buffer.from('x') }, { exhaustivo: true });
	s.close();
	assert.equal(r.datos.numero, '30123456');
	assert.equal(visto.url, '/v1/leer?exhaustivo=1');
	assert.equal(visto.auth, 'Bearer secreto');
	assert.match(visto.tipo, /multipart\/form-data/);
	assert.match(visto.cuerpo, /name="frente"/);
	assert.match(visto.cuerpo, /name="dorso"/);
});

test('un error de la API es ErrorLector con el estado', async () => {
	const s = await servidor((req, res) => {
		res.statusCode = 401;
		res.end(JSON.stringify({ codigo: 'token_invalido', mensaje: 'Falta el token o no es válido.' }));
	});
	const lector = crearLector({ url: `http://127.0.0.1:${s.address().port}` });
	await assert.rejects(lector.leer([new Uint8Array([1])]), (e) => e instanceof ErrorLector && e.estado === 401 && e.codigo === 'token_invalido');
	s.close();
});

test('sin fotos no llama', async () => {
	const lector = crearLector({ url: 'http://x', fetch: () => assert.fail('no debería llamar') });
	await assert.rejects(lector.leer({}), TypeError);
});

test('esperado va en el cuerpo como JSON, nunca en la URL', async () => {
	let visto;
	const s = await servidor((req, res) => {
		let cuerpo = '';
		req.on('data', (c) => (cuerpo += c));
		req.on('end', () => {
			visto = { url: req.url, cuerpo };
			res.end(JSON.stringify({ ...LECTURA, comparacion: { coincide: true, campos: { numero: 'si' } } }));
		});
	});
	const lector = crearLector({ url: `http://127.0.0.1:${s.address().port}` });
	const r = await lector.leer([new Uint8Array([1])], { esperado: { numero: '30123456', apellido: 'Gómez' } });
	s.close();
	assert.equal(r.comparacion.coincide, true);
	assert.equal(visto.url, '/v1/leer');
	assert.match(visto.cuerpo, /name="esperado"\r\n\r\n\{"numero":"30123456","apellido":"Gómez"\}/);
});

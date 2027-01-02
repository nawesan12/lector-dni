import { test } from 'node:test';
import assert from 'node:assert/strict';
import { analizar, marco, PROPORCION } from '../src/camara.js';

const W = 320;
const H = 202;

/** Un «documento» de líneas de texto: bloques oscuros sobre fondo claro; `suave` lo desenfoca. */
function cuadro({ fondo = 200, tinta = 40, suave = 0, quemado = 0, desplazar = 0 } = {}) {
	let g = new Float32Array(W * H).fill(fondo);
	for (let y = 20; y < H - 20; y += 14)
		for (let x = 20; x < W - 20; x++) if ((((x + desplazar) >> 2) * 7 + y) % 5 < 3) for (let k = 0; k < 6; k++) g[(y + k) * W + x] = tinta;
	for (let p = 0; p < suave; p++) {
		const h = new Float32Array(g);
		for (let y = 1; y < H - 1; y++)
			for (let x = 1; x < W - 1; x++) {
				const i = y * W + x;
				h[i] = (g[i] * 4 + g[i - 1] + g[i + 1] + g[i - W] + g[i + W]) / 8;
			}
		g = h;
	}
	for (let i = 0; i < W * H * quemado; i++) g[i] = 255;
	const data = new Uint8ClampedArray(W * H * 4);
	for (let i = 0; i < W * H; i++) data.set([g[i], g[i], g[i], 255], i * 4);
	return { data, width: W, height: H };
}

test('un documento nítido y quieto está listo', () => {
	const a = analizar(cuadro());
	assert.equal(a.codigo, 'moviendo'); // sin cuadro anterior todavía no sabe si está quieto
	const b = analizar(cuadro(), a.gris);
	assert.equal(b.codigo, 'ok');
	assert.ok(b.nitidez > 1000);
});

test('se mueve entre cuadros', () => {
	const a = analizar(cuadro());
	assert.equal(analizar(cuadro({ desplazar: 9 }), a.gris).codigo, 'moviendo');
});

test('desenfocado, liso, oscuro y con reflejo', () => {
	assert.equal(analizar(cuadro({ suave: 12 }), analizar(cuadro({ suave: 12 })).gris).codigo, 'movida');
	assert.equal(analizar(cuadro({ tinta: 200 })).codigo, 'sin_documento');
	assert.equal(analizar(cuadro({ fondo: 40, tinta: 10 })).codigo, 'oscuro');
	assert.equal(analizar(cuadro({ quemado: 0.08 })).codigo, 'reflejo');
});

test('el marco respeta la proporción del DNI', () => {
	for (const [w, h] of [[390, 520], [1280, 720], [300, 100]]) {
		const m = marco(w, h);
		assert.ok(Math.abs(m.w / m.h - PROPORCION) < 1e-9);
		assert.ok(m.x >= 0 && m.y >= 0 && m.w <= w && m.h <= h);
	}
});

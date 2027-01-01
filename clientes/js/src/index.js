/**
 * Cliente de la API del lector de DNI (POST /v1/leer). Funciona en el navegador, Node 18+, Bun y Deno.
 *
 *   import { crearLector } from 'lector-dni';
 *   const lector = crearLector({ url: 'https://lector.ejemplo.com', token: process.env.LECTOR_DNI_TOKEN });
 *   const r = await lector.leer({ frente: archivoFrente, dorso: archivoDorso });
 *   if (r.ok) console.log(r.datos.numero, r.datos.nacimiento);
 */

export class ErrorLector extends Error {
	/** @param {string} mensaje @param {number} estado @param {string} [codigo] */
	constructor(mensaje, estado, codigo = '') {
		super(mensaje);
		this.name = 'ErrorLector';
		this.estado = estado;
		/** Código estable del error (p. ej. «token_invalido»). */
		this.codigo = codigo;
	}
}

function aBlob(foto) {
	if (typeof Blob !== 'undefined' && foto instanceof Blob) return foto;
	if (foto instanceof ArrayBuffer || ArrayBuffer.isView(foto)) return new Blob([foto]);
	throw new TypeError('Cada foto tiene que ser un Blob/File, un ArrayBuffer, un Uint8Array o un Buffer.');
}

/**
 * @param {{ url: string, token?: string, fetch?: typeof fetch, espera?: number }} opciones
 */
export function crearLector({ url, token, fetch: f = globalThis.fetch, espera = 60_000 }) {
	if (!url) throw new TypeError('Falta la url del lector.');
	const base = url.replace(/\/+$/, '');
	return {
		/**
		 * @param {Record<string, any> | any[]} fotos  { frente, dorso } o una lista en cualquier orden
		 * @param {{ exhaustivo?: boolean, recortes?: boolean, esperado?: Record<string, string | number>, signal?: AbortSignal }} [opc]
		 *   recortes: la tarjeta enderezada y la cara; esperado: lo que declaró la persona, para compararlo
		 */
		async leer(fotos, opc = {}) {
			const form = new FormData();
			const lista = Array.isArray(fotos)
				? fotos.map((x) => ['fotos', x])
				: Object.entries(fotos).filter(([, v]) => v != null);
			if (!lista.length) throw new TypeError('Mandá al menos una foto.');
			lista.forEach(([campo, foto], i) => form.append(campo, aBlob(foto), `foto${i}.jpg`));
			if (opc.esperado) form.append('esperado', JSON.stringify(opc.esperado));
			const signal = opc.signal ?? (AbortSignal.timeout ? AbortSignal.timeout(espera) : undefined);
			const q = new URLSearchParams();
			if (opc.exhaustivo) q.set('exhaustivo', '1');
			if (opc.recortes) q.set('recortes', '1');
			const qs = q.toString();
			const r = await f(`${base}/v1/leer${qs ? '?' + qs : ''}`, {
				method: 'POST',
				body: form,
				headers: token ? { Authorization: `Bearer ${token}` } : {},
				signal
			});
			const cuerpo = await r.json().catch(() => ({}));
			if (!r.ok)
				throw new ErrorLector(cuerpo.mensaje ?? cuerpo.detail ?? `El lector respondió ${r.status}.`, r.status, cuerpo.codigo ?? '');
			return cuerpo;
		},
		async salud() {
			const r = await f(`${base}/salud`);
			return r.json();
		}
	};
}

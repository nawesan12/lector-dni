/**
 * <lector-dni-camara>: saca la foto del DNI con la cámara del celular o la compu, guiando a la persona.
 *
 *   import 'lector-dni/camara';
 *   <lector-dni-camara lado="frente"></lector-dni-camara>
 *   el.addEventListener('captura', (e) => lector.leer({ frente: e.detail.archivo }));
 *
 * Muestra un marco con la forma del DNI y revisa cada cuadro en el navegador: si falta el documento,
 * si está movido, si hay reflejo o poca luz. Cuando todo está bien y la imagen se queda quieta, saca
 * la foto sola (o con el botón). La foto sale recortada al marco, con un margen para los bordes.
 * Nada sale del navegador: el componente sólo entrega la foto.
 *
 * Atributos: lado ("frente" | "dorso"), automatico ("no" para sacar sólo con el botón),
 * umbral-nitidez (por defecto 250). Eventos: captura {blob, archivo, ancho, alto}, estado {codigo,
 * mensaje}, error {codigo: inseguro | sin_camara | sin_permiso | camara, mensaje}.
 * Métodos: iniciar(), detener(), capturar(), otra(). Propiedades: flujo (un MediaStream propio), textos.
 */

/** Proporción del DNI tarjeta (ID-1: 85,60 × 53,98 mm). */
export const PROPORCION = 85.6 / 53.98;

export const UMBRALES = {
	nitidez: 250, // varianza del laplaciano a 320 px de ancho
	contraste: 18, // desvío del gris: menos es una superficie lisa, sin documento
	reflejo: 0.02, // fracción de píxeles casi blancos
	oscuro: 55, // brillo medio
	quieto: 5 // diferencia media contra el cuadro anterior
};

export const TEXTOS = {
	frente: 'Frente del DNI',
	dorso: 'Dorso del DNI',
	iniciando: 'Abriendo la cámara…',
	sin_documento: 'Poné el DNI dentro del marco',
	oscuro: 'Falta luz: acercate a una ventana o prendé una luz',
	reflejo: 'Hay un reflejo: inclinalo un poco',
	movida: 'Enfocá: acercalo o alejalo un poco',
	moviendo: 'Quedate quieto…',
	listo: '¡Listo!',
	capturar: 'Sacar la foto',
	otra: 'Sacar otra',
	usar: 'Usar esta foto',
	archivo: 'Elegir una foto',
	inseguro: 'La cámara sólo funciona en https. Elegí una foto del DNI.',
	sin_camara: 'No encontramos una cámara. Elegí una foto del DNI.',
	sin_permiso: 'Sin permiso para usar la cámara. Podés darlo en el navegador o elegir una foto.',
	camara: 'No se pudo abrir la cámara. Elegí una foto del DNI.'
};

const ANCHO_MUESTRA = 320;

/**
 * Revisa un cuadro (ImageData o {data, width, height} RGBA) ya recortado al marco. `anterior`: el gris
 * del cuadro anterior (lo devuelve esta misma función) para saber si la imagen está quieta.
 * Devuelve {codigo, nitidez, contraste, reflejo, brillo, movimiento, gris}. codigo: ok | sin_documento
 * | oscuro | reflejo | movida | moviendo.
 */
export function analizar(cuadro, anterior = null, umbrales = UMBRALES) {
	const u = { ...UMBRALES, ...umbrales };
	const { data, width: w, height: h } = cuadro;
	const n = w * h;
	const gris = new Uint8ClampedArray(n);
	let suma = 0;
	let suma2 = 0;
	let quemados = 0;
	for (let i = 0, j = 0; i < n; i++, j += 4) {
		const g = (data[j] * 299 + data[j + 1] * 587 + data[j + 2] * 114) / 1000;
		gris[i] = g;
		suma += g;
		suma2 += g * g;
		if (g > 245) quemados++;
	}
	const brillo = suma / n;
	const contraste = Math.sqrt(Math.max(0, suma2 / n - brillo * brillo));
	let ls = 0;
	let ls2 = 0;
	let m = 0;
	for (let y = 1; y < h - 1; y++) {
		for (let x = 1; x < w - 1; x++) {
			const i = y * w + x;
			const l = 4 * gris[i] - gris[i - 1] - gris[i + 1] - gris[i - w] - gris[i + w];
			ls += l;
			ls2 += l * l;
			m++;
		}
	}
	const media = m ? ls / m : 0;
	const nitidez = m ? ls2 / m - media * media : 0;
	const reflejo = quemados / n;
	let movimiento = Infinity;
	if (anterior && anterior.length === n) {
		let d = 0;
		for (let i = 0; i < n; i += 3) d += Math.abs(gris[i] - anterior[i]);
		movimiento = d / Math.ceil(n / 3);
	}
	let codigo = 'ok';
	if (brillo < u.oscuro) codigo = 'oscuro';
	else if (contraste < u.contraste) codigo = 'sin_documento';
	else if (reflejo > u.reflejo) codigo = 'reflejo';
	else if (nitidez < u.nitidez) codigo = 'movida';
	else if (movimiento > u.quieto) codigo = 'moviendo';
	return { codigo, nitidez, contraste, reflejo, brillo, movimiento, gris };
}

/** El marco del DNI dentro de un cuadro de `ancho` × `alto`: {x, y, w, h}. */
export function marco(ancho, alto, ocupa = 0.86) {
	let w = ancho * ocupa;
	let h = w / PROPORCION;
	if (h > alto * ocupa) {
		h = alto * ocupa;
		w = h * PROPORCION;
	}
	return { x: (ancho - w) / 2, y: (alto - h) / 2, w, h };
}

/**
 * Revisa una foto ya sacada (un File de un <input type=file>, por ejemplo) con los mismos criterios,
 * sobre la imagen entera. Sólo en el navegador. Devuelve lo mismo que `analizar`, sin `gris`.
 */
export async function revisarFoto(blob, umbrales = UMBRALES) {
	const bmp = await createImageBitmap(blob);
	const alto = Math.round((ANCHO_MUESTRA * bmp.height) / bmp.width);
	const c = new OffscreenCanvas(ANCHO_MUESTRA, alto);
	const ctx = c.getContext('2d', { willReadFrequently: true });
	ctx.drawImage(bmp, 0, 0, ANCHO_MUESTRA, alto);
	bmp.close?.();
	const { gris, ...r } = analizar(ctx.getImageData(0, 0, ANCHO_MUESTRA, alto), null, { ...umbrales, quieto: Infinity });
	return { ...r, codigo: r.codigo === 'moviendo' ? 'ok' : r.codigo };
}

const CSS = `
:host { display: block; position: relative; aspect-ratio: 3 / 4; max-height: 100%; background: #0B1D36;
  color: #fff; border-radius: 18px; overflow: hidden; font: 500 15px/1.35 system-ui, -apple-system, "Segoe UI", sans-serif;
  --lector-acento: #74ACDF; --lector-ok: #F6B40E; -webkit-tap-highlight-color: transparent; }
video, .foto { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.foto { display: none; background: #0B1D36; object-fit: contain; }
.mascara { position: absolute; inset: 0; pointer-events: none; }
.ventana { position: absolute; border-radius: 4.5% / 7%; box-shadow: 0 0 0 200vmax rgb(11 29 54 / .62);
  transition: box-shadow .3s; }
.esq { position: absolute; width: 14%; aspect-ratio: 1; border: 3px solid var(--lector-acento);
  transition: border-color .25s, transform .25s; filter: drop-shadow(0 0 6px rgb(0 0 0 / .35)); }
.esq.a { top: -3px; left: -3px; border-right: 0; border-bottom: 0; border-top-left-radius: 14px; }
.esq.b { top: -3px; right: -3px; border-left: 0; border-bottom: 0; border-top-right-radius: 14px; }
.esq.c { bottom: -3px; left: -3px; border-right: 0; border-top: 0; border-bottom-left-radius: 14px; }
.esq.d { bottom: -3px; right: -3px; border-left: 0; border-top: 0; border-bottom-right-radius: 14px; }
:host([data-codigo="ok"]) .esq, :host([data-codigo="moviendo"]) .esq { border-color: var(--lector-ok); }
:host([data-codigo="ok"]) .esq.a { transform: translate(4px, 4px); }
:host([data-codigo="ok"]) .esq.b { transform: translate(-4px, 4px); }
:host([data-codigo="ok"]) .esq.c { transform: translate(4px, -4px); }
:host([data-codigo="ok"]) .esq.d { transform: translate(-4px, -4px); }
.lado { position: absolute; top: 14px; left: 0; right: 0; text-align: center; font-weight: 700; letter-spacing: .02em;
  text-shadow: 0 1px 8px rgb(0 0 0 / .5); }
.aviso { position: absolute; left: 50%; bottom: 62%; transform: translateX(-50%); width: max-content; max-width: calc(100% - 28px);
  padding: 9px 16px; border-radius: 999px; background: rgb(11 29 54 / .82); backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px); text-align: center; text-wrap: balance; transition: background .25s, color .25s; }
:host([data-codigo="ok"]) .aviso { background: var(--lector-ok); color: #0B1D36; }
.acciones { position: absolute; left: 0; right: 0; bottom: 22px; display: flex; justify-content: center; gap: 14px; }
button, label.archivo { font: inherit; font-weight: 700; border: 0; cursor: pointer; color: #0B1D36; background: #fff;
  border-radius: 999px; padding: 12px 20px; min-height: 48px; display: inline-flex; align-items: center; gap: 8px; }
button:focus-visible, label.archivo:focus-within { outline: 3px solid var(--lector-acento); outline-offset: 3px; }
.disparo { width: 68px; height: 68px; padding: 0; border-radius: 50%; background: transparent; position: relative; }
.disparo svg { position: absolute; inset: 0; width: 100%; height: 100%; transform: rotate(-90deg); }
.disparo .aro { fill: none; stroke: #fff; stroke-width: 4; }
.disparo .avance { fill: none; stroke: var(--lector-ok); stroke-width: 4; stroke-linecap: round;
  stroke-dasharray: 188.5; stroke-dashoffset: 188.5; }
.disparo .centro { fill: #fff; transition: r .15s; }
.disparo:active .centro { r: 22; }
.secundario { background: rgb(255 255 255 / .14); color: #fff; }
label.archivo input { position: absolute; width: 1px; height: 1px; opacity: 0; }
.destello { position: absolute; inset: 0; background: #fff; opacity: 0; pointer-events: none; }
.destello.si { animation: destello .35s ease-out; }
@keyframes destello { from { opacity: .85; } to { opacity: 0; } }
button, label.archivo { white-space: nowrap; }
:host([data-falla]) video, :host([data-falla]) .mascara { display: none; }
:host([data-falla]) .aviso { bottom: auto !important; top: 46%; transform: translate(-50%, -50%); background: none;
  font-size: 16px; max-width: min(30ch, calc(100% - 40px)); }
[hidden] { display: none !important; }
@media (prefers-reduced-motion: reduce) { .esq, .aviso { transition: none; } .destello.si { animation: none; } }
`;

const Base = globalThis.HTMLElement ?? class {};

export class LectorDniCamara extends Base {
	static get observedAttributes() {
		return ['lado'];
	}

	constructor() {
		super();
		this.textos = { ...TEXTOS };
		this.flujo = null;
		this._propio = false;
		this._anterior = null;
		this._desde = 0;
		this._foto = null;
		const r = this.attachShadow({ mode: 'open' });
		r.innerHTML = `<style>${CSS}</style>
<video playsinline muted autoplay></video>
<img class="foto" alt="">
<div class="mascara"><div class="ventana"><i class="esq a"></i><i class="esq b"></i><i class="esq c"></i><i class="esq d"></i></div></div>
<div class="lado"></div>
<div class="aviso" role="status" aria-live="polite"></div>
<div class="acciones">
  <button class="disparo" type="button"><svg viewBox="0 0 68 68" aria-hidden="true"><circle class="aro" cx="34" cy="34" r="30"/><circle class="avance" cx="34" cy="34" r="30"/><circle class="centro" cx="34" cy="34" r="25"/></svg></button>
  <button class="secundario otra" type="button" hidden></button>
  <button class="usar" type="button" hidden></button>
  <label class="archivo" hidden><span></span><input type="file" accept="image/*,application/pdf" capture="environment"></label>
</div>
<div class="destello"></div>`;
		this._$ = (s) => r.querySelector(s);
		this._$('.disparo').addEventListener('click', () => this.capturar());
		this._$('.otra').addEventListener('click', () => this.otra());
		this._$('.usar').addEventListener('click', () => this._entregar());
		this._$('input').addEventListener('change', (e) => {
			const f = e.target.files?.[0];
			if (f) this._emitir(f, 0, 0);
			e.target.value = '';
		});
		this._redibujar = () => this._ubicarVentana();
	}

	connectedCallback() {
		this._textos();
		globalThis.addEventListener?.('resize', this._redibujar);
		this.iniciar();
	}

	disconnectedCallback() {
		globalThis.removeEventListener?.('resize', this._redibujar);
		this.detener();
	}

	attributeChangedCallback() {
		this._textos();
	}

	get lado() {
		return this.getAttribute('lado') === 'dorso' ? 'dorso' : 'frente';
	}

	async iniciar() {
		this.detener();
		this._limpiar();
		delete this.dataset.falla;
		this._estado('iniciando');
		const video = this._$('video');
		try {
			if (!this.flujo) {
				if (!globalThis.isSecureContext) return this._falla('inseguro');
				if (!navigator.mediaDevices?.getUserMedia) return this._falla('sin_camara');
				this.flujo = await navigator.mediaDevices.getUserMedia({
					audio: false,
					video: { facingMode: { ideal: 'environment' }, width: { ideal: 3840 }, height: { ideal: 2160 } }
				});
				this._propio = true;
			}
			video.srcObject = this.flujo;
			await video.play().catch(() => {});
			if (!video.videoWidth) await new Promise((r) => video.addEventListener('loadedmetadata', r, { once: true }));
			this._ubicarVentana();
			this._$('.disparo').hidden = false;
			this._$('.archivo').hidden = true;
			this._bucle();
		} catch (e) {
			const n = e?.name;
			this._falla(n === 'NotAllowedError' || n === 'SecurityError' ? 'sin_permiso' : n === 'NotFoundError' || n === 'OverconstrainedError' ? 'sin_camara' : 'camara');
		}
	}

	detener() {
		this._parar();
		if (this._propio && this.flujo) this.flujo.getTracks().forEach((t) => t.stop());
		if (this._propio) this.flujo = null;
		this._propio = false;
		this._anterior = null;
		this._desde = 0;
	}

	/** Saca la foto ahora, aunque el análisis no diga que está lista. */
	async capturar() {
		const video = this._$('video');
		if (!video.videoWidth) return;
		const vw = video.videoWidth;
		const vh = video.videoHeight;
		const m = this._marcoEnVideo();
		const margen = 0.06;
		const x = Math.max(0, m.x - m.w * margen);
		const y = Math.max(0, m.y - m.h * margen);
		const w = Math.min(vw - x, m.w * (1 + 2 * margen));
		const h = Math.min(vh - y, m.h * (1 + 2 * margen));
		const c = document.createElement('canvas');
		c.width = Math.round(w);
		c.height = Math.round(h);
		c.getContext('2d').drawImage(video, x, y, w, h, 0, 0, c.width, c.height);
		const blob = await new Promise((r) => c.toBlob(r, 'image/jpeg', 0.92));
		if (!blob) return;
		this._parar();
		const d = this._$('.destello');
		d.classList.remove('si');
		void d.offsetWidth;
		d.classList.add('si');
		this._foto = { blob, ancho: c.width, alto: c.height };
		const img = this._$('.foto');
		if (img.src) URL.revokeObjectURL(img.src);
		img.src = URL.createObjectURL(blob);
		img.style.display = 'block';
		this._$('.mascara').hidden = true;
		this._$('.disparo').hidden = true;
		this._$('.otra').hidden = false;
		this._$('.usar').hidden = false;
		this._estado('listo');
		this._$('.usar').focus();
	}

	_parar() {
		clearTimeout(this._t);
		cancelAnimationFrame(this._raf);
	}

	/** Descarta la foto sacada y vuelve a la cámara. */
	otra() {
		this._parar();
		this._limpiar();
		this._bucle();
	}

	_limpiar() {
		this._foto = null;
		this._$('.foto').style.display = 'none';
		this._$('.mascara').hidden = false;
		this._$('.disparo').hidden = false;
		this._$('.otra').hidden = true;
		this._$('.usar').hidden = true;
		this._$('.archivo').hidden = true;
		this._anterior = null;
		this._desde = 0;
		this._avance(0);
	}

	_entregar() {
		if (!this._foto) return;
		const { blob, ancho, alto } = this._foto;
		this._emitir(blob, ancho, alto);
	}

	_emitir(blob, ancho, alto) {
		const nombre = `dni-${this.lado}.${blob.type === 'application/pdf' ? 'pdf' : 'jpg'}`;
		const archivo = typeof File === 'function' && !(blob instanceof File) ? new File([blob], nombre, { type: blob.type }) : blob;
		this.dispatchEvent(new CustomEvent('captura', { detail: { blob, archivo, ancho, alto, lado: this.lado }, bubbles: true, composed: true }));
	}

	_bucle() {
		const video = this._$('video');
		const muestra = document.createElement('canvas');
		const ctx = muestra.getContext('2d', { willReadFrequently: true });
		const paso = () => {
			if (!video.videoWidth || this._foto) return;
			const m = this._marcoEnVideo();
			muestra.width = ANCHO_MUESTRA;
			muestra.height = Math.round(ANCHO_MUESTRA / PROPORCION);
			ctx.drawImage(video, m.x, m.y, m.w, m.h, 0, 0, muestra.width, muestra.height);
			const umbral = Number(this.getAttribute('umbral-nitidez')) || UMBRALES.nitidez;
			const r = analizar(ctx.getImageData(0, 0, muestra.width, muestra.height), this._anterior, { nitidez: umbral });
			this._anterior = r.gris;
			if (r.codigo === 'ok') {
				const ahora = performance.now();
				this._desde ||= ahora;
				const f = Math.min(1, (ahora - this._desde) / 700);
				this._avance(f);
				this._estado('ok');
				if (f >= 1 && this.getAttribute('automatico') !== 'no') return void this.capturar();
			} else {
				this._desde = 0;
				this._avance(0);
				this._estado(r.codigo);
			}
			this._t = setTimeout(() => (this._raf = requestAnimationFrame(paso)), 140);
		};
		paso();
	}

	_avance(f) {
		this._$('.avance').style.strokeDashoffset = String(188.5 * (1 - f));
	}

	/** El marco, en píxeles del video (que se muestra con object-fit: cover). */
	_marcoEnVideo() {
		const video = this._$('video');
		const vw = video.videoWidth;
		const vh = video.videoHeight;
		const cw = this.clientWidth || vw;
		const ch = this.clientHeight || vh;
		const escala = Math.max(cw / vw, ch / vh);
		const ox = (vw * escala - cw) / 2;
		const oy = (vh * escala - ch) / 2;
		const m = marco(cw, ch);
		return { x: (m.x + ox) / escala, y: (m.y + oy) / escala, w: m.w / escala, h: m.h / escala };
	}

	_ubicarVentana() {
		const m = marco(this.clientWidth, this.clientHeight);
		Object.assign(this._$('.ventana').style, { left: `${m.x}px`, top: `${m.y}px`, width: `${m.w}px`, height: `${m.h}px` });
		if (this.clientHeight) this._$('.aviso').style.bottom = `${this.clientHeight - m.y + 14}px`;
	}

	_textos() {
		if (!this._$) return;
		const t = this.textos;
		this._$('.lado').textContent = t[this.lado];
		this._$('.disparo').setAttribute('aria-label', t.capturar);
		this._$('.otra').textContent = t.otra;
		this._$('.usar').textContent = t.usar;
		this._$('.archivo span').textContent = t.archivo;
	}

	_estado(codigo) {
		if (this.dataset.codigo === codigo) return;
		this.dataset.codigo = codigo;
		const mensaje = this.textos[codigo] ?? this.textos.listo;
		this._$('.aviso').textContent = codigo === 'ok' ? this.textos.moviendo : mensaje;
		this.dispatchEvent(new CustomEvent('estado', { detail: { codigo, mensaje } }));
	}

	_falla(codigo) {
		this.detener();
		this._limpiar();
		this.dataset.codigo = codigo;
		this.dataset.falla = '';
		this._$('.aviso').textContent = this.textos[codigo];
		this._$('.disparo').hidden = true;
		this._$('.archivo').hidden = false;
		this.dispatchEvent(new CustomEvent('error', { detail: { codigo, mensaje: this.textos[codigo] } }));
	}
}

if (globalThis.customElements && !customElements.get('lector-dni-camara')) {
	customElements.define('lector-dni-camara', LectorDniCamara);
}

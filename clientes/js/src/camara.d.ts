/** Proporción del DNI tarjeta (85,60 × 53,98 mm). */
export const PROPORCION: number;

export interface Umbrales {
	/** Varianza del laplaciano a 320 px de ancho. Por defecto 250. */
	nitidez: number;
	/** Desvío del gris; menos es una superficie lisa, sin documento. Por defecto 18. */
	contraste: number;
	/** Fracción de píxeles casi blancos. Por defecto 0,02. */
	reflejo: number;
	/** Brillo medio mínimo. Por defecto 55. */
	oscuro: number;
	/** Diferencia media contra el cuadro anterior. Por defecto 5. */
	quieto: number;
}
export const UMBRALES: Umbrales;

export type CodigoCuadro = 'ok' | 'sin_documento' | 'oscuro' | 'reflejo' | 'movida' | 'moviendo';

export interface Analisis {
	codigo: CodigoCuadro;
	nitidez: number;
	contraste: number;
	reflejo: number;
	brillo: number;
	movimiento: number;
}

export type Textos = Record<
	'frente' | 'dorso' | 'iniciando' | 'sin_documento' | 'oscuro' | 'reflejo' | 'movida' | 'moviendo' | 'listo' |
	'capturar' | 'otra' | 'usar' | 'archivo' | 'inseguro' | 'sin_camara' | 'sin_permiso' | 'camara',
	string
>;
export const TEXTOS: Textos;

/** Revisa un cuadro RGBA ya recortado al marco. `anterior` es el `gris` del cuadro anterior. */
export function analizar(
	cuadro: { data: ArrayLike<number>; width: number; height: number },
	anterior?: Uint8ClampedArray | null,
	umbrales?: Partial<Umbrales>
): Analisis & { gris: Uint8ClampedArray };

/** El marco del DNI dentro de un cuadro de ancho × alto. */
export function marco(ancho: number, alto: number, ocupa?: number): { x: number; y: number; w: number; h: number };

/** Revisa una foto ya sacada (por ejemplo, de un input de archivo). Sólo en el navegador. */
export function revisarFoto(foto: Blob, umbrales?: Partial<Umbrales>): Promise<Analisis>;

export interface DetalleCaptura {
	blob: Blob;
	/** El mismo blob como File («dni-frente.jpg»), listo para `lector.leer`. */
	archivo: File | Blob;
	ancho: number;
	alto: number;
	lado: 'frente' | 'dorso';
}

/** <lector-dni-camara lado="frente" automatico="no" umbral-nitidez="250"> */
export class LectorDniCamara extends HTMLElement {
	/** Un MediaStream propio (si no, pide la cámara trasera). */
	flujo: MediaStream | null;
	/** Los textos que muestra, para traducirlos o cambiarlos. */
	textos: Textos;
	readonly lado: 'frente' | 'dorso';
	iniciar(): Promise<void>;
	detener(): void;
	/** Saca la foto ahora, aunque no esté lista. */
	capturar(): Promise<void>;
	/** Descarta la foto sacada y vuelve a la cámara. */
	otra(): void;
}

declare global {
	interface HTMLElementTagNameMap {
		'lector-dni-camara': LectorDniCamara;
	}
	interface HTMLElementEventMap {
		captura: CustomEvent<DetalleCaptura>;
	}
}

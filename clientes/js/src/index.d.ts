/** Tipos de la lectura (esquema/lectura.schema.json). */
export type Confianza = 'alta' | 'media' | 'baja' | 'nula';
export type Fuente = 'pdf417' | 'mrz' | 'ocr';
export type CodigoAviso =
	| 'imagen_invalida' | 'sin_tesseract' | 'sin_pdf417' | 'sin_mrz'
	| 'fuentes_no_coinciden' | 'nombres_sin_verificar' | 'dni_vencido' | 'foto_movida' | 'reflejo' | 'tiempo_agotado';

export interface DatosDNI {
	numero: string;
	apellido: string;
	nombres: string;
	sexo: 'M' | 'F' | 'X' | '';
	/** AAAA-MM-DD */
	nacimiento: string;
	emision: string;
	vencimiento: string;
	tramite: string;
	ejemplar: string;
	nacionalidad: string;
	/** CUIL impreso en el dorso (11 dígitos), validado con su verificador. */
	cuil: string;
}

export interface Lectura {
	ok: boolean;
	confianza: Confianza;
	datos: DatosDNI;
	fuentes: Partial<Record<keyof DatosDNI, Fuente>>;
	edad: number | null;
	vencido: boolean | null;
	formato: '2012' | '2009' | 'desconocido' | '';
	verificaciones: {
		pdf417: boolean;
		mrz: boolean;
		mrz_controles: Record<string, boolean>;
		mrz_corregida: boolean;
		ocr_frente: boolean;
		cuil: boolean;
		coinciden: Record<string, boolean>;
	};
	imagenes: {
		indice: number;
		lado: 'frente' | 'dorso' | 'ambos' | 'desconocido';
		tarjeta_encontrada: boolean;
		tarjetas: number;
		paginas: number;
		nitidez: number;
		reflejo: number;
		hallazgos: Fuente[];
	}[];
	avisos: { codigo: CodigoAviso; mensaje: string }[];
	ms: number;
	/** Sólo con `recortes: true`: JPEG en data URL («data:image/jpeg;base64,…»). */
	recortes?: { frente?: string | null; dorso?: string | null; cara?: string | null } | null;
	/** Sólo con `esperado`: lo leído contra lo declarado. */
	comparacion?: Comparacion | null;
}

export type Coincidencia = 'si' | 'parcial' | 'no' | 'sin_leer';

export interface Comparacion {
	/** La lectura es confiable (alta o media) y todos los campos declarados dan «si». */
	coincide: boolean;
	campos: Partial<Record<keyof Esperado, Coincidencia>>;
}

/** Lo que declaró la persona. Nacimiento: AAAA-MM-DD o DD/MM/AAAA. */
export interface Esperado {
	numero?: string | number;
	apellido?: string;
	nombres?: string;
	sexo?: 'M' | 'F' | 'X' | string;
	nacimiento?: string;
	cuil?: string;
}

export interface OpcionesLectura {
	exhaustivo?: boolean;
	/** La tarjeta enderezada y la cara. */
	recortes?: boolean;
	/** Compara lo leído con lo declarado y responde `comparacion`. */
	esperado?: Esperado;
	signal?: AbortSignal;
}

export type Foto = Blob | ArrayBuffer | ArrayBufferView;

export class ErrorLector extends Error {
	estado: number;
	/** Código estable: token_invalido, sin_fotos, foto_muy_pesada, ocupado… */
	codigo: string;
}

export interface Lector {
	leer(fotos: { frente?: Foto; dorso?: Foto } | Foto[], opc?: OpcionesLectura): Promise<Lectura>;
	salud(): Promise<{ ok: boolean; version: string; tesseract: boolean; idiomas: string[] }>;
}

export function crearLector(opciones: { url: string; token?: string; fetch?: typeof fetch; espera?: number }): Lector;

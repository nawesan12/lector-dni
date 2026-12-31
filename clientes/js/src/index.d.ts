/** Tipos de la lectura (esquema/lectura.schema.json). */
export type Confianza = 'alta' | 'media' | 'baja' | 'nula';
export type Fuente = 'pdf417' | 'mrz' | 'ocr';
export type CodigoAviso =
	| 'imagen_invalida' | 'sin_tesseract' | 'sin_pdf417' | 'sin_mrz'
	| 'fuentes_no_coinciden' | 'nombres_sin_verificar' | 'dni_vencido' | 'foto_movida' | 'reflejo';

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
		coinciden: Record<string, boolean>;
	};
	imagenes: {
		indice: number;
		lado: 'frente' | 'dorso' | 'desconocido';
		tarjeta_encontrada: boolean;
		nitidez: number;
		reflejo: number;
		hallazgos: Fuente[];
	}[];
	avisos: { codigo: CodigoAviso; mensaje: string }[];
	ms: number;
}

export type Foto = Blob | ArrayBuffer | ArrayBufferView;

export class ErrorLector extends Error {
	estado: number;
}

export interface Lector {
	leer(fotos: { frente?: Foto; dorso?: Foto } | Foto[], opc?: { exhaustivo?: boolean; signal?: AbortSignal }): Promise<Lectura>;
	salud(): Promise<{ ok: boolean; version: string; tesseract: boolean; idiomas: string[] }>;
}

export function crearLector(opciones: { url: string; token?: string; fetch?: typeof fetch; espera?: number }): Lector;

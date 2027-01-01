import type { Esperado, Lectura } from './index.js';
export function leerLocal(rutas: string[], opc?: { binario?: string; exhaustivo?: boolean; esperado?: Esperado; espera?: number }): Promise<Lectura>;

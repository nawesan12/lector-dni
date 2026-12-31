import type { Lectura } from './index.js';
export function leerLocal(rutas: string[], opc?: { binario?: string; exhaustivo?: boolean; espera?: number }): Promise<Lectura>;

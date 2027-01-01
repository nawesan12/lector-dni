package ar.lectordni;

import com.fasterxml.jackson.annotation.JsonInclude;

/**
 * Lo que declaró la persona (por ejemplo, en un formulario), para compararlo con lo leído. Lo que queda
 * en null no se compara. La respuesta trae {@link Lectura#comparacion}.
 *
 * <pre>{@code
 * Esperado e = new Esperado().numero("30123456").apellido("Gómez");
 * Lectura l = lector.leer(fotos, false, false, e);
 * if (l.comparacion.coincide) ...
 * }</pre>
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
public final class Esperado {
    public String numero, apellido, nombres, sexo, nacimiento, cuil;

    public Esperado numero(String v) { numero = v; return this; }
    public Esperado apellido(String v) { apellido = v; return this; }
    public Esperado nombres(String v) { nombres = v; return this; }
    /** M, F o X. */
    public Esperado sexo(String v) { sexo = v; return this; }
    /** AAAA-MM-DD o DD/MM/AAAA. */
    public Esperado nacimiento(String v) { nacimiento = v; return this; }
    public Esperado cuil(String v) { cuil = v; return this; }
}

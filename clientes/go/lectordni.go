// Package lectordni es el cliente Go del lector de DNI argentino (PDF417 + MRZ + OCR).
//
// Con la API (Docker):
//
//	c := lectordni.Nuevo("https://lector.ejemplo.com", os.Getenv("LECTOR_DNI_TOKEN"))
//	l, err := c.Leer(ctx, lectordni.Foto{Campo: "frente", Datos: frente}, lectordni.Foto{Campo: "dorso", Datos: dorso})
//	if err == nil && l.OK { fmt.Println(l.Datos.Numero, l.Datos.Nacimiento) }
//
// Sin servidor, con la CLI instalada (pip install lector-dni):
//
//	l, err := lectordni.LeerLocal(ctx, "frente.jpg", "dorso.jpg")
package lectordni

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"mime/multipart"
	"net/http"
	neturl "net/url"
	"os/exec"
	"strings"
	"time"
)

// Lectura es la respuesta (esquema/lectura.schema.json).
type Lectura struct {
	OK             bool              `json:"ok"`
	Confianza      string            `json:"confianza"` // alta | media | baja | nula
	Datos          Datos             `json:"datos"`
	Fuentes        map[string]string `json:"fuentes"` // campo → pdf417 | mrz | ocr
	Edad           *int              `json:"edad"`
	Vencido        *bool             `json:"vencido"`
	Formato        string            `json:"formato"`
	Verificaciones Verificaciones    `json:"verificaciones"`
	Imagenes       []Imagen          `json:"imagenes"`
	Avisos         []Aviso           `json:"avisos"`
	MS             int               `json:"ms"`
	Recortes       *Recortes         `json:"recortes"`    // sólo con Opciones.Recortes
	Comparacion    *Comparacion      `json:"comparacion"` // sólo con Opciones.Esperado
}

// Esperado es lo que declaró la persona, para compararlo con lo leído. Lo vacío no se compara.
// Nacimiento: AAAA-MM-DD o DD/MM/AAAA.
type Esperado struct {
	Numero     string `json:"numero,omitempty"`
	Apellido   string `json:"apellido,omitempty"`
	Nombres    string `json:"nombres,omitempty"`
	Sexo       string `json:"sexo,omitempty"`
	Nacimiento string `json:"nacimiento,omitempty"`
	CUIL       string `json:"cuil,omitempty"`
}

// Comparacion: por campo declarado, "si", "parcial", "no" o "sin_leer". Coincide sólo si la lectura
// es confiable (alta o media) y todos dan "si".
type Comparacion struct {
	Coincide bool              `json:"coincide"`
	Campos   map[string]string `json:"campos"`
}

// Recortes: la tarjeta enderezada de cada lado y la cara del frente, como data URL JPEG.
type Recortes struct {
	Frente string `json:"frente"`
	Dorso  string `json:"dorso"`
	Cara   string `json:"cara"` // la foto de la persona (3:4)
}

// Opciones de la lectura.
type Opciones struct {
	Exhaustivo bool      // leer también el texto del frente para cruzarlo (más lento)
	Recortes   bool      // devolver la tarjeta enderezada y la cara
	Esperado   *Esperado // comparar con lo declarado (va en el cuerpo, nunca en la URL)
}

// Datos del DNI. Las fechas van como AAAA-MM-DD; lo que no se leyó, vacío.
type Datos struct {
	Numero       string `json:"numero"`
	Apellido     string `json:"apellido"`
	Nombres      string `json:"nombres"`
	Sexo         string `json:"sexo"`
	Nacimiento   string `json:"nacimiento"`
	Emision      string `json:"emision"`
	Vencimiento  string `json:"vencimiento"`
	Tramite      string `json:"tramite"`
	Ejemplar     string `json:"ejemplar"`
	Nacionalidad string `json:"nacionalidad"`
	Cuil         string `json:"cuil"` // impreso en el dorso, validado con su verificador
}

type Verificaciones struct {
	PDF417       bool            `json:"pdf417"`
	MRZ          bool            `json:"mrz"`
	MRZControles map[string]bool `json:"mrz_controles"`
	MRZCorregida bool            `json:"mrz_corregida"`
	OCRFrente    bool            `json:"ocr_frente"`
	Cuil         bool            `json:"cuil"`
	Coinciden    map[string]bool `json:"coinciden"`
}

type Imagen struct {
	Indice            int      `json:"indice"`
	Lado              string   `json:"lado"`
	TarjetaEncontrada bool     `json:"tarjeta_encontrada"`
	Tarjetas          int      `json:"tarjetas"`
	Paginas           int      `json:"paginas"`
	Nitidez           float64  `json:"nitidez"`
	Reflejo           float64  `json:"reflejo"`
	Hallazgos         []string `json:"hallazgos"`
}

type Aviso struct {
	Codigo  string `json:"codigo"`
	Mensaje string `json:"mensaje"`
}

// Tiene dice si la lectura trae el aviso (p. ej. "fuentes_no_coinciden").
func (l *Lectura) Tiene(codigo string) bool {
	for _, a := range l.Avisos {
		if a.Codigo == codigo {
			return true
		}
	}
	return false
}

// Foto a mandar. Campo: "frente", "dorso" o "fotos" (cualquier lado).
type Foto struct {
	Campo string
	Datos []byte
}

// Error de la API. Codigo es estable (token_invalido, sin_fotos, ocupado…).
type Error struct {
	Estado  int
	Codigo  string
	Mensaje string
}

func (e *Error) Error() string { return fmt.Sprintf("lector-dni: %d %s", e.Estado, e.Mensaje) }

// Cliente de la API.
type Cliente struct {
	URL   string
	Token string
	HTTP  *http.Client
}

// Nuevo arma un cliente con una espera de 60 s.
func Nuevo(url, token string) *Cliente {
	return &Cliente{URL: strings.TrimRight(url, "/"), Token: token, HTTP: &http.Client{Timeout: 60 * time.Second}}
}

// Leer manda las fotos (frente y dorso en cualquier orden; alcanza con una).
func (c *Cliente) Leer(ctx context.Context, fotos ...Foto) (*Lectura, error) {
	return c.leer(ctx, Opciones{}, fotos)
}

// LeerCon lee con opciones (exhaustivo, recortes, esperado).
func (c *Cliente) LeerCon(ctx context.Context, o Opciones, fotos ...Foto) (*Lectura, error) {
	return c.leer(ctx, o, fotos)
}

// LeerExhaustivo además lee el texto del frente para cruzarlo (más lento).
func (c *Cliente) LeerExhaustivo(ctx context.Context, fotos ...Foto) (*Lectura, error) {
	return c.leer(ctx, Opciones{Exhaustivo: true}, fotos)
}

func (c *Cliente) leer(ctx context.Context, o Opciones, fotos []Foto) (*Lectura, error) {
	if len(fotos) == 0 {
		return nil, errors.New("lector-dni: mandá al menos una foto")
	}
	var cuerpo bytes.Buffer
	w := multipart.NewWriter(&cuerpo)
	for i, f := range fotos {
		campo := f.Campo
		if campo == "" {
			campo = "fotos"
		}
		parte, err := w.CreateFormFile(campo, fmt.Sprintf("foto%d.jpg", i))
		if err != nil {
			return nil, err
		}
		if _, err := parte.Write(f.Datos); err != nil {
			return nil, err
		}
	}
	if o.Esperado != nil {
		j, err := json.Marshal(o.Esperado)
		if err != nil {
			return nil, err
		}
		if err := w.WriteField("esperado", string(j)); err != nil {
			return nil, err
		}
	}
	if err := w.Close(); err != nil {
		return nil, err
	}
	q := neturl.Values{}
	if o.Exhaustivo {
		q.Set("exhaustivo", "1")
	}
	if o.Recortes {
		q.Set("recortes", "1")
	}
	url := c.URL + "/v1/leer"
	if len(q) > 0 {
		url += "?" + q.Encode()
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, url, &cuerpo)
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", w.FormDataContentType())
	if c.Token != "" {
		req.Header.Set("Authorization", "Bearer "+c.Token)
	}
	cli := c.HTTP
	if cli == nil {
		cli = http.DefaultClient
	}
	res, err := cli.Do(req)
	if err != nil {
		return nil, err
	}
	defer res.Body.Close()
	b, err := io.ReadAll(io.LimitReader(res.Body, 4<<20))
	if err != nil {
		return nil, err
	}
	if res.StatusCode != http.StatusOK {
		var p struct {
			Codigo  string `json:"codigo"`
			Mensaje string `json:"mensaje"`
			Detail  string `json:"detail"`
		}
		_ = json.Unmarshal(b, &p)
		if p.Mensaje == "" {
			p.Mensaje = p.Detail
		}
		return nil, &Error{Estado: res.StatusCode, Codigo: p.Codigo, Mensaje: p.Mensaje}
	}
	var l Lectura
	if err := json.Unmarshal(b, &l); err != nil {
		return nil, fmt.Errorf("lector-dni: respuesta inválida: %w", err)
	}
	return &l, nil
}

// Binario de la CLI para LeerLocal.
var Binario = "lector-dni"

// LeerLocal corre la CLI instalada en la máquina, sin servidor.
func LeerLocal(ctx context.Context, rutas ...string) (*Lectura, error) {
	var out, errb bytes.Buffer
	cmd := exec.CommandContext(ctx, Binario, rutas...)
	cmd.Stdout, cmd.Stderr = &out, &errb
	err := cmd.Run()
	var salida *exec.ExitError
	// Sale con 1 cuando la lectura no es confiable: igual hay JSON.
	if err != nil && !(errors.As(err, &salida) && salida.ExitCode() == 1) {
		return nil, fmt.Errorf("lector-dni: %v: %s", err, strings.TrimSpace(errb.String()))
	}
	var l Lectura
	if err := json.Unmarshal(out.Bytes(), &l); err != nil {
		return nil, fmt.Errorf("lector-dni: la CLI no devolvió JSON: %w", err)
	}
	return &l, nil
}

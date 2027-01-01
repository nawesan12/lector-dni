package lectordni

import (
	"context"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestLeer(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer secreto" {
			w.WriteHeader(401)
			io.WriteString(w, `{"codigo":"token_invalido","mensaje":"Falta el token o no es válido."}`)
			return
		}
		if err := r.ParseMultipartForm(1 << 20); err != nil || r.MultipartForm.File["frente"] == nil || r.MultipartForm.File["dorso"] == nil {
			t.Errorf("faltan las fotos: %v", err)
		}
		if r.URL.RawQuery != "exhaustivo=1" {
			t.Errorf("query %q", r.URL.RawQuery)
		}
		io.WriteString(w, `{"ok":true,"confianza":"alta","datos":{"numero":"30123456","nacimiento":"1985-05-12"},"edad":41,
			"avisos":[{"codigo":"reflejo","mensaje":"x"}]}`)
	}))
	defer srv.Close()

	l, err := Nuevo(srv.URL+"/", "secreto").LeerExhaustivo(context.Background(),
		Foto{Campo: "frente", Datos: []byte{1}}, Foto{Campo: "dorso", Datos: []byte{2}})
	if err != nil {
		t.Fatal(err)
	}
	if !l.OK || l.Datos.Numero != "30123456" || *l.Edad != 41 || !l.Tiene("reflejo") || l.Tiene("dni_vencido") {
		t.Fatalf("lectura: %+v", l)
	}

	_, err = Nuevo(srv.URL, "otro").Leer(context.Background(), Foto{Datos: []byte{1}})
	var e *Error
	if !errors.As(err, &e) || e.Estado != 401 || e.Codigo != "token_invalido" || !strings.Contains(e.Mensaje, "token") {
		t.Fatalf("error: %v", err)
	}
}

func TestSinFotos(t *testing.T) {
	if _, err := Nuevo("http://x", "").Leer(context.Background()); err == nil {
		t.Fatal("tendría que fallar sin fotos")
	}
}

func TestEsperado(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if err := r.ParseMultipartForm(1 << 20); err != nil {
			t.Fatal(err)
		}
		if got := r.FormValue("esperado"); got != `{"numero":"30123456","apellido":"Gómez"}` || r.URL.RawQuery != "" {
			t.Errorf("esperado %q, query %q", got, r.URL.RawQuery)
		}
		io.WriteString(w, `{"ok":true,"comparacion":{"coincide":true,"campos":{"numero":"si","apellido":"si"}}}`)
	}))
	defer srv.Close()
	l, err := Nuevo(srv.URL, "").LeerCon(context.Background(),
		Opciones{Esperado: &Esperado{Numero: "30123456", Apellido: "Gómez"}}, Foto{Datos: []byte{1}})
	if err != nil {
		t.Fatal(err)
	}
	if l.Comparacion == nil || !l.Comparacion.Coincide || l.Comparacion.Campos["apellido"] != "si" {
		t.Fatalf("comparación: %+v", l.Comparacion)
	}
}

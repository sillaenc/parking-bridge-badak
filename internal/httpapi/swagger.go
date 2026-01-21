package httpapi

import (
	"embed"
	"fmt"
	"net/http"
)

//go:embed openapi/openapi.yaml
var openapiFS embed.FS

//go:embed swagger_ui.html
var swaggerHTML string

func serveOpenAPI(w http.ResponseWriter, r *http.Request) {
	spec, err := openapiFS.ReadFile("openapi/openapi.yaml")
	if err != nil {
		http.Error(w, "openapi spec not found", http.StatusInternalServerError)
		return
	}
	w.Header().Set("Content-Type", "application/yaml")
	_, _ = w.Write(spec)
}

func serveSwaggerUI(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	_, _ = fmt.Fprint(w, swaggerHTML)
}

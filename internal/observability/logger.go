package observability

import (
	"log"
	"os"
)

// NewLogger returns a standard logger (stdout).
func NewLogger(appEnv string) *log.Logger {
	flags := log.LstdFlags | log.LUTC
	return log.New(os.Stdout, "ingest "+appEnv+" ", flags)
}

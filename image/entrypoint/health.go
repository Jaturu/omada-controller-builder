package main

import (
	"crypto/tls"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"time"
)

// The image has no shell or curl, so health checks call this binary:
// omada-entrypoint healthcheck. Healthy when the login page answers below
// 400 on the management HTTPS port. The certificate is self-signed.
func healthcheck(in install) int {
	port := getProperty(filepath.Join(in.propDir(), "omada.properties"), "manage.https.port")
	if port == "" {
		port = "8043"
	}
	client := &http.Client{
		Timeout: 10 * time.Second,
		Transport: &http.Transport{
			TLSClientConfig: &tls.Config{InsecureSkipVerify: true}, //nolint:gosec // local self-signed
		},
	}
	resp, err := client.Get("https://127.0.0.1:" + port + "/")
	if err != nil {
		fmt.Fprintln(os.Stderr, "healthcheck:", err)
		return 1
	}
	resp.Body.Close()
	if resp.StatusCode >= 400 {
		fmt.Fprintln(os.Stderr, "healthcheck: HTTP", resp.StatusCode)
		return 1
	}
	return 0
}

package main

import (
	"archive/zip"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// webPages copies the web UI's HTML pages into a small jar in dir. The app sends
// a page's jar date as Last-Modified and answers 304 to anything cached later,
// so pages dated at start replace the ones a browser kept from another version.
// Scripts and styles stay in the vendor jars.
func webPages(in install, dir string) (path string, err error) {
	jars, err := filepath.Glob(in.path("lib", "omada-web-*.jar"))
	if err != nil {
		return "", err
	}
	out, err := os.CreateTemp(dir, "omada-web-pages-*.tmp")
	if err != nil {
		return "", err
	}
	defer func() {
		out.Close()
		if err != nil {
			os.Remove(out.Name())
		}
	}()

	w := zip.NewWriter(out)
	seen := map[string]bool{}
	for _, jar := range jars {
		if err := copyPages(w, jar, seen); err != nil {
			return "", fmt.Errorf("%s: %w", jar, err)
		}
	}
	if len(seen) == 0 {
		return "", fmt.Errorf("no HTML pages in %s", in.path("lib", "omada-web-*.jar"))
	}
	if err := w.Close(); err != nil {
		return "", err
	}
	if err := out.Close(); err != nil {
		return "", err
	}
	// One fixed name, so restarts do not pile up copies.
	path = filepath.Join(dir, "omada-web-pages.jar")
	if err := os.Rename(out.Name(), path); err != nil {
		return "", err
	}
	return path, nil
}

func copyPages(w *zip.Writer, jar string, seen map[string]bool) error {
	r, err := zip.OpenReader(jar)
	if err != nil {
		return err
	}
	defer r.Close()
	for _, f := range r.File {
		if !strings.HasSuffix(f.Name, ".html") || seen[f.Name] {
			continue
		}
		seen[f.Name] = true
		if err := w.Copy(f); err != nil {
			return err
		}
	}
	return nil
}

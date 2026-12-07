package main

import (
	"archive/zip"
	"io"
	"maps"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func env(m map[string]string) func(string) string { return func(k string) string { return m[k] } }

func newInstall(t *testing.T, version string) install {
	t.Helper()
	in := install{home: t.TempDir()}
	for _, d := range []string{"properties.defaults", "properties", "data", "logs", "lib"} {
		if err := os.MkdirAll(in.path(d), 0o755); err != nil {
			t.Fatal(err)
		}
	}
	write(t, in.path("IMAGE_OMADA_VER.txt"), version+"\n")
	write(t, in.path("properties.defaults", "omada.properties"), "manage.http.port=8088\nmanage.https.port=8043\n")
	return in
}

func write(t *testing.T, p, s string) {
	t.Helper()
	if err := os.WriteFile(p, []byte(s), 0o644); err != nil {
		t.Fatal(err)
	}
}

func read(t *testing.T, p string) string {
	t.Helper()
	b, err := os.ReadFile(p)
	if err != nil {
		t.Fatal(err)
	}
	return string(b)
}

func TestCompareVersions(t *testing.T) {
	cases := []struct {
		a, b string
		want int
	}{
		{"6.3.0.112", "6.3.0.112", 0},
		{"6.3.0.112", "6.3.0.45", 1},
		{"6.2.14.11", "6.3", -1},
		{"6.4", "6.4.0.0", 0},
		{"6.10.0.1", "6.9.9.9", 1},
	}
	for _, c := range cases {
		if got := compareVersions(c.a, c.b); got != c.want {
			t.Errorf("compareVersions(%q, %q) = %d, want %d", c.a, c.b, got, c.want)
		}
	}
}

func TestVersionGuard(t *testing.T) {
	cases := []struct {
		image, last string
		ok          bool
	}{
		{"6.3.0.112", "", true},
		{"6.3.0.112", "6.3.0.112", true},
		{"6.3.0.112", "6.2.14.11", true},
		{"6.3.0.45", "6.3.0.112", false},
		{"6.4.0.25", "6.2.14.11", false},
		{"6.4.0.25", "6.3.0.112", true},
	}
	for _, c := range cases {
		in := newInstall(t, c.image)
		if c.last != "" {
			write(t, in.versionMarker(), c.last+"\n")
		}
		if err := versionGuard(in); (err == nil) != c.ok {
			t.Errorf("image %s on data %q: err=%v, want ok=%v", c.image, c.last, err, c.ok)
		}
	}
}

func TestRestoreDefaultsKeepsExisting(t *testing.T) {
	in := newInstall(t, "6.3.0.112")
	write(t, in.path("properties", "omada.properties"), "manage.https.port=9443\n")
	write(t, in.path("properties.defaults", "log4j2.properties"), "x=1\n")
	if err := os.MkdirAll(in.path("data", "html.defaults", "sub"), 0o755); err != nil {
		t.Fatal(err)
	}
	write(t, in.path("data", "html.defaults", "sub", "a.html"), "hi")
	if err := restoreDefaults(in); err != nil {
		t.Fatal(err)
	}
	if got := read(t, in.path("properties", "omada.properties")); got != "manage.https.port=9443\n" {
		t.Errorf("existing file overwritten: %q", got)
	}
	if got := read(t, in.path("properties", "log4j2.properties")); got != "x=1\n" {
		t.Errorf("missing file not restored: %q", got)
	}
	if got := read(t, in.path("data", "html", "sub", "a.html")); got != "hi" {
		t.Errorf("html not restored: %q", got)
	}
}

func TestReconcilePorts(t *testing.T) {
	in := newInstall(t, "6.3.0.112")
	if err := restoreDefaults(in); err != nil {
		t.Fatal(err)
	}
	props := in.path("properties", "omada.properties")
	e := env(map[string]string{"MANAGE_HTTPS_PORT": "9443", "PORTAL_HTTP_PORT": "8090"})
	if err := reconcilePorts(in, e); err != nil {
		t.Fatal(err)
	}
	if getProperty(props, "manage.https.port") != "9443" || getProperty(props, "portal.http.port") != "8090" {
		t.Fatalf("first boot ports not applied:\n%s", read(t, props))
	}
	// After the first start, management ports stay unless overridden.
	write(t, in.versionMarker(), "6.3.0.112\n")
	e = env(map[string]string{"MANAGE_HTTPS_PORT": "7443", "PORTAL_HTTP_PORT": "8091"})
	if err := reconcilePorts(in, e); err != nil {
		t.Fatal(err)
	}
	if getProperty(props, "manage.https.port") != "9443" || getProperty(props, "portal.http.port") != "8091" {
		t.Fatalf("later boot handled wrong:\n%s", read(t, props))
	}
	e = env(map[string]string{"MANAGE_HTTPS_PORT": "7443", "WEB_CONFIG_OVERRIDE": "true"})
	if err := reconcilePorts(in, e); err != nil {
		t.Fatal(err)
	}
	if getProperty(props, "manage.https.port") != "7443" {
		t.Fatalf("override ignored:\n%s", read(t, props))
	}
	if n := strings.Count(read(t, props), "manage.https.port="); n != 1 {
		t.Errorf("manage.https.port appears %d times", n)
	}
}

func TestClusterProperties(t *testing.T) {
	in := newInstall(t, "6.3.0.112")
	if _, _, err := writeClusterProperties(in, env(nil)); err == nil {
		t.Error("missing MONGODB_URI accepted")
	}
	if _, _, err := writeClusterProperties(in, env(map[string]string{"MONGODB_URI": "http://x"})); err == nil {
		t.Error("non-mongodb URI accepted")
	}
	uri := "mongodb://omada:secret@db:27017/omada?authSource=omada"
	file, node, err := writeClusterProperties(in, env(map[string]string{"MONGODB_URI": uri}))
	if err != nil {
		t.Fatal(err)
	}
	if node != "node1" {
		t.Errorf("node = %q", node)
	}
	st, _ := os.Stat(file)
	if st.Mode().Perm() != 0o600 {
		t.Errorf("mode %o, want 600", st.Mode().Perm())
	}
	if !strings.Contains(read(t, file), "omada.cluster.distributed.mongodb.uri="+uri+"\n") {
		t.Errorf("uri not written:\n%s", read(t, file))
	}
	// A loose file is tightened, and a changed node rewrites the file.
	if err := os.Chmod(file, 0o644); err != nil {
		t.Fatal(err)
	}
	if _, _, err := writeClusterProperties(in, env(map[string]string{"MONGODB_URI": uri, "OMADA_CLUSTER_NODE_ID": "n2"})); err != nil {
		t.Fatal(err)
	}
	st, _ = os.Stat(filepath.Clean(file))
	if st.Mode().Perm() != 0o600 || !strings.Contains(read(t, file), "names=n2\n") {
		t.Errorf("not rewritten: mode %o\n%s", st.Mode().Perm(), read(t, file))
	}
}

func writeJar(t *testing.T, p string, files map[string]string) {
	t.Helper()
	f, err := os.Create(p)
	if err != nil {
		t.Fatal(err)
	}
	w := zip.NewWriter(f)
	for name, body := range files {
		e, err := w.Create(name)
		if err != nil {
			t.Fatal(err)
		}
		if _, err := e.Write([]byte(body)); err != nil {
			t.Fatal(err)
		}
	}
	if err := w.Close(); err != nil {
		t.Fatal(err)
	}
	if err := f.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestWebPages(t *testing.T) {
	in, dir := newInstall(t, "6.3.0.112"), t.TempDir()
	if _, err := webPages(in, dir); err == nil {
		t.Error("no web jar: want an error")
	}
	writeJar(t, in.path("lib", "omada-web-6.3.0.112-local.jar"),
		map[string]string{"static/index.html": "home", "static/js/app.js": "js"})
	writeJar(t, in.path("lib", "omada-web-independent-6.3.0.112-local.jar"),
		map[string]string{"static/independent/index.html": "other"})

	// Twice, as after a container restart.
	var jar string
	for range 2 {
		var err error
		if jar, err = webPages(in, dir); err != nil {
			t.Fatal(err)
		}
	}
	r, err := zip.OpenReader(jar)
	if err != nil {
		t.Fatal(err)
	}
	defer r.Close()
	got := map[string]string{}
	for _, f := range r.File {
		rc, err := f.Open()
		if err != nil {
			t.Fatal(err)
		}
		b, err := io.ReadAll(rc)
		if err != nil {
			t.Fatal(err)
		}
		got[f.Name] = string(b)
	}
	want := map[string]string{"static/index.html": "home", "static/independent/index.html": "other"}
	if !maps.Equal(got, want) {
		t.Errorf("pages = %v, want %v", got, want)
	}
	if left, _ := os.ReadDir(dir); len(left) != 1 {
		t.Errorf("%d files left in the temp dir, want only the jar", len(left))
	}
}

func TestRedact(t *testing.T) {
	cases := map[string]string{
		"mongodb://u:p@h:1/db":       "mongodb://u:***@h:1/db",
		"mongodb+srv://u:p%40x@h/db": "mongodb+srv://u:***@h/db",
		"mongodb://h:27017/db":       "mongodb://h:27017/db",
	}
	for in, want := range cases {
		if got := redactMongoURI(in); got != want {
			t.Errorf("redact(%q) = %q, want %q", in, got, want)
		}
	}
}

func TestMongoMode(t *testing.T) {
	in := newInstall(t, "6.3.0.112")
	uri := map[string]string{"MONGODB_URI": "mongodb://db:27017/omada"}
	if _, err := mongoMode(in, env(nil)); err == nil {
		t.Error("bundled mode accepted without bin/mongod")
	}
	if err := os.MkdirAll(in.path("bin"), 0o755); err != nil {
		t.Fatal(err)
	}
	write(t, in.path("bin", "mongod"), "")
	if m, err := mongoMode(in, env(nil)); err != nil || !m.bundled || !strings.Contains(read(t, m.clusterFile), "uri="+bundledURI+"\n") {
		t.Errorf("bundled: %+v err %v", m, err)
	}
	// A volume that held the bundled database refuses external MongoDB.
	if err := os.MkdirAll(in.embeddedDB(), 0o755); err != nil {
		t.Fatal(err)
	}
	write(t, filepath.Join(in.embeddedDB(), "WiredTiger"), "")
	if _, err := mongoMode(in, env(uri)); err == nil {
		t.Error("external accepted on a bundled-database volume")
	}
	// And a volume that used external MongoDB refuses the bundled one.
	in = newInstall(t, "6.3.0.112")
	if m, err := mongoMode(in, env(uri)); err != nil || m.bundled || m.clusterFile != in.clusterFile() {
		t.Fatalf("external: %+v err %v", m, err)
	}
	if _, err := mongoMode(in, env(nil)); err == nil {
		t.Error("bundled accepted on an external-MongoDB volume")
	}
}

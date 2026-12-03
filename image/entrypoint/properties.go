package main

import (
	"bufio"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"regexp"
	"strings"
)

// Copies vendor defaults onto a fresh or emptied volume, never over a file
// that is already there.
func restoreDefaults(in install) error {
	defaults := in.path("properties.defaults")
	entries, err := os.ReadDir(defaults)
	if err != nil && !os.IsNotExist(err) {
		return err
	}
	for _, e := range entries {
		dst := filepath.Join(in.propDir(), e.Name())
		if _, err := os.Lstat(dst); err == nil {
			continue
		}
		logf("restoring missing properties/%s from build-time defaults", e.Name())
		if err := copyTree(filepath.Join(defaults, e.Name()), dst); err != nil {
			return err
		}
	}
	html := in.path("data", "html")
	if _, err := os.Stat(html + ".defaults"); err == nil {
		if _, err := os.Stat(html); os.IsNotExist(err) {
			logf("restoring missing data/html from build-time defaults")
			return copyTree(html+".defaults", html)
		}
	}
	return nil
}

func copyTree(src, dst string) error {
	return filepath.WalkDir(src, func(p string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		rel, _ := filepath.Rel(src, p)
		target := filepath.Join(dst, rel)
		info, err := d.Info()
		if err != nil {
			return err
		}
		switch {
		case d.IsDir():
			return os.MkdirAll(target, info.Mode().Perm())
		case d.Type()&fs.ModeSymlink != 0:
			link, err := os.Readlink(p)
			if err != nil {
				return err
			}
			return os.Symlink(link, target)
		default:
			return copyFile(p, target, info.Mode().Perm())
		}
	})
}

func copyFile(src, dst string, mode fs.FileMode) error {
	in, err := os.Open(src)
	if err != nil {
		return err
	}
	defer in.Close()
	out, err := os.OpenFile(dst, os.O_WRONLY|os.O_CREATE|os.O_EXCL, mode)
	if err != nil {
		return err
	}
	if _, err := io.Copy(out, in); err != nil {
		out.Close()
		return err
	}
	return out.Close()
}

// Last value of key in a key=value file, "" when absent.
func getProperty(file, key string) string {
	f, err := os.Open(file)
	if err != nil {
		return ""
	}
	defer f.Close()
	value := ""
	s := bufio.NewScanner(f)
	for s.Scan() {
		if k, v, ok := strings.Cut(s.Text(), "="); ok && k == key {
			value = v
		}
	}
	return value
}

// Replaces every key= line, or appends one.
func setProperty(file, key, value string) error {
	old := getProperty(file, key)
	if old == value {
		logf("property %s already '%s' in %s, skipping", key, value, filepath.Base(file))
		return nil
	}
	b, err := os.ReadFile(file)
	if err != nil {
		return err
	}
	lines := strings.Split(strings.TrimSuffix(string(b), "\n"), "\n")
	found := false
	for i, l := range lines {
		if k, _, ok := strings.Cut(l, "="); ok && k == key {
			lines[i] = key + "=" + value
			found = true
		}
	}
	if !found {
		lines = append(lines, key+"="+value)
	}
	if err := os.WriteFile(file, []byte(strings.Join(lines, "\n")+"\n"), 0o664); err != nil {
		return err
	}
	logf("property %s: '%s' -> '%s' in %s", key, old, value, filepath.Base(file))
	return nil
}

// Management ports apply on first boot or with WEB_CONFIG_OVERRIDE=true,
// portal ports on every start. See docs/ARCHITECTURE.md.
func reconcilePorts(in install, getenv func(string) string) error {
	props := filepath.Join(in.propDir(), "omada.properties")
	if _, err := os.Stat(props); err != nil {
		return fmt.Errorf("missing %s after restoring defaults, the image is broken", props)
	}
	_, err := os.Stat(in.versionMarker())
	firstBoot := os.IsNotExist(err)

	set := func(env, key string) error {
		if v := getenv(env); v != "" {
			return setProperty(props, key, v)
		}
		return nil
	}
	manage := [][2]string{
		{"MANAGE_HTTP_PORT", "manage.http.port"},
		{"MANAGE_HTTPS_PORT", "manage.https.port"},
		{"UPGRADE_HTTPS_PORT", "upgrade.https.port"},
	}
	if firstBoot || getenv("WEB_CONFIG_OVERRIDE") == "true" {
		for _, m := range manage {
			if err := set(m[0], m[1]); err != nil {
				return err
			}
		}
	} else if getenv("MANAGE_HTTP_PORT")+getenv("MANAGE_HTTPS_PORT")+getenv("UPGRADE_HTTPS_PORT") != "" {
		logf("management ports only apply on first boot (or WEB_CONFIG_OVERRIDE=true), ignoring MANAGE_HTTP_PORT/MANAGE_HTTPS_PORT/UPGRADE_HTTPS_PORT on this already-initialized data volume")
	}
	if err := set("PORTAL_HTTP_PORT", "portal.http.port"); err != nil {
		return err
	}
	return set("PORTAL_HTTPS_PORT", "portal.https.port")
}

var mongoCreds = regexp.MustCompile(`(mongodb(\+srv)?://[^:/@]+):[^@]*@`)

// Never log a raw MONGODB_URI: it may hold credentials.
func redactMongoURI(uri string) string { return mongoCreds.ReplaceAllString(uri, "${1}:***@") }

// How the controller reaches its database.
type mongoSetup struct {
	clusterFile, node string
	bundled           bool
}

// Bundled MongoDB unless MONGODB_URI is set. A volume used in one mode never
// starts in the other, which would look like a fresh, empty controller.
func mongoMode(in install, getenv func(string) string) (mongoSetup, error) {
	_, err := os.Stat(in.clusterFile())
	usedExternal := err == nil
	_, err = os.Stat(filepath.Join(in.embeddedDB(), "WiredTiger"))
	usedBundled := err == nil
	if getenv("MONGODB_URI") != "" {
		if usedBundled && !usedExternal {
			return mongoSetup{}, fmt.Errorf("MONGODB_URI is set but %s holds the bundled database of this volume. Move that data to the external MongoDB first, then delete %s", in.embeddedDB(), in.embeddedDB())
		}
		file, node, err := writeClusterProperties(in, getenv)
		return mongoSetup{clusterFile: file, node: node}, err
	}
	if usedExternal {
		return mongoSetup{}, fmt.Errorf("MONGODB_URI is not set, but this volume was used with external MongoDB (%s exists). Set MONGODB_URI again, or delete that file to start over on the bundled database", in.clusterFile())
	}
	if _, err := os.Stat(in.path("bin", "mongod")); err != nil {
		return mongoSetup{}, fmt.Errorf("MONGODB_URI is not set and this image has no bundled mongod: %w", err)
	}
	file := in.path("data", "cluster", "omada-bundled-mongo.properties")
	if err := writeCluster(file, bundledURI, "node1", "bundled"); err != nil {
		return mongoSetup{}, err
	}
	return mongoSetup{clusterFile: file, node: "node1", bundled: true}, nil
}

// Writes the vendor's distributed-cluster config for external MongoDB.
// Returns the file and the node id the JVM is started with.
func writeClusterProperties(in install, getenv func(string) string) (string, string, error) {
	uri := getenv("MONGODB_URI")
	if uri == "" {
		return "", "", fmt.Errorf("MONGODB_URI must be set for external MongoDB")
	}
	if !strings.HasPrefix(uri, "mongodb://") && !strings.HasPrefix(uri, "mongodb+srv://") {
		return "", "", fmt.Errorf("MONGODB_URI does not look like a mongodb:// or mongodb+srv:// connection string")
	}
	node := getenv("OMADA_CLUSTER_NODE_ID")
	if node == "" {
		node = "node1"
	}
	return in.clusterFile(), node, writeCluster(in.clusterFile(), uri, node, "external")
}

// The bundled database is reached the same way as an external one, which
// spares the app from starting mongod through a shell the image lacks.
func writeCluster(file, uri, node, label string) error {
	if err := os.MkdirAll(filepath.Dir(file), 0o775); err != nil {
		return err
	}
	want := "omada.cluster.mode=distributed\n" +
		"omada.cluster.distributed.mongo.mode=external\n" +
		"omada.cluster.distributed.names=" + node + "\n" +
		"omada.cluster.distributed.mongodb.uri=" + uri + "\n"

	// Holds credentials on the data volume: 0600 before any bytes land, and
	// on every start, so an existing loose file is fixed.
	f, err := os.OpenFile(file, os.O_RDWR|os.O_CREATE, 0o600)
	if err != nil {
		return err
	}
	defer f.Close()
	if err := f.Chmod(0o600); err != nil {
		return err
	}
	have, err := io.ReadAll(f)
	if err != nil {
		return err
	}
	redacted := redactMongoURI(uri)
	if string(have) == want {
		logf("%s MongoDB config unchanged (node=%s, uri=%s)", label, node, redacted)
		return nil
	}
	logf("writing %s MongoDB cluster config (node=%s, uri=%s)", label, node, redacted)
	if err := f.Truncate(0); err != nil {
		return err
	}
	_, err = f.WriteAt([]byte(want), 0)
	return err
}

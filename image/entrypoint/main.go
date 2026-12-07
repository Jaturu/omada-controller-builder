// Command omada-entrypoint prepares the data volume and execs the Omada JVM.
// It runs as a non-root user only. See docs/ARCHITECTURE.md.
package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
)

const mainClass = "com.tplink.smb.omada.starter.OmadaLinuxMain"

// Paths of one Omada install. Tests point home at a temp dir.
type install struct {
	home string
}

func (i install) path(p ...string) string { return filepath.Join(append([]string{i.home}, p...)...) }
func (i install) dataDir() string         { return i.path("data") }
func (i install) logDir() string          { return i.path("logs") }
func (i install) propDir() string         { return i.path("properties") }
func (i install) embeddedDB() string      { return i.path("data", "db") }
func (i install) clusterFile() string {
	return i.path("data", "cluster", "omada-external-mongo.properties")
}

// Written after a start. Absent means the first run against this volume.
func (i install) versionMarker() string { return i.path("data", "LAST_RAN_OMADA_VER.txt") }

func logf(format string, a ...any) { fmt.Printf("[entrypoint] "+format+"\n", a...) }

func fatalf(format string, a ...any) {
	fmt.Fprintf(os.Stderr, "[entrypoint] FATAL: "+format+"\n", a...)
	os.Exit(1)
}

func main() {
	if len(os.Args) > 1 && os.Args[1] == "healthcheck" {
		os.Exit(healthcheck(install{home: omadaHome}))
	}
	if err := run(install{home: omadaHome}, os.Getenv); err != nil {
		fatalf("%v", err)
	}
}

const omadaHome = "/opt/tplink/EAPController"

func run(in install, getenv func(string) string) error {
	if os.Getuid() == 0 {
		return fmt.Errorf("running as root, which this image does not support. Run as uid 508, for example docker run --user 508:508 or runAsUser: 508")
	}
	for _, v := range []string{"PUID", "PGID", "ROOTLESS"} {
		if getenv(v) != "" {
			logf("WARNING: %s is no longer used, the image always runs as the user it is started as", v)
		}
	}
	if _, err := os.Stat(in.path("JAR-PATCHES.txt")); err == nil {
		logf("NOTICE: jar-patched build, NOT a TP-Link release and not vendor-tested.")
		logf("NOTICE: for testing only, unsupported, never use this image in production.")
		logf("NOTICE: replaced libraries are listed in %s.", in.path("JAR-PATCHES.txt"))
	}

	if err := preflight(in); err != nil {
		return err
	}
	if err := restoreDefaults(in); err != nil {
		return err
	}
	if err := reconcilePorts(in, getenv); err != nil {
		return err
	}
	mongo, err := mongoMode(in, getenv)
	if err != nil {
		return err
	}
	if err := versionGuard(in); err != nil {
		return err
	}
	var margs []string
	if mongo.bundled {
		if err := cpuPreflight(getenv); err != nil {
			return err
		}
		if margs, err = mongodArgs(in, getenv); err != nil {
			return err
		}
	}
	warnIfNoAutobackup(in)
	// Recorded before the JVM starts, since exec replaces this process.
	if err := recordStarted(in); err != nil {
		return err
	}

	// Not fatal: without it the UI works after a reload that skips the cache.
	pages, err := webPages(in, os.TempDir())
	if err != nil {
		logf("WARNING: browsers may show a cached page from another version: %v", err)
	}
	java, args, err := javaCommand(in, mongo, pages, getenv)
	if err != nil {
		return err
	}
	if mongo.bundled {
		logf("starting bundled MongoDB, database in %s", in.embeddedDB())
		return runBundled(in, java, args, margs)
	}
	logf("starting Omada (node=%s, external MongoDB)", mongo.node)
	return syscall.Exec(java, args, os.Environ())
}

func preflight(in install) error {
	for _, dir := range []string{in.dataDir(), in.logDir(), in.propDir()} {
		_ = os.MkdirAll(dir, 0o775)
		if !writable(dir) {
			return fmt.Errorf("%s is not writable by uid %d. Fix the volume's owner from outside the container, for example with fsGroup: 508", dir, os.Getuid())
		}
	}
	if !writable(os.TempDir()) {
		return fmt.Errorf("%s is not writable by uid %d", os.TempDir(), os.Getuid())
	}
	return nil
}

func writable(dir string) bool {
	f, err := os.CreateTemp(dir, ".entrypoint-write-test-")
	if err != nil {
		return false
	}
	name := f.Name()
	f.Close()
	os.Remove(name)
	return true
}

func warnIfNoAutobackup(in install) {
	entries, err := os.ReadDir(in.path("data", "autobackup"))
	if err != nil || len(entries) == 0 {
		logf("WARNING: auto-backup does not appear to be configured (no files under data/autobackup).")
		logf("WARNING: configure it from the Omada web UI. Losing this data volume without a backup means losing your entire controller configuration.")
	}
}

// The app resolves ../properties and ../logs against its working directory,
// matching control.sh's -cwd lib convention, so it starts from lib/.
func javaCommand(in install, mongo mongoSetup, pages string, getenv func(string) string) (string, []string, error) {
	java, err := exec.LookPath("java")
	if jh := getenv("JAVA_HOME"); jh != "" {
		java, err = filepath.Join(jh, "bin", "java"), nil
	}
	if err != nil {
		return "", nil, fmt.Errorf("java not found: set JAVA_HOME or PATH")
	}
	if err := os.Chdir(in.path("lib")); err != nil {
		return "", nil, fmt.Errorf("could not cd to %s: %w", in.path("lib"), err)
	}
	cp := in.path("lib") + "/*:" + in.propDir()
	if pages != "" {
		// First, so it wins over the same pages in the vendor jars.
		cp = pages + ":" + cp
	}
	return java, []string{
		"java", "-cp", cp,
		"-server", "-XX:MaxHeapFreeRatio=60", "-XX:MinHeapFreeRatio=30",
		"-XX:+HeapDumpOnOutOfMemoryError", "-XX:HeapDumpPath=" + in.path("logs", "java_heapdump.hprof"),
		"-Djava.awt.headless=true", "-Djdk.lang.Process.launchMechanism=vfork",
		"-Domada.cluster.properties.file=" + mongo.clusterFile,
		"-Domada.cluster.node.id=" + mongo.node,
		mainClass,
	}, nil
}

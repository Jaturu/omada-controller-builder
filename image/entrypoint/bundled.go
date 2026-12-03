package main

import (
	"fmt"
	"net"
	"os"
	"os/exec"
	"os/signal"
	"syscall"
	"time"
)

// The vendor's own port for its embedded mongod, reachable only in the container.
const bundledURI = "mongodb://127.0.0.1:27217/omada"

// Omada's own shutdown waits up to a minute on its thread pools.
const (
	omadaStopTimeout = 90 * time.Second
	mongoStopTimeout = 30 * time.Second
)

// Runs mongod and the JVM as children. A stop signal stops the JVM first,
// then mongod, so the database always shuts down cleanly.
func runBundled(in install, java string, args, mongodArgs []string) error {
	sigs := make(chan os.Signal, 1)
	signal.Notify(sigs, syscall.SIGTERM, syscall.SIGINT)

	mongod := exec.Command(in.path("bin", "mongod"), mongodArgs...)
	mongod.Stdout, mongod.Stderr = os.Stdout, os.Stderr
	if err := os.MkdirAll(in.embeddedDB(), 0o775); err != nil {
		return err
	}
	if err := mongod.Start(); err != nil {
		return fmt.Errorf("could not start the bundled mongod: %w", err)
	}
	mongoDone := waitChan(mongod)

	if err := waitForPort("127.0.0.1:27217", mongoDone, sigs); err != nil {
		stop("mongod", mongod, mongoDone, mongoStopTimeout)
		return err
	}
	logf("starting Omada (bundled MongoDB)")
	jvm := exec.Command(java, args[1:]...)
	jvm.Stdout, jvm.Stderr = os.Stdout, os.Stderr
	if err := jvm.Start(); err != nil {
		stop("mongod", mongod, mongoDone, mongoStopTimeout)
		return fmt.Errorf("could not start java: %w", err)
	}
	jvmDone := waitChan(jvm)

	var result error
	select {
	case s := <-sigs:
		logf("received %s, stopping Omada, then MongoDB", s)
		stop("Omada", jvm, jvmDone, omadaStopTimeout)
	case err := <-jvmDone:
		result = fmt.Errorf("Omada exited: %v", err)
	case err := <-mongoDone:
		stop("Omada", jvm, jvmDone, omadaStopTimeout)
		return fmt.Errorf("the bundled mongod exited: %v, see logs/mongod.log", err)
	}
	stop("mongod", mongod, mongoDone, mongoStopTimeout)
	return result
}

func waitChan(c *exec.Cmd) chan error {
	done := make(chan error, 1)
	go func() { done <- c.Wait() }()
	return done
}

// SIGTERM, then SIGKILL after timeout.
func stop(name string, c *exec.Cmd, done chan error, timeout time.Duration) {
	_ = c.Process.Signal(syscall.SIGTERM)
	select {
	case err := <-done:
		logf("%s stopped (%v)", name, err)
	case <-time.After(timeout):
		logf("WARNING: %s did not stop within %s, killing it", name, timeout)
		_ = c.Process.Kill()
		<-done
	}
	// Later reads of done see the same result.
	done <- nil
}

func waitForPort(addr string, exited chan error, sigs chan os.Signal) error {
	deadline := time.Now().Add(2 * time.Minute)
	for time.Now().Before(deadline) {
		if conn, err := net.DialTimeout("tcp", addr, time.Second); err == nil {
			conn.Close()
			return nil
		}
		select {
		case err := <-exited:
			exited <- err
			return fmt.Errorf("the bundled mongod exited before accepting connections: %v, see logs/mongod.log", err)
		case s := <-sigs:
			return fmt.Errorf("received %s while waiting for the bundled mongod", s)
		case <-time.After(time.Second):
		}
	}
	return fmt.Errorf("the bundled mongod did not accept connections on %s within 2 minutes", addr)
}

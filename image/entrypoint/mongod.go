package main

import (
	"fmt"
	"os"
	"runtime"
	"slices"
	"strconv"
	"strings"
)

// MongoDB 8 needs AVX on amd64 and ARMv8.2-A on arm64. Any one of these
// arm64 features only exists from ARMv8.2-A on.
var armv82Features = []string{"fphp", "dcpop", "sha3", "sm3", "sm4", "asimddp", "sha512", "sve"}

// checkCPU reads one /proc/cpuinfo. A missing field passes, since the
// check must not block a start on a format it does not know.
func checkCPU(arch, cpuinfo string) error {
	var field, need string
	var want []string
	switch arch {
	case "amd64":
		field, need, want = "flags", "AVX", []string{"avx"}
	case "arm64":
		field, need, want = "Features", "ARMv8.2-A", armv82Features
	default:
		return nil
	}
	for _, line := range strings.Split(cpuinfo, "\n") {
		name, value, ok := strings.Cut(line, ":")
		if !ok || strings.TrimSpace(name) != field {
			continue
		}
		for _, f := range strings.Fields(value) {
			if slices.Contains(want, f) {
				return nil
			}
		}
		return fmt.Errorf("this CPU lacks %s, which the bundled MongoDB 8.0 needs. "+
			"Set MONGODB_URI to use an external MongoDB, or MONGODB_SKIP_CPU_CHECK=true if the check is wrong", need)
	}
	return nil
}

func cpuPreflight(getenv func(string) string) error {
	if getenv("MONGODB_SKIP_CPU_CHECK") == "true" {
		logf("WARNING: MONGODB_SKIP_CPU_CHECK=true, not checking the CPU for the bundled MongoDB")
		return nil
	}
	info, err := os.ReadFile("/proc/cpuinfo")
	if err != nil {
		return nil
	}
	return checkCPU(runtime.GOARCH, string(info))
}

// mongodArgs builds the bundled mongod's command line. MONGODB_CACHE_SIZE_GB
// caps the WiredTiger cache, which otherwise takes about half the memory.
func mongodArgs(in install, getenv func(string) string) ([]string, error) {
	args := []string{
		"--dbpath", in.embeddedDB(), "--bind_ip", "127.0.0.1", "--port", "27217",
		"--nounixsocket", "--logpath", in.path("logs", "mongod.log"), "--logappend",
	}
	size := getenv("MONGODB_CACHE_SIZE_GB")
	if size == "" {
		return args, nil
	}
	gb, err := strconv.ParseFloat(size, 64)
	if err != nil || gb < 0.25 {
		return nil, fmt.Errorf("MONGODB_CACHE_SIZE_GB=%q is not a number of GB of at least 0.25", size)
	}
	logf("bundled MongoDB cache capped at %s GB", size)
	return append(args, "--wiredTigerCacheSizeGB", strconv.FormatFloat(gb, 'f', -1, 64)), nil
}

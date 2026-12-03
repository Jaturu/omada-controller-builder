package main

import (
	"slices"
	"strings"
	"testing"
)

func TestCheckCPU(t *testing.T) {
	cases := []struct {
		name, arch, info string
		ok               bool
	}{
		{"amd64 with avx", "amd64", "processor\t: 0\nflags\t\t: fpu sse2 avx avx2\n", true},
		{"amd64 without avx", "amd64", "processor\t: 0\nflags\t\t: fpu sse2 sse4_2\n", false},
		{"arm64 8.2", "arm64", "processor\t: 0\nFeatures\t: fp asimd atomics fphp asimdhp\n", true},
		{"arm64 8.0", "arm64", "processor\t: 0\nFeatures\t: fp asimd evtstrm crc32\n", false},
		{"unknown format", "amd64", "nothing here\n", true},
		{"other arch", "riscv64", "isa\t: rv64\n", true},
	}
	for _, c := range cases {
		err := checkCPU(c.arch, c.info)
		if (err == nil) != c.ok {
			t.Errorf("%s: err = %v, want ok=%v", c.name, err, c.ok)
		}
		if err != nil && !strings.Contains(err.Error(), "MONGODB_URI") {
			t.Errorf("%s: error should point at MONGODB_URI: %v", c.name, err)
		}
	}
}

func TestMongodArgs(t *testing.T) {
	in := install{home: t.TempDir()}
	env := func(v string) func(string) string {
		return func(k string) string {
			if k == "MONGODB_CACHE_SIZE_GB" {
				return v
			}
			return ""
		}
	}
	args, err := mongodArgs(in, env(""))
	if err != nil || slices.Contains(args, "--wiredTigerCacheSizeGB") {
		t.Fatalf("no cache size: args=%v err=%v", args, err)
	}
	args, err = mongodArgs(in, env("0.5"))
	if err != nil || !slices.Contains(args, "--wiredTigerCacheSizeGB") || args[len(args)-1] != "0.5" {
		t.Fatalf("cache 0.5: args=%v err=%v", args, err)
	}
	for _, bad := range []string{"0.1", "half", "-1"} {
		if _, err := mongodArgs(in, env(bad)); err == nil {
			t.Errorf("MONGODB_CACHE_SIZE_GB=%s accepted", bad)
		}
	}
}

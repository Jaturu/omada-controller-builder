package main

import (
	"fmt"
	"os"
	"strconv"
	"strings"
)

// Omada's schema migrations only go forward, so an image older than the
// last version that ran against this volume must not start.
func versionGuard(in install) error {
	image, err := imageVersion(in)
	if err != nil {
		return err
	}
	b, err := os.ReadFile(in.versionMarker())
	if os.IsNotExist(err) {
		logf("first run against this data volume (no %s yet): version check skipped", in.versionMarker())
		return nil
	} else if err != nil {
		return err
	}
	last := strings.TrimSpace(string(b))
	if last == image {
		return nil
	}
	if compareVersions(image, last) < 0 {
		return fmt.Errorf("refusing to start: this image is Omada %s, but this data volume was last run with Omada %s. Downgrading risks corrupting the database. Use an image >= %s, or restore from backup", image, last, last)
	}
	// The vendor's installer refuses 6.4 on data that never ran 6.3.
	if compareVersions(image, "6.4") >= 0 && compareVersions(last, "6.3") < 0 {
		return fmt.Errorf("refusing to start: Omada %s cannot upgrade data last run with Omada %s directly. Run a 6.3 image against this data first, then this one", image, last)
	}
	logf("data volume will be upgraded from Omada %s to %s on this start", last, image)
	return nil
}

func imageVersion(in install) (string, error) {
	b, err := os.ReadFile(in.path("IMAGE_OMADA_VER.txt"))
	v := strings.TrimSpace(string(b))
	if err != nil || v == "" {
		return "", fmt.Errorf("missing %s, the image was not built correctly", in.path("IMAGE_OMADA_VER.txt"))
	}
	return v, nil
}

func recordStarted(in install) error {
	v, err := imageVersion(in)
	if err != nil {
		return err
	}
	return os.WriteFile(in.versionMarker(), []byte(v+"\n"), 0o664)
}

// Numeric comparison by dot-separated fields, missing fields count as 0.
// A non-numeric field compares as text, which Omada versions never need.
func compareVersions(a, b string) int {
	as, bs := strings.Split(a, "."), strings.Split(b, ".")
	for i := 0; i < max(len(as), len(bs)); i++ {
		x, y := "0", "0"
		if i < len(as) {
			x = as[i]
		}
		if i < len(bs) {
			y = bs[i]
		}
		xn, xerr := strconv.Atoi(x)
		yn, yerr := strconv.Atoi(y)
		switch {
		case xerr == nil && yerr == nil && xn != yn:
			if xn < yn {
				return -1
			}
			return 1
		case (xerr != nil || yerr != nil) && x != y:
			return strings.Compare(x, y)
		}
	}
	return 0
}

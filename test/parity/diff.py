#!/usr/bin/env python3
"""Compare two capture directories. Exit 0 when identical, 1 on divergence."""
import difflib
import pathlib
import sys


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: diff.py <dirA> <dirB>")
    dir_a, dir_b = (pathlib.Path(p) for p in sys.argv[1:3])
    files_a = {p.name for p in dir_a.glob("*.json")}
    files_b = {p.name for p in dir_b.glob("*.json")}

    failed = False
    for name in sorted(files_a | files_b):
        if name not in files_a or name not in files_b:
            print(f"DIFF {name}: present on only one side")
            failed = True
            continue
        text_a = (dir_a / name).read_text()
        text_b = (dir_b / name).read_text()
        if text_a == text_b:
            print(f"OK   {name}")
        else:
            failed = True
            print(f"DIFF {name}:")
            diff = difflib.unified_diff(
                text_a.splitlines(), text_b.splitlines(),
                fromfile=f"A/{name}", tofile=f"B/{name}", lineterm="",
            )
            for line in list(diff)[:60]:
                print(f"  {line}")

    print("PARITY: " + ("FAIL" if failed else "PASS"))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

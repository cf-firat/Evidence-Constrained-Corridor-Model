"""Check staged file integrity and compare an independent model rerun."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def compare_csv(a,b):
    with a.open(encoding="utf-8-sig",newline="") as fa, b.open(encoding="utf-8-sig",newline="") as fb:
        aa, bb = list(csv.reader(fa)), list(csv.reader(fb))
    if not aa or not bb or aa[0] != bb[0] or len(aa) != len(bb):
        return False
    for r,s in zip(aa[1:],bb[1:]):
        if len(r) != len(s):
            return False
        for x,y in zip(r,s):
            if x == y:
                continue
            try:
                u,v = float(x),float(y)
                if (math.isnan(u) and math.isnan(v)) or math.isclose(u,v,rel_tol=1e-9,abs_tol=1e-7):
                    continue
            except ValueError:
                pass
            return False
    return True

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest",action="store_true")
    parser.add_argument("--results",type=Path)
    args=parser.parse_args()
    if not (args.manifest or args.results):
        parser.error("Specify --manifest and/or --results PATH")
    failures=0
    if args.manifest:
        for line in (ROOT/"SHA256SUMS.txt").read_text().splitlines():
            expected, name=line.split("  ",1)
            p=ROOT/name
            ok=p.is_file() and digest(p)==expected
            print("OK" if ok else "FAIL",name)
            failures+=not ok
    if args.results:
        reference=ROOT/"results"
        for ref in sorted(reference.iterdir()):
            p=args.results/ref.name
            if not p.is_file():
                print("FAIL missing",ref.name)
                failures+=1
            elif digest(ref)==digest(p):
                print("EXACT",ref.name)
            elif ref.suffix==".csv" and compare_csv(ref,p):
                print("NUMERIC MATCH",ref.name)
            elif ref.suffix==".json" and json.loads(ref.read_text())==json.loads(p.read_text()):
                print("JSON MATCH",ref.name)
            elif ref.suffix==".png":
                print("RENDER DIFF: manually inspect",ref.name)
            else:
                print("FAIL",ref.name)
                failures+=1
    raise SystemExit(bool(failures))

if __name__=="__main__":
    main()

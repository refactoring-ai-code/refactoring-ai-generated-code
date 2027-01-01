"""Offline F15-HANDIN evidence walkthrough. No model, network or product writes."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def receipt(path, expected):
    raw = (ROOT / path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise SystemExit(f"Unexpected receipt bytes at {path}. Check the hand-in revision.")
    return json.loads(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, help="Optional operator copy of the selected mixed ZIP")
    parser.add_argument("--original", action="store_true", help="Show #35 before #160")
    args = parser.parse_args()
    local = receipt("tests/e2e/f15-p0/local-35.json",
                    "c4b188215284e472adf8012b54fcc2bfc934de31aea0eb03835388d73f880ba7")
    original = receipt("tests/e2e/f15-p0/mixed-35.json",
                       "ec09b802138b623798a3c0ba813b02bac8c166ec6feb19286e0bbeefb2faa03c")
    cloud = receipt("results/cloud155.json",
                    "13c3763235291ae3b50a1895bf83868cb80a56e461d2176d82c98d35c1e37faa")
    print("Recorded runs only. Test owner at both gates. No new execution or approval.")
    print("Single-language uploads | jobs | verdict | input and ZIP identifiers")
    for row in local["runs"]:
        print(row["language"], row["jobs"], row["verdict"], row["source"], row["zip"])
    print("Python fixture walkthrough (test_f15_product.py, synthetic proposals)")
    print("Upload -> Ruff E712 in normalize -> owner selects finding -> unit diff")
    print("Reject regression -> remove redundant == True -> frozen tests -> owner selects patch")
    print("Fresh combined check -> owner ZIP. See the separate mixed run below.")
    mixed = original if args.original else cloud["post_security_baseline"]
    print("Mixed profile", "#35" if args.original else "after #160", mixed["run_id"])
    print("1. Inventory", mixed["inventory"], [k or "." for k in mixed["components"]])
    print("2. Scan", mixed["security"], len(mixed["existing_findings"]), "existing findings")
    print("3. Select", mixed["first"])
    print("4. Reviewed ui/Score.tsx only. Subject", mixed["subject"])
    print("5. Go/C++, .NET/Go and React/Python checks", mixed["boundaries"])
    print("6. Approve and revalidate", mixed["second"])
    print("7. Match ZIP, HTML, PDF and history to", mixed["zip_artifact_id"])
    if args.zip:
        with args.zip.open("rb") as stream:
            actual = "artifact:" + hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != mixed["zip_artifact_id"]:
            raise SystemExit("ZIP mismatch. Do not deliver.")
        print("Operator ZIP bytes match the selected record.")
    else:
        print("No ZIP supplied. Only the public receipt bytes were checked.")
    runs = cloud["runs"]
    print("Cloud history | validated", sum(len(r["validated"]) for r in runs),
          "| failed", sum(len(r["failures"]) for r in runs),
          "| calls", len(cloud["requests"]), "| tokens", sum(r["total"] for r in cloud["requests"]))


if __name__ == "__main__":
    main()

"""Run the human-reviewed sermon regression gate against a frozen holdout."""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.evaluation.sermon_regression import compare

def load_jsonl(paths):
    return [json.loads(line) for path in paths
            for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

def main():
    p = argparse.ArgumentParser()
    for name in ("baseline", "candidate", "baseline-reviews", "candidate-reviews"):
        p.add_argument("--" + name, nargs="+", type=Path, required=True)
    p.add_argument("--holdout", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    report = compare(load_jsonl(args.baseline), load_jsonl(args.candidate),
                     load_jsonl(args.baseline_reviews), load_jsonl(args.candidate_reviews),
                     json.loads(args.holdout.read_text(encoding="utf-8")))
    with open(args.output, "x", encoding="utf-8",
              opener=lambda path, flags: os.open(path, flags, 0o600)) as fp:
        json.dump(report, fp, ensure_ascii=False, indent=2)
        fp.write("\n")
    print(report["status"])
    return 0 if report["status"] == "eligible_for_manual_review" else 1

if __name__ == "__main__":
    raise SystemExit(main())

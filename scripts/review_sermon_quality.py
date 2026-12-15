"""Create review records and summarize local JSONL experiment results."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.evaluation.sermon_quality_review import identity, review, summarize

def load(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]

def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("review")
    r.add_argument("--run", type=Path, required=True)
    r.add_argument("--case-id", required=True)
    r.add_argument("--assessment", type=Path, required=True)
    r.add_argument("--output", type=Path, required=True)
    s = sub.add_parser("summary")
    s.add_argument("--runs", type=Path, nargs="+", required=True)
    s.add_argument("--reviews", type=Path, nargs="*", default=[])
    args = p.parse_args()
    if args.command == "review":
        rows = [row for row in load(args.run) if row["case_id"] == args.case_id]
        if len(rows) != 1:
            p.error("Expected exactly one matching generation")
        assessment = json.loads(args.assessment.read_text(encoding="utf-8"))
        result = review(rows[0], **assessment)
        with args.output.open("x", encoding="utf-8") as fp:
            fp.write(json.dumps(result, ensure_ascii=False) + "\n")
        print(identity(rows[0]))
    else:
        print(json.dumps(summarize([row for path in args.runs for row in load(path)],
                                   [row for path in args.reviews for row in load(path)]),
                         ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()

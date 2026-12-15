"""Export approved sermon correction examples locally; never uploads data."""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.evaluation.sermon_training_export import export_examples

def load_jsonl(paths):
    return [json.loads(line) for path in paths
            for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", nargs="+", type=Path, required=True)
    parser.add_argument("--reviews", nargs="+", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--approvals", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    examples = export_examples(load_jsonl(args.runs), load_jsonl(args.reviews),
        json.loads(args.registry.read_text(encoding="utf-8")),
        json.loads(args.approvals.read_text(encoding="utf-8")))
    if not examples:
        parser.error("No approved training examples")
    with open(args.output, "x", encoding="utf-8",
              opener=lambda path, flags: os.open(path, flags, 0o600)) as fp:
        for example in examples:
            fp.write(json.dumps(example, ensure_ascii=False) + "\n")
    print(f"Exported {len(examples)} approved correction records locally")

if __name__ == "__main__":
    main()

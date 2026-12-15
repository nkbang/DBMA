"""Local-only preflight and sequential benchmark matrix; no model downloads."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
MODES = ("local", "rag", "rag_policy", "production_service", "passage_pipeline")

def preflight(model, judge, passage, limit):
    host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
    if "://" not in host:
        host = "http://" + host
    parsed = urlparse(host)
    if parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("Local Ollama endpoint required")
    with urlopen(host.rstrip("/") + "/api/tags", timeout=10) as response:
        models = json.load(response)["models"]
    def resolve(name):
        matches = [m for m in models if m.get("name") in (name, name + ":latest")]
        if len(matches) != 1 or not matches[0].get("digest"):
            raise ValueError("Installed model not uniquely identified: " + name)
        return matches[0]["digest"]
    digest = resolve(model)
    judge_digest = resolve(judge) if judge else None
    if judge_digest == digest:
        raise ValueError("Judge and generator have identical model digest")
    cases = json.loads(passage.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or len(cases) < limit:
        raise ValueError("Insufficient passage cases")
    ids = set()
    for case in cases:
        if not isinstance(case, dict) or any(not isinstance(case.get(k), str)
                or not case[k].strip() for k in ("id", "reference", "scripture", "context")):
            raise ValueError("Invalid passage fixture")
        if case["id"] in ids:
            raise ValueError("Duplicate case identifier")
        ids.add(case["id"])
    revision = subprocess.check_output(["git","rev-parse","HEAD"], cwd=ROOT, text=True).strip()
    if subprocess.check_output(["git","status","--porcelain","--untracked-files=no"],
                               cwd=ROOT, text=True).strip():
        raise ValueError("Tracked working tree is dirty")
    return {"revision":revision, "model":model, "model_digest":digest,
            "judge_model":judge, "judge_digest":judge_digest,
            "passage_sha256":hashlib.sha256(passage.read_bytes()).hexdigest(),
            "case_ids":[c["id"] for c in cases[:limit]]}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--judge-model")
    p.add_argument("--passage-file", type=Path, required=True)
    p.add_argument("--limit", type=int, default=1)
    p.add_argument("--context", type=int, default=65536)
    p.add_argument("--k", type=int, default=20)
    p.add_argument("--execute", action="store_true")
    p.add_argument("--report", type=Path)
    args = p.parse_args()
    if min(args.limit,args.context,args.k)<1:
        p.error("Positive parameters required")
    if args.execute and not args.report:
        p.error("--report required for execution")
    passage = args.passage_file.resolve()
    report = preflight(args.model,args.judge_model,passage,args.limit)
    report.update(context=args.context,k=args.k,results=[])
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if not args.execute:
        return 0
    with open(args.report,"x",encoding="utf-8",
              opener=lambda path,flags: os.open(path,flags,0o600)) as fp:
        fp.write(json.dumps({"preflight":report},ensure_ascii=False)+"\n")
        fp.flush()
        for mode in MODES:
            current = preflight(args.model,args.judge_model,passage,args.limit)
            if any(current[k]!=report[k] for k in current):
                raise RuntimeError("Experiment inputs changed")
            command = [sys.executable,"-u","scripts/run_sermon_quality_baseline.py",
                       "--model",args.model,"--passage-file",str(passage),
                       "--mode",mode,"--limit",str(args.limit),"--context",str(args.context),
                       "--k",str(args.k)]
            if args.judge_model:
                command += ["--judge-model",args.judge_model]
            result = subprocess.run(command,cwd=ROOT,text=True,stdout=subprocess.PIPE,
                                    stderr=None)
            print(result.stdout, end="", flush=True)
            lines = result.stdout.strip().splitlines()
            output = lines[-1] if lines and lines[-1].endswith(".jsonl") else None
            entry = {"mode":mode,"exit_code":result.returncode,"output":output}
            fp.write(json.dumps(entry,ensure_ascii=False)+"\n")
            fp.flush()
            if result.returncode != 0 or output is None:
                return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

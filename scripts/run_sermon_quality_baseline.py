"""Opt-in full sermon baseline using the existing DBMA retrieval and Ollama.
No production UI or corpus writes. Run from the repository root.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.evaluation.sermon_homiletical_policy import POLICY, VERSION

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--judge-model", help="Optional distinct local diagnostic model")
    parser.add_argument("--guided-revision", action="store_true", help="Preserve a separately evaluated revision candidate")
    parser.add_argument("--passage-file", type=Path, required=True,
                        help="Local UTF-8 JSON array: id, reference, scripture, context")
    parser.add_argument("--mode", choices=["local", "rag", "rag_policy", "production_service", "passage_pipeline"], required=True)
    parser.add_argument("--k", type=int, default=20)
    parser.add_argument("--context", type=int, default=65536)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.guided_revision and (not args.judge_model or args.mode != "passage_pipeline"):
        parser.error("Guided revision requires passage_pipeline and a distinct judge")
    if args.judge_model and args.judge_model.strip() == args.model.strip():
        parser.error("Judge model must differ from generator")
    if args.k < 1 or args.context < 1 or (args.limit is not None and args.limit < 1):
        parser.error("Positive limits required")
    cases = json.loads(args.passage_file.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not cases:
        parser.error("A nonempty JSON case array is required")
    seen = set()
    for case in cases:
        if not isinstance(case, dict) or any(
            not isinstance(case.get(k), str) or not case[k].strip()
            for k in ("id", "reference", "scripture", "context")
        ):
            parser.error("Each case requires nonempty id, reference, scripture, context")
        if case["id"] in seen:
            parser.error("Duplicate case id")
        seen.add(case["id"])
    import ollama
    from core.evaluation.sermon_independent_judge import evaluate
    from core.evaluation.sermon_evidence_manifest import evidence_manifest
    from core.evaluation.sermon_citation_audit import citation_report, revision_report
    from core.evaluation.sermon_passage_pipeline import run_pipeline
    from core.evaluation.sermon_repetition import repetition_report
    from core.evaluation.sermon_semantic_review import inspect_sermon
    from core.evaluation.sermon_source_overlap import compare_sources
    from core.evaluation.sermon_guided_revision import revise_once
    from core.generation import (_format_sermon_context, SermonDraftService,
                                 _detect_script_contamination, _detect_latin_contamination)
    from core.retrieval import QueryProcessor
    processor = QueryProcessor() if args.mode != "local" else None
    service = SermonDraftService() if args.mode == "production_service" else None
    out_dir = Path("output/eval")
    out_dir.mkdir(parents=True, exist_ok=True)
    # Evidence contains local corpus excerpts; never commit run files.
    out = out_dir / f"sermon_quality_{uuid.uuid4().hex}.jsonl"
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    failures = 0
    with open(out, "x", encoding="utf-8", opener=lambda path, flags: __import__("os").open(path, flags, 0o600)) as fp:
        for case in cases[:args.limit]:
            started = time.monotonic()
            row = {"case_id": case["id"], "model": args.model, "mode": args.mode,
                   "revision": revision, "k": args.k, "context_size": args.context,
                   "temperature": 0.1, "seed": 42,
                   "timestamp": datetime.now(timezone.utc).isoformat(),
                   "case_sha256": hashlib.sha256(json.dumps(case, sort_keys=True,
                       ensure_ascii=False).encode()).hexdigest(), "status": "error"}
            try:
                materials = ""
                if processor:
                    response = processor.process(case["reference"], query_id=case["id"], k=args.k)
                    candidates = response.top_k_results
                    if not candidates:
                        raise RuntimeError("No retrieved evidence")
                    # Match the existing formatter and production service limit.
                    candidates = candidates[:15]
                    materials = _format_sermon_context(candidates, max_items=15)
                    row["material_count"] = len(candidates)
                    row["evidence_manifest"] = evidence_manifest(candidates)
                    row["candidate_ids"] = [entry["tsu_id"] for entry in row["evidence_manifest"]]
                prompt = ("다음 성경 본문으로 한국어 성인 회중을 위한 약 30분 설교문을 작성하라. "
                          "확인되지 않은 인용이나 사실을 만들지 마라.\n"
                          + (POLICY if args.mode == "rag_policy" else "")
                          + "\n본문: " + case["reference"] + "\n" + case["scripture"]
                          + "\n문맥: " + case["context"] + "\n참고 자료:\n" + materials)
                row["prompt_sha256"] = hashlib.sha256(prompt.encode()).hexdigest()
                row["evidence_sha256"] = hashlib.sha256(materials.encode()).hexdigest()
                if service:
                    # Existing service path, not a replay of the interactive UI.
                    row["seed"] = None
                    row["context_size"] = None
                    row["prompt_sha256"] = None
                    row["sermon_format"] = "강해설교"
                    source = case["reference"] + "\n" + case["scripture"] + "\n" + case["context"]
                    outline, error = service.generate_outline(
                        source, candidates, sermon_format="강해설교",
                        gen_model=args.model, temperature=0.1)
                    if error or not outline.points:
                        raise RuntimeError(error or "Empty outline")
                    parts = [outline.title, outline.introduction]
                    for point in outline.points:
                        text, error, guard = service.expand_point(
                            point, source, candidates, sermon_format="강해설교",
                            gen_model=args.model, temperature=0.1)
                        if error or not text.strip():
                            raise RuntimeError(error or "Empty expansion")
                        parts.append(text)
                    parts.append(outline.conclusion)
                    generated = "\n\n".join(parts)
                    result = {}
                elif args.mode == "passage_pipeline":
                    row["prompt_sha256"] = None
                    row["stages"] = {}
                    row["stage_metrics"] = []
                    def generate_stage(stage_prompt):
                        response = ollama.generate(
                            model=args.model, prompt=stage_prompt,
                            options={"temperature": 0.1, "seed": 42, "num_ctx": args.context})
                        row["stage_metrics"].append({
                            "prompt_sha256": hashlib.sha256(stage_prompt.encode()).hexdigest(),
                            "prompt_eval_count": response.get("prompt_eval_count"),
                            "eval_count": response.get("eval_count"),
                            "total_duration": response.get("total_duration"),
                            "done_reason": response.get("done_reason")})
                        if response.get("done_reason") == "length":
                            raise RuntimeError("Stage output truncated")
                        return response["response"]
                    pipeline = run_pipeline(case, materials, generate_stage, trace=row["stages"])
                    generated = pipeline["generated_text"]
                    row["audit"] = pipeline["audit"]
                    row["revision_diagnostics"] = revision_report(
                        row["stages"]["draft"], generated, row["material_count"])
                    result = {}
                else:
                    result = ollama.generate(model=args.model, prompt=prompt,
                        options={"temperature": 0.1, "seed": 42, "num_ctx": args.context})
                    if result.get("done_reason") == "length":
                        raise RuntimeError("Generation output truncated")
                    generated = result["response"]
                if not isinstance(generated, str) or not generated.strip():
                    raise RuntimeError("Empty generation")
                row["generation_policy_version"] = VERSION if args.mode in ("rag_policy", "passage_pipeline") else None
                row["language_diagnostics"] = {
                    "script": _detect_script_contamination(generated),
                    "latin": _detect_latin_contamination(generated, case["scripture"] + "\n" + case["context"] + "\n" + materials),
                    "human_verification_required": True}
                row["repetition_diagnostics"] = repetition_report(generated)
                row["source_overlap"] = compare_sources(generated, [
                    {"id": str(item["label"]) + ":" + item["tsu_id"], "text": item["content"]}
                    for item in row.get("evidence_manifest", [])])
                row["citation_diagnostics"] = citation_report(generated, row.get("material_count", 0))
                row.update(status="pending_review", generated_text=generated,
                           prompt_eval_count=result.get("prompt_eval_count"),
                           eval_count=result.get("eval_count"),
                           total_duration=result.get("total_duration"))
                if args.judge_model:
                    row["judge_model"] = args.judge_model
                    row["judge_diagnostics"] = {}
                    def judge_generate(judge_prompt):
                        response = ollama.generate(model=args.judge_model, prompt=judge_prompt,
                            format="json", options={"temperature": 0.0, "seed": 42, "num_ctx": args.context})
                        if response.get("done_reason") == "length":
                            raise RuntimeError("Judge output truncated")
                        return response["response"]
                    variants = {"final": generated}
                    if args.mode == "passage_pipeline":
                        variants["draft"] = row["stages"]["draft"]
                    for variant, text in variants.items():
                        try:
                            row["judge_diagnostics"][variant] = evaluate(
                                case, materials, text, judge_generate,
                                generator_model=args.model, judge_model=args.judge_model)
                        except Exception as exc:
                            row["judge_diagnostics"][variant] = {"status": "error", "error": str(exc)}
                    try:
                        row["semantic_diagnostics"] = inspect_sermon(case, materials, generated, judge_generate)
                    except Exception as exc:
                        row["semantic_diagnostics"] = {"status": "error", "error": str(exc)}
                        failures += 1
                    if args.guided_revision:
                        try:
                            revision_result = revise_once(case, materials, generated, generate_stage, judge_generate)
                            row["guided_revision"] = revision_result
                            candidate = revision_result["candidate"]
                            if candidate is not None:
                                row["guided_revision_score"] = evaluate(case, materials, candidate, judge_generate,
                                    generator_model=args.model, judge_model=args.judge_model)
                                row["guided_revision_citations"] = citation_report(candidate, row["material_count"])
                        except Exception as exc:
                            row["guided_revision_error"] = str(exc)
                            failures += 1
                    diagnostics = row["judge_diagnostics"]
                    if any(d["status"] == "error" for d in diagnostics.values()):
                        failures += 1
                    if "draft" in diagnostics and all("score" in d for d in diagnostics.values()):
                        row["model_score_delta"] = diagnostics["final"]["score"] - diagnostics["draft"]["score"]
                        row["quality_improvement_verified"] = False
            except Exception as exc:
                failures += 1
                row["error"] = str(exc)
            row["elapsed_seconds"] = round(time.monotonic() - started, 3)
            fp.write(json.dumps(row, ensure_ascii=False) + "\n")
            fp.flush()
            print(case["id"], row["status"], flush=True)
    print(out)
    return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main())

# DBMA Sermon Engine — Local Validation Runbook (Sprints 22–24)

Status: protocol only; no local inference results or release approval.
Branch: feat/sermon-quality-baseline / PR #129.
Keep all Bible text, licensed corpus excerpts, model outputs and reviews local. Never add these to Git.

## 1. Workbench handoff
Inspect git status and local branches first. Do not reset, stash, overwrite or switch a dirty worktree automatically. Fetch the experimental branch and use a separate worktree only after inspecting local configuration and corpus paths. Run from the experimental repository root using the existing Python 3.11 environment. Verify the exact installed Ollama model name and local endpoint. Do not download models automatically.

Run the repository validation pipeline and targeted tests before inference:
    python -m pytest tests/test_sermon_quality_rubric.py tests/test_sermon_quality_review.py tests/test_sermon_passage_pipeline.py tests/test_sermon_evidence_and_judge.py tests/test_sermon_training_export.py tests/test_sermon_regression.py tests/test_sermon_quality_matrix.py tests/test_sermon_homiletical_policy.py tests/test_sermon_semantic_revision.py -q

## 2. Authorized local pilot fixture
Create a private UTF-8 JSON array outside version control with one object:
- id: PILOT-PHIL-4-10-20
- reference: Philippians 4:10–20 (Korean reference acceptable)
- scripture: authorized Bible text of the complete passage
- context: verified literary context, with version/source identification
Do not include the preferred sermon or target answer in the input. Reserve this pilot for development, not the independent holdout.

## 3. Preflight and smoke test
From the repository root, with activated Python environment:
    umask 077
    mkdir -p output/eval
    python scripts/run_sermon_quality_matrix.py --model qwen3.6:35b-DBMAcode-Cline --passage-file /absolute/private/passages.json --limit 1
Check model digest, revision and case hash. Verify retrieval uses the intended corpus and no external service. Inspect git check-ignore output/eval/ before inference; use private storage or exclude it locally if not ignored.
Then:
    python scripts/run_sermon_quality_matrix.py --model qwen3.6:35b-DBMAcode-Cline --passage-file /absolute/private/passages.json --limit 1 --execute --report output/eval/smoke_matrix.jsonl
Use a fresh report name on retries. Optional distinct installed judge via --judge-model. Preserve failures, do not cherry-pick successful runs. Production_service uses different internal settings; do not claim identical sampling/context.

## 4. Optional guided revision
After the base matrix, run passage_pipeline separately with --guided-revision and --judge-model set to a distinct installed local model. Keep original and candidate separate. A model verdict is diagnostic only.

## 5. Human evaluation and optimization (Sprint 23)
Review anonymized outputs against the nine rubric dimensions. Record exact original-source verification, contextual cross-reference support, theological errors, new insight, actual read-aloud duration, editing time and adoption. Compare paired cases; report failures in denominator. Report total latency, stage tokens and duration where captured; missing metrics remain missing.
Tune one variable at a time on development cases. Do not train on the independent holdout. Use explicit approval for any local training example; do not start LoRA merely because the exporter exists.

## 6. Release gate (Sprint 24)
Freeze reviewed holdout case hashes and passage-group split registry before final comparison. Use scripts/check_sermon_regression.py with baseline/candidate runs and corresponding human reviews. Eligibility is not automatic release.
Require latest CI success, complete holdout pairs, original-source review, no fatal errors, practical pastoral review, and explicit owner approval. Keep main unchanged until approved.
Record measured results and blockers in SERMON_ENGINE_DEVELOPMENT_LOG.md; only publish aggregate nonprivate metrics.

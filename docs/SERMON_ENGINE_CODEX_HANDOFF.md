# Codex handoff — DBMA sermon engine, Sprints 1–24
User-authorized transfer of development responsibility from C1 to Co (Codex), with Cline/local Ollama cooperation. This document is a handoff, not evidence of local execution or a release approval.

## Start here
- Repository nkbang/DBMA; experimental branch feat/sermon-quality-baseline; draft PR #129. Preserve main and all local uncommitted changes.
- Read docs/SERMON_ENGINE_DEVELOPMENT_LOG.md and docs/SERMON_ENGINE_LOCAL_VALIDATION.md; inspect git log and diff against main.
- Locate authoritative DBMA-PB-001 locally (reported v1.0.1; planned v1.0.11 audit revision). Do not assume the document is present remotely or replace it.
- Use the existing local Python 3.11 environment and installed models. Verify actual settings, corpus paths, retrieval assets and available compute before executing. Avoid external inference, unnecessary paid services and automatic model downloads.
- Owner has authorized continuation through Sprint 24 without repeated approval for routine implementation and tests. Production merge, model replacement, destructive worktree changes and publishing private material remain outside this authorization.

## Product intent
Deliver useful, original, text-driven sermons rather than generic AI summaries. One governing message derived from the passage's literary/historical context; Scripture supports Scripture through contextually valid cross-references. No forced points or topical proof-text stitching. Direct quotation of other sermons only when indispensable, with accountable citation. Research depth, nonredundant insight, pastoral relevance, natural Korean, conservative Scripture-centered Baptist theology. Every substantive scholarly claim must be traceable to an original source; distinguish fact, interpretation, inference and application. Abstain when evidence is lacking. Do not equate model self-review, exact overlap screening or citation label validity with truth or originality. Preserve the user's own sermon/document assets locally.

## Current code map
- core/evaluation/sermon_quality_rubric.py, sermon_quality_review.py, sermon_quality_diagnostics.py: 9-axis 100-point rubric, fatal errors, human approval, correction and summary.
- sermon_passage_pipeline.py, sermon_homiletical_policy.py: five-stage passage-centered generation and DHS-draft-1 policy.
- sermon_evidence_manifest.py, sermon_citation_audit.py: TSU provenance and structural citation checks.
- sermon_independent_judge.py, sermon_semantic_review.py: model-only scores and excerpt-anchored diagnostics.
- sermon_repetition.py, sermon_source_overlap.py: surface repetition and phrase overlap; thresholds experimental.
- sermon_guided_revision.py: one bounded additional correction candidate, no auto-adoption.
- sermon_training_export.py: explicit final-text approval, train/dev/holdout registry and permission.
- sermon_regression.py: paired holdout gate; no auto-release.
- scripts/run_sermon_quality_baseline.py, run_sermon_quality_matrix.py, review_sermon_quality.py, export_sermon_training.py, check_sermon_regression.py: experimental CLIs.
- benchmarks/sermon_quality/candidate_cases_v1.json: 24 unapproved candidate references, not runnable or frozen fixtures.
- Nine test modules listed in local validation runbook; 53 authored cases reported, 37 individually confirmed through earlier CI.

## Verified checkpoint
CI #134 (run 49470082622): 3732 passed, 23 skipped, 17 warnings. This predates later policy/semantic modules. CI #151 (49472149615) was in progress at last check; retrieve current status and logs. No local real generation, training, or pastoral adoption has been measured in this session. Existing production UI was not replaced. All changes remain on experimental branch.

## Required continuation
1. Audit branch and local assets, reconcile actual parent specification, check latest CI and run all tests; fix failures before adding features.
2. Audit runner for privacy, failed-attempt accounting, local endpoint enforcement, model/corpus identity, evidence consistency, context/truncation, generation metrics, and original/candidate review linkage. Ensure training export does not silently omit approvals or conflate edited and original text. Guided candidate currently has separate model diagnostics but no complete human-review integration. Do not overstate semantic verification.
3. Verify source/translation rights and prepare private Philippians 4:10–20 pilot fixture; do not include target answer. Keep pilot in dev, not holdout. Run preflight, then five-mode matrix; retain all failures. Compare local, rag, rag_policy, production_service, passage_pipeline. Existing production service uses different settings; report confounders. Freeze retrieval evidence or document changes across modes.
4. Evaluate anonymized outputs with human rubric, original-source checks, contextual cross-references, information value, actual read-aloud duration, editing time and adoption. Compare guided revision separately. Record latency and token metrics. No invented results.
5. Tune one variable at a time, use dev cases, approve training examples explicitly, decide whether LoRA is warranted only after measurement. Keep holdout isolated by reviewed passage groups including overlapping/parallel passages.
6. Freeze and execute independent holdout; run regression gate, verify no fatal errors, evaluate practical pastoral value and compare against online AI using comparable conditions without disclosing private assets. Require explicit owner release approval.
7. Maintain append-only development log entries with commit, evidence, status, blocker and next action. Distinguish IMPLEMENTED/TESTED/MEASURED/BLOCKED. Sprint 22–24 are NOT complete until actual local measurements, optimization and pastoral verification exist.

## First Codex action
Read-only local inventory and git status, then obtain current PR/CI status and report blockers. Continue all feasible work in order; do not stop for approval of each routine commit. Do not claim session transfer or local execution merely from this document.

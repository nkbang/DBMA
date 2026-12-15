# DBMA Sermon Engine Development Log

Status: experimental / PR #129 / no production merge.
Date: 2026-12-14 (America/Chicago).
Parent standard: DBMA-PB-001 v1.0.1. Full local audit and planned v1.0.11 revision remain pending; this log does not replace that standard.

## Working rules
- Record each substantive change, commit, test evidence, decision, blocker and next action.
- Distinguish IMPLEMENTED, TESTED, MEASURED, BLOCKED and PROPOSED.
- Never equate mocked tests with actual Ollama sermon quality.
- Preserve local corpus privacy; never commit private evidence or generated sermons.
- C1 / Co / Cline: read this log and current branch history before modifying shared code.
- No merge or release before required verification and explicit approval.

## Retrospective checkpoint (Sprints 1–12)
| Area | Evidence | State |
|---|---|---|
| Rubric and human review | 719ab487, 86723dd7 | TESTED |
| Passage-led composition | e88af93, 5564779 | TESTED for mocked pipeline |
| Citation diagnostics | fd2fb51, 69d521b | TESTED for structural checks |
| TSU evidence manifest | 0be2193, 3cad689 | IMPLEMENTED |
| Independent judge | 1dcaf29, dbb6dfa | IMPLEMENTED |
| Training export | ef8540d, 27260c3 | IMPLEMENTED |
| Holdout regression | c079ad2, 6b24ce7 | IMPLEMENTED |
| Matrix runner | 74a19ac, 66dd4d6 | IMPLEMENTED |

CI Run #123: 3711 passed, 23 skipped, 17 warnings; 16 sermon-specific tests confirmed from logs. Later commits require separate verification. 41 test cases authored by Sprint 12; not all confirmed passing. Actual local generation: no measured runs confirmed.

## Sprint 13–14: requirements reconciliation
User approved integration of passage-led original composition, contextual cross-references, single central message, no forced outline, restrained direct quotations, research depth, useful nonrepetitive knowledge, Korean language integrity and source accountability.
Parent baseline revision is BLOCKED pending local inventory. Do not invent or supersede missing authoritative documents.
First integration case: Philippians 4:10–20; adult Korean congregation, approximately 30 minutes; compare actual outputs under documented conditions, including perspective change and measured read-aloud duration.
Next: inspect existing language/repetition guards; unify experimental policy; test; check latest CI; prepare authorized local fixture; execute local pilot.

## Sprints 15–16: shared homiletical policy and language diagnostics
- IMPLEMENTED: DHS-draft-1 policy module (5e7af1c).
- IMPLEMENTED: passage pipeline and independent judge share review policy (8c5197a, 08953d9).
- IMPLEMENTED: benchmark runner records policy version and reuses existing script/Latin contamination detectors (094c170).
- Preserve baseline generation prompts for local, rag and production_service modes. Language diagnostics are observational across modes, not an automatic approval gate.
- BLOCKED/UNVERIFIED: new integration tests, latest CI confirmation, automatic correction, semantic repetition, contextual cross-reference verification, originality comparison and local Philippians 4:10–20 experiment.
- Next: test common policy integration and language diagnostics before implementing additional semantic checks.

## Sprint 17: surface repetition integration
- IMPLEMENTED: exact repetition diagnostic (2a242e2), benchmark integration across all five modes (ad383d4).
- IMPLEMENTED: three tests covering shared policy and surface repetition (ec3c034); execution not yet confirmed.
- Decision: preserve original sermon text; repeated short expressions excluded by preliminary 20-character threshold, not empirically calibrated. Surface repetition is not semantic duplication or low knowledge value.
- Next: verify CI; develop structured semantic review with traceable evidence; local pilot remains blocked by local environment access and authorized passage fixture.

## Sprints 18–21: semantic diagnostics, overlap screening, bounded revision
- IMPLEMENTED: structured model findings with verbatim sermon excerpt validation (15616df); runner integration and direct-generation truncation rejection (1fa4aa6).
- IMPLEMENTED: exact phrase overlap against supplied sources (e880c90), retrieval TSU integration (d3b8408). No plagiarism verdict or corpus-wide originality guarantee. Twelve-token window is preliminary.
- IMPLEMENTED: bounded guided revision (2e76d5d), optional runner integration retaining original and separate candidate (ae56469). No automatic adoption.
- IMPLEMENTED: nine semantic/overlap/revision tests (2e44443). Latest CI #151 in progress at check; no new pass claim.
- TESTED: CI #134 completed successfully, 3732 passed, 23 skipped, 17 warnings; 37 feature tests confirmed through Sprint 10.
- BLOCKED: local corpus access and Ollama real inference, authorized passage fixture, actual pastoral adoption and model optimization. No production merge.

## Sprints 22–24: Codex handoff
- PROTOCOL: local validation runbook (f6ae342); no inference or training results claimed.
- HANDOFF: owner requested full transfer to Codex; repository handoff document created (fa2fcca). Direct Codex session launch not available from the current chat. Codex must open the local repository and read the handoff.
- Next: local read-only inventory, latest CI, defect audit, pilot, optimization, holdout and pastoral validation. No production merge without owner approval.

## Sprint 21 verification checkpoint / Sprint 22–24 handoff
- TESTED: CI Run #151 (49472149615), job 152294889093, source commit 2e44443: 3748 passed, 23 skipped, 17 warnings in 134.12s. All 53 authored feature test cases accounted for across confirmed CI results; 16 additional cases confirmed in this run (matrix 4, policy 3, semantic revision 9).
- IMPLEMENTED: local validation and release handoff document (f6ae342).
- AUDIT: matrix preflight currently rechecks inputs before each mode but not after; separate retrieval calls may vary evidence. Regression gate should distinguish missing/error diagnostics and compare evidence/configuration provenance. These are remaining hardening items, not fixed by this checkpoint.
- BLOCKED: real inference, local authorized fixture, human source verification, optimization and release. CI success is not evidence of sermon quality.

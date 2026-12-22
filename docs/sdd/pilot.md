# SpecOps / SpecGate brownfield pilot

## Scope and versions

Use the existing SDD documentation and acceptance criteria as the SpecOps-inspired
workflow. Keep the existing ADRs and experiment journal. This is a lightweight
adoption, not a full native SpecOps migration. The native SpecOps v1 registry
still assumes SO-prefixed requirements. Use SpecGate's configurable v1 map
for the NV-prefixed requirements, with the P-style task IDs.

Reviewed upstream snapshots for this plan (2026-12-22):

| Tool | Revision | Use |
| --- | --- | --- |
| [SpecOps](https://github.com/Adam-Palacz/specops/commit/a8bce9b15acc4c4f978b8b80a1ed847b7508784b) | `a8bce9b15acc4c4f978b8b80a1ed847b7508784b` | Workflow conventions, owner review and evidence discipline |
| [SpecGate](https://github.com/Adam-Palacz/specgate/commit/82b8bee7f018343538ba9e598f0432db33f9d2be) | `82b8bee7f018343538ba9e598f0432db33f9d2be` | Configurable deterministic registry, consult and review |

SpecGate's semantic benchmark still misses most labelled defects. This pilot
uses no remote model, no API key and no semantic gate. Semantic comparisons
are separate SpecGate work. Findings remain advisory and the deterministic
assessment remains UNVERIFIED. Full SpecOps admission and the cross-project
probe are outside this pilot's scope.

## Start here

1. Review the setup PR (including requirements, registry and .specgate.json).
   After merge, the owner selects its full main commit SHA as the approved
   baseline. Do not select a candidate SHA or move that anchor during review.
2. Install the pinned SpecGate revision in a separate venv from a verified
   checkout of its repository. Run the following in this lab's checkout.
3. Start P0-T03, the CPU-only CI task. Keep CI changes under explicit review
   (policy paths are protected). Next prepare P2-T01, the smallest end-to-end
   vLLM slice. GPU access is needed only for the actual smoke run. P0-T04
   uses that first implementation PR; it is not a prerequisite to opening it.

```bash
# Use the actual owner-approved full SHA, supplied outside the candidate.
# BASE_SHA is the PR target commit, HEAD_SHA the actual candidate commit.
specgate resolve --approved-base "$APPROVED_SHA" 'CI checks [P0-T03]'
specgate consult P2-T01 --approved-base "$APPROVED_SHA"
specgate review --message 'Prepare vLLM smoke test [P2-T01]' \
  --base "$BASE_SHA" --head "$HEAD_SHA" --approved-base "$APPROVED_SHA"
```

Check the actual report: task_requirements, missing requirements, policy
scope drift, test evidence and the exact Git SHAs. An exit code of zero
indicates report generation, not admission. A policy edit requires separate
owner review. An unknown task ID must fail resolution. Keep reports containing
raw diffs local; publish only sanitized summaries. Trusted CI results and
hardware checks are separate evidence and must be reviewed by a human.

## First implementation slice

P2-T01 implements NV-007 only. Read the hardware and model constraints in
the [compute guide](../compute.md) and the P2.1 check in the validation plan.
Deliver reproducible launch and client commands, dependency and model pins,
a CPU-side test or validation of client behavior, and a short run record.
Do not start P2-T02 until a streaming request actually passes. Offline
preparation alone is partial progress.

## Pilot report

For P0-T04/T05 record task and candidate SHA, pinned tool SHA, resolved
requirements, tests executed, findings and their disposition, time spent and
missing evidence. Owner reviews the result. Use the existing experiment
journal for sanitized notes. Compare observed effort and confirmed issues
with the ordinary SDD workflow; one pilot is a feasibility observation,
not a statistically valid productivity claim.

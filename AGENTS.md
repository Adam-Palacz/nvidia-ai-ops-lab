# Agent instructions

Read [ROADMAP.md](ROADMAP.md), [validation plan](docs/validation-plan.md),
[SDD methodology](docs/sdd/methodology.md) and [pilot runbook](docs/sdd/pilot.md)
before working. The roadmap is canonical; archived roadmaps are historical.

- Pick one task from [the pilot registry](specs/task-registry.json) and use its ID in the commit and PR title.
- Start with P0-T03 (CPU-only CI), then P2-T01 (single streaming vLLM request).
  Use the P2-T01 change to exercise the SpecGate evidence review under P0-T04.
- Use the owner's approved baseline SHA for SpecGate. Keep task requirements and policy changes separate from implementation PRs. Request independent review of any required spec change.
- Use deterministic `specgate consult` and `specgate review` for the pilot.
  Do not enable remote semantic evaluation. Treat model findings as advisory.
- Preserve historical results. Record hardware, versions, commands, observed metrics, errors and limits. CPU CI cannot validate GPU behavior.
- Do not claim a hardware check passed without running it. Stop at a hardware or access constraint, record it, and continue available CPU-only work.
- No paid infrastructure, external model requests or autonomous merges in this pilot without owner authorization. Keep credentials and raw sensitive evidence out of Git.

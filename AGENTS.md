# Agent instructions — www.neuroconic.eu

## Evidence-first agent orientation

This repository's files, CI, releases and runtime can move independently. Do not assume an old README, a filename containing “latest”, a prior chat, or model memory describes the current state.

### Required before each task

1. Run `git status --short --branch`, `git rev-parse HEAD` and `git log -1 --format='%H %cI %s'`. Identify the repository, checked-out branch and exact commit. Preserve existing user changes.
2. Read this file and any nested `AGENTS.md` that applies to the files being changed. Read the relevant README and implementation docs for intent, then inspect the current code and tests.
3. Check the latest relevant CI result for the exact commit under review. A green run on another commit, a workflow that did not execute, or an old artifact is not current evidence.
4. For runtime or deployment claims, inspect the latest release/deployment record and, when the task depends on live behavior, run a read-only probe against the named service. Record the endpoint, UTC time, response/status and exact deployed revision when available.
5. Check every evidence artifact's generation time, source commit, environment and workload. “Latest” in a path or prose is not proof of freshness. If the artifact predates the target commit or its lineage is unclear, label it historical or stale.

### Evidence precedence and conflict handling

- Source code and configuration at the identified commit show what is implemented.
- Tests and CI show only what was actually exercised on the identified commit.
- Release and deployment records show what was published or deployed; a merge alone does not prove deployment.
- A live probe shows only the observed endpoint and time window.
- README and design documents describe intended behavior. They do not prove that behavior is implemented, passing or live.

These sources answer different questions. When they conflict, do not silently choose the convenient one: record the exact paths, commits, dates and results, mark the claim unresolved, and investigate before changing or repeating it.

### Benchmarks and status claims

- Distinguish a benchmark protocol, a measured result, a CI gate and a production capacity claim.
- For each result capture the repository, source SHA, run time, environment/host, workload and dataset, warm-up, sample/repetition count, raw artifact, metrics, thresholds and limitations.
- Do not use one product's benchmark to support another product's claim. Do not compare unequal workloads or turn a local/synthetic/emulated run into a production guarantee.
- Label facts as `measured`, `computed`, `declared`, `unavailable` or `not_implemented` where applicable. Never describe an unrun check as passed or a planned feature as available.

### Keep documentation current

- Update the relevant README, API/operations docs and release record in the same change when behavior, configuration, supported workflows or public claims change.
- Prefer status sections generated from CI/release evidence artifacts. Never generate a success state from prose or an unverified service catalog entry.
- Add evidence links and the tested SHA to completion notes. Keep older measurements as dated history; do not relabel them as current.
- If the necessary repository, CI, artifact or runtime source is inaccessible, state exactly what could not be checked and stop short of a current-state claim.

Before reporting completion, summarize the changed behavior, cite the evidence and exact revision, list commands actually run and results, and separate implementation, CI acceptance and deployment status.

# AMASCA: Autonomous Multi-Agent Smart Contract Auditor

B.Tech research prototype. A pipeline for Solidity contracts:

**scan -> rank -> check -> verify -> learn**

for two defect classes, **re-entrancy** and **access control**. Static scanners propose findings, a learned ranker
orders them, a bounded agent writes a check sequence for the top findings, and an independent verifier decides by
execution and fresh replay. Verifier results become labels, the ranker is retrained on them, and a preregistered
rule decides whether the new model is promoted.

Current claim: **T1 (research baseline) target**, per [docs/scope.md](docs/scope.md) section 5. T1 is not complete
yet (see "What is missing"); X1 / X2 (needed for the full T2 delivery) are planned after P7. Status of every
deliverable: [docs/status.md](docs/status.md).

## The pipeline as it is on `main`

| stage | what runs | state |
|---|---|---|
| scan | Slither 0.11.6 (pinned container image or host), pinned solc per source, normalized `Finding` records (`agent/scan.py`; corpus scale: `data/p4_scan.py`) | working. Bounded Mythril adapter: merged as a standalone command (PR #46, `python -m auditor.mythril_scan`, mocked tests plus one container smoke run on the Vault fixture, [mythril-handoff.md](docs/member1/mythril-handoff.md)); **not yet wired into `pipeline.run`, and the corpus was not scanned with it** |
| rank | C1 XGBoost, promoted through the model registry (`triage/model_registry.py`, rule `promotion-v1`); scanner-severity baseline when no model exists | working. C2 slice GNN is trained and evaluated but **not used by the pipeline** |
| check | bounded check-sequence agent (`agent/bounded.py`), local Ollama `qwen2.5-coder:14b` by default (`--model qwen2.5-coder:7b` optional; an `anthropic` provider backend option also exists) | working |
| verify | independent oracle (read-only view, verifier-chosen block), route A forge experiment + two fresh route B Anvil replays that must agree, evidence manifest checked by `evidence.validate`, trusted-set lock (`verification/trusted_set.lock.json`), case recipes accepted only when REVIEWED by a person or AUTO_VALIDATED (`automated-validation-v1`), signed local AuditRegistry | working |
| learn | immutable label snapshots from verifier exports (`evidence/labels.py`, rule `verifier-labels-v1`), retrain (`triage/p5_retrain.py`), promote or reject (`triage/model_registry.py`) | one cycle run end to end (2026-12-11); verifier labels added **0 training rows** (all on test-split or unassigned sources) |

Verdicts (shared records, schema `0.1.0-proposal`, [docs/interfaces.md](docs/interfaces.md)): `CONFIRMED` only
after the independent oracle plus a fresh replay; `UNCONFIRMED` is never "safe"; a timed-out, failed or untested
attempt has a null verdict and is **unknown, never a negative**.

## Numbers (each copied from the source named)

| tier | value | source |
|---|---|---|
| Corpus inventory | 811,713 unique sources by raw sha256 (776,201 by normalised hash) | [p4-corpus-handoff.md](docs/member1/p4-corpus-handoff.md), [scope.md](docs/scope.md) section 3 |
| Splits | family-level 70 / 15 / 15, seed 20261209; 69.91 / 15.05 / 15.04 % of sources | [status.md](docs/status.md) row P4.1 |
| Scan set | 100,000 sources (80,142 families), all 100,000 with a result | [scope.md](docs/scope.md) section 3, [p42-scan-handoff.md](docs/member1/p42-scan-handoff.md) |
| Corpus scan (Slither) | 94,875 scanned; 3,476 compile_failed, 1,388 compile_blocked, 260 scan_failed, 1 scan_timeout (all unknown, never zero); **4,054,554 findings**; compiled 95.1 %; finished 2026-12-11 00:52 | [status.md](docs/status.md) row P4.2a, [p42-scan-handoff.md](docs/member1/p42-scan-handoff.md) (funnel by split and solc major) |
| Benchmark labels | 43,037 (benchmark scan: 43,518 findings); agreement with annotations, not proof of a reachable violation | [scope.md](docs/scope.md) section 3 |
| Verification cases | 23 base cases in 21 families, 46 paired variants accepted; **6 cases AUTO_VALIDATED** (sb-multiowned, sb-unprotected0, eth-telephone, sb-simple-dao, sbe-delegatecall-1, swc-simple-ether-drain) with 12 pinned variants; reference re-run 18/18 faulty CONFIRMED, 18/18 patched UNCONFIRMED | [status.md](docs/status.md) row P6.1 |
| Verifier label snapshot v3 | 229 records: 15 POSITIVE, 0 NEGATIVE_SCOPE, 214 UNLABELED, 0 conflicts; by split test 8 POSITIVE, unassigned 7, train 0 | [verifier-labels-handoff.md](docs/member1/verifier-labels-handoff.md) |
| C1 / C2 (run `p5-retrain-v3`, setting `unmatched_as_0`, mean of 3 seeds) | test PR-AUC C1 0.891, C2 0.969; validation C1 0.893, C2 1.000; severity baseline test 0.329, random 0.118; both promoted as a no-change candidate | [p5-retrain-handoff.md](docs/member1/p5-retrain-handoff.md) |
| Pipeline demo with the promoted C1 | `sb-multiowned` faulty: CONFIRMED / PROPERTY_VIOLATION_REPLAYED, manifest VALID, registry verify ok | [p5-retrain-handoff.md](docs/member1/p5-retrain-handoff.md) |

The units differ (files, findings, labels, cases) and are never added together.

## Main commands

Setup, external dependencies and resource needs: [docs/reproduction.md](docs/reproduction.md). Pinned versions and
smoke tests: [docs/toolchain.md](docs/toolchain.md). Run from the repository root with the Python 3.11 venv
active; `AMASCA_ISOLATION=container` needs Docker Desktop, `host` runs unisolated (recorded in every manifest).

```bash
# 0. trusted-set lock: always first on a fresh checkout (any difference stops every attempt)
python -m verification.lock --check

# offline verifier demo: reference trigger on the P1 fixture, no model needed (route A + two fresh replays)
python -m verification.run --recipe verification/recipes/reentrancy-faulty.json \
    --proposal verification/reference/reentrancy-drain.json --run-id demo-offline
python -m evidence.validate artifacts/demo-offline/verification/<attempt_id>

# full pipeline on one contract (needs Ollama with qwen2.5-coder:14b)
AMASCA_ISOLATION=container python -m pipeline.run --contract verification/cases/sb-multiowned/faulty.sol \
    --run-id demo-one --provider ollama --model qwen2.5-coder:14b --seed 7 --time-s 180

# batch over every accepted target, then the next label snapshot
python -m pipeline.batch --run-id batch-demo --dry-run          # lists the targets, runs nothing
AMASCA_ISOLATION=container python -m pipeline.batch --run-id batch-demo --provider ollama \
    --model qwen2.5-coder:14b --seed 7 --time-s 180

# labels, retrain, promotion
python -m evidence.labels build                 # next immutable snapshot artifacts/labels/v<N>/
python -m evidence.labels show
python -m triage.p5_retrain --run-id <id> --verifier-labels artifacts/labels/v<N> --epochs 30 --boot 1000 --threads 4
python -m triage.model_registry decide --candidate artifacts/models/<id>
python -m triage.model_registry show

# corpus funnel (needs the corpus directory)
python -m data.p4_funnel --corpus C:/MajorProject/corpus --out artifacts/p42a-funnel

# unit test suites
python -m unittest discover -s tests/blockchain   # verifier (needs Foundry + pinned solc)
python -m unittest discover -s tests/agents       # agent + verifier integration
python -m unittest discover -s tests/pipeline     # end-to-end runner with stubs (no Docker, no model)
python -m unittest discover -s tests/integration  # shared-record schema
python -m unittest discover -s tests/data
python -m unittest discover -s tests/ml
python -m unittest discover -s tests/evaluation
```

Outputs go to `artifacts/<run_id>/<component>/` (gitignored): `report.md` / `report.json`, `scan/`, `ranking/`,
`verification/<attempt_id>/` (evidence manifest + `attempt_result.json`), `registry/`, `export/attempts.jsonl`.

## Console (web application, P8.1)

```
python -m app.serve          # http://127.0.0.1:8765; builds app/web when needed (Node LTS), --port, --no-browser
```

A local web application over the recorded pipeline outputs: every figure is read through its API from files under
`artifacts/`, the corpus and `verification/cases`. Unknown (not tested, failed, timed out) is never shown as negative
or safe.

- **Overview**: corpus and scan figures, validated cases, verifier positives, promoted models, the latest real run.
- **Audit**: pick a validated case fixture or paste a contract, start a run and follow the stages live, or replay a
  recorded run; ranked findings, verdict and reason, and what the result means.
- **Runs and evidence**: every recorded run; run detail with stages, findings, check sequences, both replay digests,
  the evidence manifest (with validation), registry records (with "Verify registry") and "Download evidence".
- **Verification**: reference cases (faulty / patched fixtures, reference-trigger re-run, variants), label snapshots.
- **Models**: curated test PR-AUC of C1 / C2 against the severity and random baselines, promotion history.
- **Dataset**: inventory, scan funnel, splits, compiler versions, scan statuses, source provenance.
- **Help**: pipeline diagram, what the console does not claim, glossary; **Tour** (top bar) walks the presenter path.

Presenter path: [docs/member1/console-demo-path.md](docs/member1/console-demo-path.md). API: [app/API.md](app/API.md).
Handoff: [docs/member1/console-handoff.md](docs/member1/console-handoff.md). Real runs need Docker, Ollama with the
model and foundry on PATH; without them the console still shows every recorded result and replays recorded runs.

## Repository layout

| path | contents | owner |
|---|---|---|
| `verification/` | trusted verifier: recipes, oracles (`properties/`), fixtures, cases and variants, routes A / B, sandbox, lock | Member 1 |
| `evidence/` | canonical JSON, manifests, independent validator, export, label snapshots | Member 1 |
| `agent/` | scan stage, targets, bounded agent, providers, report, registry client | Member 1 |
| `pipeline/` | `pipeline.run` (one contract) and `pipeline.batch` | Member 1 |
| `app/` | AMASCA Console: API (`app/api`, FastAPI) and web frontend (`app/web`, React); tests in `tests/app/` | Member 1 |
| `contracts/` | local AuditRegistry | Member 1 |
| `data/p4_*.py`, `data/splits/`, `triage/` ML training and registry | corpus, scan, splits, C1 / C2, retrain | Member 1 (P4 files) / Member 2 |
| `auditor/`, `triage/`, `eval/`, `dashboard/`, `data/`, `schemas/` | scanners and records, ranking baselines, evaluation, schema proposal | Member 2 (except the P4 files above; Mythril adapter by Member 1) |
| `docs/` | [status.md](docs/status.md), [scope.md](docs/scope.md), [interfaces.md](docs/interfaces.md), [reproduction.md](docs/reproduction.md), [toolchain.md](docs/toolchain.md), handoffs in `docs/member1/`, `docs/member2/`, [backlog.md](docs/backlog.md) | shared / per member |

The earlier Module A scanner (`python -m auditor.scan`, SolidiFI corpus in `auditor/corpus/`) is still in the tree;
its notes are in [docs/member2/](docs/member2/).

## What is missing (from [docs/status.md](docs/status.md))

- **P5.1+**: verifier labels on train-split contracts (recipes built for scanned train-split corpus contracts);
  until then verifier labels contribute 0 training rows and the promoted models are benchmark-trained.
- **P5.1**: exploration reserve and logged selection probabilities in pipeline select.
- **P6.1**: 6 of 23 cases are confirm-eligible (target 30 base cases x 2 variants).
- **P6.2 / P7.2**: freeze record and the four-arm robustness / test-matrix runner; **P6.3** challenge stratum;
  **P7.1** hashed protocol lock; **P7.3** evaluation report.
- **P4.3**: C2 not in the pipeline; live-Slither slice extractor; ranking-yield comparison under one executor budget.
- **P2.1**: Mythril adapter not in the pipeline and not run on a pilot subset; **P2.2 / P2.3**: adjudication sample,
  written negative universe, one pilot table with a scale decision.
- **P8.1** joint review of the console by Member 2 (the console itself is built, see "Console" above), **P8.2** model / dataset cards and a clean-clone run by the other
  member, **P8.3** final matrix and release.
- **P0.1 / P0.3**: joint agreement on `docs/scope.md` and on schema `0.1.0-proposal`.
- **X1** (historical fork replay, needs an archive RPC) and **X2** (Sepolia registry with AuditGate, PR #12 open):
  planned after P7.

## Rules the code keeps

- Joins by source sha256, `finding_id` or hashes, never by file name or contract name.
- Test families and reference triggers stay out of training and out of the agent's context.
- Never invented counts: every figure in `docs/` names its source.
- Neutral wording: check sequence, reference trigger, actor, faulty / patched fixture.

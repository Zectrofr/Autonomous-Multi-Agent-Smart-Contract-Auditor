# agent/: the P3 small pipeline

scan → heuristic ranking → jobs → bounded test agent → independent verifier → report → local registry.

```bash
# one command, end to end (local Ollama model, no API key)
python -m agent.demo --run-id demo-1 --provider ollama --max-jobs 4 --max-tries 3

# the pieces
python -m agent.pipeline run    --run-id r1 --provider ollama
python -m agent.pipeline status --run-id r1
python -m agent.pipeline cancel --run-id r1 --job job-002-access-faulty
python -m agent.report build|commit|verify --run-id r1
python -m contracts.registry info
python -m agent.app            # minimal results view on http://127.0.0.1:8765
```

Foundry must be reachable (`~/.foundry/bin`), solc 0.8.28 installed by svm, and for
`--provider ollama` a running Ollama with the model pulled (`qwen2.5-coder:7b` by default,
`--model` or `OLLAMA_MODEL` to change). `--provider anthropic` needs `ANTHROPIC_API_KEY` and a model id (`--model` or `ANTHROPIC_MODEL`).

## Modules

| file | role |
|---|---|
| `scan.py` | Slither (pinned solc) over the approved fixture sources → `Finding` records; fixture seeds as a second, named source (`fixture-seed`) |
| `targets.py` | approved targets = committed recipes; findings join to a recipe by **source sha256 + category**, never by name |
| `heuristic.py` | `heuristic:slither-impact-confidence-v1`, a fixed ordering rule. Not a trained model, not a probability |
| `records.py` | `Finding`, `RankedCandidate`, untested `AttemptResult` with exactly the shared fields (schema `0.1.0-proposal`) |
| `jobs.py` | durable job state machine: one JSON file per job, atomic writes, PENDING → RUNNING → DONE / FAILED / CANCELLED, retry back to PENDING, crash recovery, cancellation, per-job resource accounting |
| `providers.py` | `MockProvider` (interface tests), `OllamaProvider`, `AnthropicProvider`; each reports model id, version / digest and token counts |
| `bounded.py` | the bounded agent: prompt → proposal → `verification.attempt.run_attempt` → feedback; limits on tries, tokens and wall time |
| `pipeline.py` | wires scan, ranking, jobs and the agent; every finding stays visible in `pipeline/summary.json` |
| `report.py` | report (predictions kept apart from verdicts), registry commitment, verification |
| `demo.py` | the single end-to-end command |
| `app.py` | minimal upload / status / evidence page (standard library; a placeholder for the planned frontend) |

## Rules the code enforces

- Only the verifier decides. The model's text is never read as a result; CONFIRMED needs the trusted oracle and two fresh Anvil replays.
- The prompt holds the target source, the property, the finding, the actor model and the proposal format. Reference proposals, reference check code and test data never enter it (`tests/agents/test_p31_jobs.py::PromptHygiene`).
- The model can only submit data-only proposals (deploy / call from the actor account); senders, cheatcodes and node APIs are rejected by the P1 verifier.
- Each try has a deterministic `attempt_id` (`<job_id>.t<n>`). On resume a finished attempt is adopted, a saved model answer is reused, and an interrupted attempt directory is moved aside, so nothing is verified twice and no outcome is duplicated.
- Timeouts, rejections and infrastructure failures are null verdicts, never negatives. A verifier or provider infrastructure failure sends the job back for a bounded number of retries.
- Untested findings keep a record: `NOT_SCHEDULED` (over budget, or covered by a higher-ranked finding on the same target and property) or `UNSUPPORTED_TARGET` (no approved recipe).

## Outputs (`artifacts/<run_id>/`)

`scan/` findings and scan stages · `ranking/` candidates and plan · `jobs/` job files ·
`agent/<job>/t<n>/` prompt, model answer, proposal · `verification/<attempt_id>/` P1 evidence bundles ·
`pipeline/summary.json` · `report/` report.json, report.md, commitments.json (registry receipts, kept
out of the report so its hash is not circular), verification.json.
Registry state: `artifacts/registry/`.

## Retired

`run_agent.py` (with `prompts.py`, `sandbox.py`, `labels.py`) was the earlier prototype that treated a
passing forge test as a confirmed label. Its entry point now exits with a pointer to `agent.demo`.

## Tests

```bash
AMASCA_REQUIRE_TOOLCHAIN=1 python -m unittest discover -s tests/agents -v
```

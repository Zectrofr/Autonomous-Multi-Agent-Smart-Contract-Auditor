# Contributing (Member 2)

1. Work only on `member2/*` branches (for example `member2/p4-corpus`). Never push to `main`.
2. Open a pull request into `main` when a task is ready. Describe the change, the command to run it and the real test output.
3. A pull request merges only after code-owner approval (`.github/CODEOWNERS`). `main` requires one approving review from
   a code owner, dismisses stale approvals on new pushes, and requires approval of the most recent push.
4. Stay inside the Member 2 folders: `auditor/`, `triage/`, `eval/`, `dashboard/`, `data/`, `schemas/`, `tests/data/`,
   `tests/ml/`, `tests/evaluation/`, `tests/integration/`, `docs/member2/`.
5. Shared interfaces need both members: root files, `.github/`, `docs/status.md`, `docs/interfaces.md` and the shared
   record schemas (Finding, RankedCandidate, AttemptResult, ReviewedLabel). Propose the change in a pull request that
   both members approve.
6. Integrity rules apply to every change: no invented counts or results, unknown or failed attempts are never
   negatives, and test families and reference triggers stay out of training and generation inputs.

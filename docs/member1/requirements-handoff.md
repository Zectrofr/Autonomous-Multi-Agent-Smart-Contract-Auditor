# Requirements files: every imported package declared (P8.2)

Branch `blockchain/requirements`, 2026-12-17.

## Files changed

- `requirements.txt`: added `eth-account==0.14.0`, `eth-utils==6.0.0`, `pycryptodome==3.23.0`, `requests==2.34.2`,
  `anthropic==1.3.0` (optional provider backend, lazy import), `psutil==7.2.2`, `numpy==2.4.6`; comments name the
  modules that need each group. Existing pins unchanged.
- `triage/requirements-ml.txt`: added `pyarrow==26.0.1` (P4.1 corpus build only); comments name the users and the
  CPU wheel index. Existing pins unchanged.
- `tools/check_requirements.py` (new): AST scan of agent/, verification/, evidence/, pipeline/, data/, triage/,
  auditor/, schemas/, dashboard/, eval/, exploits/, tests/, tools/ (module level and inside functions; relative
  imports, stdlib via `sys.stdlib_module_names`, and first-party modules/packages skipped; `agent/docker` skipped
  because it runs inside the image). Maps import names to distributions (`Crypto` -> pycryptodome,
  `eth_account` -> eth-account, `sklearn` -> scikit-learn, `torch_geometric` -> torch-geometric, ...). Exit 1 if
  an imported distribution is not in either file.
- `tests/pipeline/test_requirements.py` (new): runs the same check in the test suite, plus a guard that the scan
  still finds known imports.
- `docs/toolchain.md` section 2 and `docs/reproduction.md` section 1 / Unresolved: updated to the new files and the
  clean-venv result.

Pins are the versions in the working venv (`uv pip freeze` of `C:/MajorProject/AMASCA/.venv`, which has no pip);
pyarrow is not in that venv, its version is the one in the corpus tool env (`C:/MajorProject/corpus/.toolenv`).

## Commands and real output

Scan (dev venv, after the change):

```
python tools/check_requirements.py
ok       anthropic          -> anthropic          (2 files, e.g. agent/providers.py)
ok       Crypto             -> pycryptodome       (2 files, e.g. verification/properties/access_integrity.py)
ok       eth_account        -> eth-account        (3 files, e.g. tests/blockchain/test_p3_signing.py)
ok       eth_utils          -> eth-utils          (1 files, e.g. verification/keystore.py)
ok       numpy              -> numpy              (6 files, e.g. data/p4_corpus.py)
ok       psutil             -> psutil             (3 files, e.g. data/p4_scan.py)
ok       pyarrow            -> pyarrow            (1 files, e.g. data/p4_corpus.py)
ok       requests           -> requests           (2 files, e.g. agent/providers.py)
ok       sklearn            -> scikit-learn       (1 files, e.g. tests/ml/test_p43_data.py)
ok       torch              -> torch              (4 files, e.g. tests/ml/test_p43_gnn.py)
ok       torch_geometric    -> torch-geometric    (4 files, e.g. tests/ml/test_p43_gnn.py)
ok       xgboost            -> xgboost            (5 files, e.g. pipeline/select_generated.py)
all 12 third-party imports declared
```

Before the change the same scan reported 8 undeclared: anthropic, pycryptodome, eth-account, eth-utils, numpy,
psutil, pyarrow, requests. (slither, solc-select and web3 are not imported by the code: Slither runs as
`python -m slither`; web3 arrives with slither-analyzer.)

Clean venv (outside the repo, deleted afterwards):

```
uv venv --python 3.11 C:/Users/Khemraj/AppData/Local/Temp/amasca-cleanvenv
uv pip install --python <venv>/Scripts/python.exe -r requirements.txt
uv pip install --python <venv>/Scripts/python.exe -r requirements.txt -r triage/requirements-ml.txt \
    --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match
```

(`--index-strategy unsafe-best-match` makes uv pick across both indexes as pip does with `--extra-index-url`.)
Result: 81 packages, `torch==2.15.0+cpu`. All direct pins identical to the dev venv; about 40 transitive packages
resolved to newer patch/minor versions (e.g. aiohttp 3.14.5 vs 3.14.3, pydantic 2.14.4 vs 2.13.5, urllib3 2.8.1 vs
2.7.0, multidict 7.3.0 vs 6.7.1, setuptools 84.2.1 vs 78.1.0).

Results with the clean venv, worktree on this branch, `~/.foundry/bin` on PATH, `OMP_NUM_THREADS=1`:

| check | output |
|---|---|
| import every first-party module (118 .py files under agent, verification, evidence, pipeline, data, triage, auditor, schemas, dashboard, eval, exploits) | `imported 118 modules, 0 failed` |
| lazy imports (`anthropic, pyarrow.parquet, psutil, requests, eth_account, eth_utils, Crypto.Hash.keccak, numpy, sklearn, xgboost, torch, torch_geometric, slither, solc_select, web3`) | `lazy/third-party imports OK 2.15.0+cpu 1.3.0 26.0.1` |
| `python -m unittest discover -s tests/data` | `Ran 190 tests in 17.437s` / `OK (skipped=1)` |
| `python -m unittest discover -s tests/ml` | `Ran 78 tests in 3.379s` / `OK` |
| `python -m unittest discover -s tests/integration` | `Ran 17 tests in 3.801s` / `OK` |
| `python -m unittest discover -s tests/pipeline` | `Ran 30 tests in 3.229s` / `OK` (includes the 2 new requirement tests) |
| `python -m verification.lock --check` | `LOCK OK` |

The only warning seen is torch's `FutureWarning: torch.jit.script is deprecated` (from torch_geometric import).

## Limitations

- Transitive packages are not pinned (no lock/constraints file); a later install may resolve still newer versions.
- tests/blockchain and tests/agents were not run in the clean venv (task scope: CPU suites without Docker/Ollama).
- Tested on Windows only; the CPU wheel index matters on Linux, where PyPI's default torch wheel is the CUDA build.
- The import check covers direct imports only; packages loaded by name at run time (e.g. `python -m slither`) are
  declared by hand.

## Unresolved

- None from this task.

## Next step

- Optional: a full constraints file (`uv pip freeze` of the dev venv) for byte-identical transitive versions.
- Clean-clone run on a second machine (P8.2 gate).

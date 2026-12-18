# Console start-up fix (2026-12-18)

Branch `blockchain/console-startup`. Console UI unchanged (frozen); only `app/serve.py` start-up.

## Finding

Cold-start check, launch detached (WMI `cmd /c ... < NUL`, as in the console handoff), after stopping the running
server: the first `python -m app.serve --no-browser` ended after 1.2 s with exit code `3221225786` =
`0xC000013A` (STATUS_CONTROL_C_EXIT) and **no output** (stdout block-buffered, no traceback). That launch was in
the frontend build step: `app/web/src` was newer than `app/web/dist` (a checkout touches src), so `needs_build`
was true and `npm.cmd run build` ran inside the server's console process group. Port reuse was not the cause
(port free before the launch). Later launches skipped the build (dist rebuilt) and stayed up.
The control event could not be reproduced on demand afterwards (forced build under the same detached launch:
server survived), so the exact sender inside the npm / node tree is not identified.

## Fix (one fix-and-rerun)

- The build runs in its own process group with stdin closed (`CREATE_NEW_PROCESS_GROUP` on Windows,
  `start_new_session` elsewhere), so a console control event inside the npm / node tree cannot stop the server.
- Every `app.serve` status line is flushed; the build's exit code is printed.
- A console control event that stops the server is reported (`app.serve: stopped by a console control event`)
  with exit code 130, instead of a silent exit.

## Rerun

Three consecutive cold starts (stop server -> detached launch -> `/api/health` -> +10 s alive -> `node e2e/smoke.mjs`
-> alive after smoke), the first with the build path forced (src mtime touched):

| start | health after | alive +10 s | smoke | alive after smoke |
|---|---|---|---|---|
| s1 (build ran, `run build` exited with code 0) | 10 s | yes | no console errors, no failed requests | yes |
| s2 | 3 s | yes | no console errors, no failed requests | yes |
| s3 | 3 s | yes | no console errors, no failed requests | yes |

(s1 / s2 later end with rc=1: stopped by the harness's `taskkill /F` before the next start.)

Tests: `python -m unittest discover -s tests/app` -> `Ran 48 tests ... OK` (3 new in
`tests/app/test_serve_startup.py`: build isolation, isolation passed to npm, control event reported with 130).

## Limitations

The original sender of the control event is not identified; the fix isolates the build and makes such an exit
visible rather than proving the cause.

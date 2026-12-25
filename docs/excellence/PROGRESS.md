# Progress log

Newest entries at the bottom. Each entry: task, state (DONE / BLOCKED / IN PROGRESS), the command and
result that proves it.

## Baseline, 25 December 2026, commit 164cf90 (before any change)

- `venv/bin/python -m pytest tests/ -q -p no:cacheprovider`: 209 passed, 50 subtests passed.
- `venv/bin/python scripts/verify_e2e.py`: PASSED, 19 checks.
- Scores before: reliability 6, usability 5, security and privacy 7, aesthetics 5, code health 6,
  performance 7.

## Stage 0

- T0.1 DONE. Branches `excellence` and `backup/pre-excellence-2026-12-25` created at 164cf90.
  Plan, decisions and this log saved.

## Waiting on Dave

1. Look at the finished app on screen, on the Mac and on Windows, before any tag.
2. Open three generated PDFs in Adobe Reader on Windows, using the real VCAA form.
3. Merge the pull request into `test`, then `main`.
4. Push the release tag.
5. On GitHub, restrict who can create `v*` tags.
6. On GitHub, turn on immutable releases.
7. Optional: apply to SignPath Foundation for free code signing.

Note: `.claude/settings.local.json` still holds the old, looser permission list. The hard limits in
`PLAN.md` are followed regardless.

## Stage 0 results (25 December 2026)

- T0.2 DONE. Opus 5.6 reviewed the plan. Its fixes are in `PLAN.md` under "Amendments from the
  senior review". B4, B7 and D5 were cut on its advice; Dave to be told in the hand-over.
- T0.3 DONE. `PyInstaller BulkPDFGenerator_mac.spec` into a scratch folder: "Build complete!", exit 0,
  140 MB app. The built app was started and was still running after 12 seconds, then closed.
  52 before screenshots are in `docs/excellence/screenshots/before` (half size).
- T0.4 DONE. Removed worktree `festive-pasteur-26cbd6` (clean), local branch `ci/clear-notes-v2.11.1`
  (one obsolete commit, b6268ca) and the `gitlab` remote. Three old plan files moved to
  `docs/archive/plans`. `CLAUDE.md` lists the high-risk files.
- T0.5 DONE for pypdf 7.4.0: 209 passed, 50 subtests passed; `verify_e2e: PASSED`.
  ttkbootstrap 2.2.8 NOT taken (see `DECISIONS.md`).

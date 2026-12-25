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

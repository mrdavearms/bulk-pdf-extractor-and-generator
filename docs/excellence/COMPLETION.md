# Completion condition

The plan is complete when ALL of these are shown by tool output in the session, and `PROGRESS.md`
records each one:

1. Branch `excellence` exists, cut from `test`, with restore branch `backup/pre-excellence-2026-12-25`.
   Nothing was pushed to `main` or `test`, no tag was created, no release was changed, no force push
   was made.
2. Every task in `PLAN.md` is marked either DONE with the command and result that proves it, or
   BLOCKED with three attempted approaches and the evidence.
3. `venv/bin/python -m pytest tests/ -q` passes with zero failures and zero new skips, and the test
   count is higher than 209.
4. `venv/bin/python scripts/verify_e2e.py` prints PASSED, and now also covers: a cell reading "None"
   kept as text, generation without a manual Analyse step ticking a checkbox, the
   check-before-generating report, the run summary file, and Cancel.
5. Each of these has a test that failed before its fix and passes now: "None"/"N/A" blanking; unticked
   boxes when Analyse is skipped; a damaged settings.json stopping launch; double generation; stale
   results after a new load; preview memory growing past its limit; a forged update link.
6. A settings.json and a template .json saved by v2.19 both load in the new code, shown by a test.
7. app.log from the end-to-end run contains no invented student name, ID or cell value, and a forced
   crash is recorded in it.
8. README.md, SECURITY.md and docs/index.html no longer say the app makes no network calls, and a
   fresh reviewer agent has checked every factual claim in them against the code.
9. Before and after screenshots of every main screen exist in docs/excellence/screenshots at three
   sizes, and the coordinator has opened each after-screenshot and described it.
10. A keyboard-only run of the full task (choose form, choose spreadsheet, generate) is recorded as
    passing.
11. The local macOS build opens, and the build check on `excellence` is green on Windows and macOS, or
    is recorded as BLOCKED with the failing log.
12. `/code-review` at high effort and `/security-review` have run on the whole branch by a session that
    did not write the code, and each finding is fixed or listed under Known weaknesses.
13. A draft pull request from `excellence` into `test` is open and not merged.
14. The final message gives: what changed with before and after scores; proof with actual results and
    anything untested; decisions made; the "Waiting on Dave" list with exact steps; how to try,
    release and undo; best next steps.

Stopping point: stop when 1 to 14 hold and at least the first two stretch items are DONE or BLOCKED.
Stop earlier, and say why, if the same check fails after three fix rounds, if a hard limit would have
to be broken to continue, or after 40 hours of work. Never claim a check passed without its output in
the session.

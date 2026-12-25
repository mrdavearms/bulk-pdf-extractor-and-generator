# Decision log

Reversible choices the coordinator made for Dave during the unattended build. Dave's own decisions
are in `PLAN.md`. Each entry: date, choice, why, how to undo.

- 25 Dec 2026. The restore point is a branch, not a tag. Why: the release guard treats tag pushes with
  care and a branch does the same job. Undo: `git branch -D backup/pre-excellence-2026-12-25` (Dave only).
- 25 Dec 2026. The detailed task list lives in `PLAN.md` itself, not a second file. Why: one place to
  resume from.

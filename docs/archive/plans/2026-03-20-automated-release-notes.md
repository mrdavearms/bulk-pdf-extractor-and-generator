# Automated Release Notes & Workflow Polish

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the GitHub release workflow self-maintaining — permanent safety scaffold that never disappears, per-release notes from a simple file with commit-based fallback, draft mode for review, download badge for social proof, and pre-release support for beta testing.

**Architecture:** The workflow YAML is restructured into three layers: (1) a permanent scaffold with download links and security warnings, (2) a dynamic "What's new" section read from `RELEASE_NOTES.md` or auto-generated from conventional commits, and (3) a permanent technical footer. Draft mode is controlled by a single flag. Pre-release is detected from the tag pattern.

**Tech Stack:** GitHub Actions, `softprops/action-gh-release@v2`, bash, shields.io badges

---

## File Map

| File | Action | Responsibility |
|------|--------|---------------|
| `.github/workflows/release.yml` | Modify | Add release notes generation step, draft mode, pre-release detection |
| `RELEASE_NOTES.md` | Create | Per-release changelog, read by the workflow |
| `README.md` | Modify | Add download count badge (line 12) |
| `CLAUDE.md` | Modify | Remove outdated badge note (line 87), document new release workflow |

---

## Task 1: Create `RELEASE_NOTES.md`

**Files:**
- Create: `RELEASE_NOTES.md`

This file holds the "What's new" bullet points for the NEXT release. The workflow reads it and injects it into the release body. After a release, it gets cleared and is ready for the next one.

- [ ] **Step 1: Create `RELEASE_NOTES.md` with current release notes**

```markdown
<!-- Release notes for the next tagged release.
     The GitHub Actions workflow reads this file and injects it into the
     release page. Write in plain English for teachers — no jargon.

     Format: Markdown bullet list. Bold the headline, em-dash, then explain.
     Example:
       - **New feature name** — What it does and why teachers care.
       - **Fixed: bug description** — What was broken and how it's fixed.

     After a release is published, clear everything above the instructions
     comment and start fresh for the next version.
-->

- **Fixed: macOS dialog input** — School name, template name, and sheet picker dialogs now accept keyboard input immediately on macOS Tahoe (26).
- **Faster macOS startup** — Eliminated redundant icon loading. ~24% faster startup.
- **Polished macOS DMG installer** — The disk image now opens with a professional background, drag-to-Applications arrow, and volume icon.
- **Ad-hoc code signing** — The macOS app is now signed, reducing Gatekeeper warnings.
```

- [ ] **Step 2: Commit**

```bash
git add RELEASE_NOTES.md
git commit -m "docs: add RELEASE_NOTES.md for workflow-driven release notes"
```

---

## Task 2: Restructure Workflow — Scaffold + Dynamic Notes + Draft Mode + Pre-release

**Files:**
- Modify: `.github/workflows/release.yml:139-193`

This is the main change. The `release` job gets three new steps before the release action:
1. **Read release notes** from `RELEASE_NOTES.md`, falling back to auto-generated commit log
2. **Detect pre-release** from tag pattern (tags containing `-beta`, `-rc`, or `-alpha`)
3. **Create release** with permanent scaffold, dynamic notes, draft mode, and pre-release flag

- [ ] **Step 1: Replace the release job (lines 139–193)**

Replace the entire `release:` job with:

```yaml
  # ── Create GitHub Release ───────────────────────────────────
  release:
    needs: [build-windows, build-macos]
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - uses: actions/download-artifact@v4
        with:
          name: windows-exe
          path: artifacts/

      - uses: actions/download-artifact@v4
        with:
          name: macos-app
          path: artifacts/

      # ── Build release notes ──────────────────────────────────
      # Priority: RELEASE_NOTES.md → auto-generated from commits.
      # The permanent scaffold (download links, security warnings)
      # lives below in the body template and NEVER changes.
      - name: Build release notes
        id: notes
        run: |
          # Strip HTML comments and blank lines from RELEASE_NOTES.md
          if [ -f RELEASE_NOTES.md ]; then
            NOTES=$(sed '/^<!--/,/-->$/d' RELEASE_NOTES.md | sed '/^$/N;/^\n$/d' | sed -e '/^[[:space:]]*$/d')
          fi

          # Fallback: auto-generate from conventional commits since last tag
          if [ -z "$NOTES" ]; then
            PREV_TAG=$(git tag --sort=-v:refname | grep -v "^${{ github.ref_name }}$" | head -1)
            if [ -n "$PREV_TAG" ]; then
              echo "No RELEASE_NOTES.md content — generating from commits since $PREV_TAG"
              NOTES=$(git log "$PREV_TAG".."${{ github.ref_name }}" --pretty=format:"- %s" \
                | grep -v "^- docs:" \
                | grep -v "^- chore:" \
                | sed 's/^- feat:/- **New:**/' \
                | sed 's/^- fix:/- **Fixed:**/' \
                | sed 's/^- build:/- **Build:**/' \
                | sed 's/^- perf:/- **Performance:**/' \
                | sed 's/^- test:/- **Test:**/')
            fi
          fi

          # Final fallback
          if [ -z "$NOTES" ]; then
            NOTES="Bug fixes and improvements."
          fi

          # Write to file for the release action (handles multiline safely)
          echo "$NOTES" > /tmp/release_notes.txt

      # ── Detect pre-release from tag ──────────────────────────
      - name: Detect pre-release
        id: prerelease
        run: |
          TAG="${{ github.ref_name }}"
          if [[ "$TAG" == *"-beta"* ]] || [[ "$TAG" == *"-rc"* ]] || [[ "$TAG" == *"-alpha"* ]]; then
            echo "is_prerelease=true" >> "$GITHUB_OUTPUT"
            echo "Detected pre-release tag: $TAG"
          else
            echo "is_prerelease=false" >> "$GITHUB_OUTPUT"
          fi

      # ── Assemble and create release ──────────────────────────
      - name: Create GitHub Release
        uses: softprops/action-gh-release@v2
        with:
          draft: true
          prerelease: ${{ steps.prerelease.outputs.is_prerelease }}
          body_path: ''
          body: |
            ## ⬇️ Download

            ### 🪟 Windows
            **[Bulk.PDF.Generator.exe](https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/download/${{ github.ref_name }}/Bulk.PDF.Generator.exe)** — Double-click to run. No installation needed.
            > **Windows security prompt:** Windows may show a "Windows protected your PC" screen. This is normal for newly released apps. Click **More info → Run anyway** to proceed.

            ### 🍎 macOS
            **[Bulk.PDF.Generator.macOS.dmg](https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/download/${{ github.ref_name }}/Bulk.PDF.Generator.macOS.dmg)** — Open the disk image and drag the app to Applications.
            > **First launch (macOS 14 and earlier):** Right-click the app → Open → click **Open** in the dialog.
            > **First launch (macOS 15+):** If blocked, go to **System Settings → Privacy & Security**, scroll down to the "Bulk PDF Generator was blocked" message, and click **Open Anyway**.

            ---

            ## What's new in ${{ github.ref_name }}

            ${{ steps.notes.outputs.release_notes }}

            ---

            <details>
            <summary>Technical details</summary>

            Built by GitHub Actions from commit `${{ github.sha }}`.

            </details>
          files: |
            artifacts/Bulk PDF Generator.exe
            artifacts/Bulk.PDF.Generator.macOS.dmg
```

**Wait — there's a problem.** The `$NOTES` variable is written to `/tmp/release_notes.txt` but the body template uses `${{ steps.notes.outputs.release_notes }}`. We need to set the output correctly. Multiline outputs in GitHub Actions require a delimiter pattern.

**Corrected `Build release notes` step — replace the last 3 lines** (`echo "$NOTES" > /tmp/release_notes.txt`) with:

```bash
          # Set multiline output using heredoc delimiter
          EOF_MARKER=$(dd if=/dev/urandom bs=15 count=1 status=none | base64)
          echo "release_notes<<$EOF_MARKER" >> "$GITHUB_OUTPUT"
          echo "$NOTES" >> "$GITHUB_OUTPUT"
          echo "$EOF_MARKER" >> "$GITHUB_OUTPUT"
```

- [ ] **Step 2: Validate YAML syntax**

Run: `python3 -c "import yaml; yaml.safe_load(open('.github/workflows/release.yml')); print('YAML OK')"`

Expected: `YAML OK`

- [ ] **Step 3: Commit**

```bash
git add .github/workflows/release.yml
git commit -m "ci: automated release notes with permanent safety scaffold

Release notes are read from RELEASE_NOTES.md (teacher-friendly bullet
points). Falls back to auto-generated notes from conventional commits
if the file is empty. Download links, security warnings, and Gatekeeper
instructions are permanently baked into the workflow template.

Releases are now created as drafts — review before publishing.
Pre-release tags (-beta, -rc, -alpha) are automatically flagged."
```

---

## Task 3: Add Download Count Badge to README

**Files:**
- Modify: `README.md:12` (add badge after the Python badge)

- [ ] **Step 1: Add the download count badge**

After line 12 (`[![Python]...`), add:

```markdown
[![Downloads](https://img.shields.io/github/downloads/mrdavearms/bulk-pdf-extractor-and-generator/total?style=flat&logo=github&label=downloads&color=22c55e)](https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases)
```

This uses the same green (`22c55e`) as the License badge for visual consistency. It auto-updates — no maintenance needed.

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs: add download count badge to README for social proof"
```

---

## Task 4: Fix Outdated CLAUDE.md Notes

**Files:**
- Modify: `CLAUDE.md:85-91`

- [ ] **Step 1: Update the Release Workflow section**

Replace lines 85–91 (the paragraph about badge updating and release.sh):

**Before:**
```markdown
The README download badge version still needs updating manually after a release.

### Legacy local release (fallback)

`release.sh` still exists for local builds if needed. It builds the Windows `.exe` locally, creates a GitLab Release, and uploads the binary. Use the GitHub Actions workflow instead for normal releases.
```

**After:**
```markdown
The README download badge auto-updates via shields.io — no manual step needed.

Releases are created as **drafts** — after the build completes, review the release on GitHub and click **Publish** when ready. Release notes are read from `RELEASE_NOTES.md` in the repo root. If that file is empty, notes are auto-generated from conventional commit messages since the last tag.

Pre-release tags (`v2.8-beta`, `v2.8-rc1`, etc.) are automatically flagged as pre-releases on GitHub and excluded from the "Latest" badge on the README.

### Legacy local release (fallback)

`release.sh` still exists for local builds if needed. It builds the Windows `.exe` locally, creates a GitLab Release, and uploads the binary. Use the GitHub Actions workflow instead for normal releases.
```

- [ ] **Step 2: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: update CLAUDE.md with automated release notes workflow"
```

---

## Task 5: Verify Everything Works

- [ ] **Step 1: YAML syntax check**

Run: `python3 -c "import yaml; yaml.safe_load(open('.github/workflows/release.yml')); print('YAML OK')"`
Expected: `YAML OK`

- [ ] **Step 2: Verify RELEASE_NOTES.md is readable by the workflow's sed command**

Run:
```bash
sed '/^<!--/,/-->$/d' RELEASE_NOTES.md | sed '/^$/N;/^\n$/d' | sed -e '/^[[:space:]]*$/d'
```
Expected: Four clean bullet points with no HTML comments.

- [ ] **Step 3: Verify download badge URL resolves**

Run:
```bash
curl -sI "https://img.shields.io/github/downloads/mrdavearms/bulk-pdf-extractor-and-generator/total" | head -1
```
Expected: `HTTP/2 200` (or `HTTP/1.1 200`)

- [ ] **Step 4: Run full test suite to confirm no regressions**

Run: `venv/bin/python -m pytest tests/ -v`
Expected: All 18 tests PASS

- [ ] **Step 5: Final commit if any adjustments needed**

Only if verification reveals issues. Otherwise skip.

---

## How It Works After This

### Normal release:
1. Edit `RELEASE_NOTES.md` with teacher-friendly bullet points
2. `git tag v2.8 && git push origin --tags`
3. GitHub Actions builds `.exe` + `.dmg`, creates a **draft** release
4. Review the draft on GitHub → click **Publish**
5. Clear `RELEASE_NOTES.md` for next time

### Quick release (forgot to update notes):
1. `git tag v2.8 && git push origin --tags`
2. Workflow auto-generates notes from commit messages (filtering out `docs:` and `chore:`)
3. Review draft → edit if needed → Publish

### Beta release:
1. `git tag v2.8-beta && git push origin --tags`
2. Release is flagged as pre-release — README badge stays on last stable version
3. Share the link with testers directly

---

## Risk Notes

- **Draft mode means releases are NOT immediately visible.** You must click Publish on GitHub after each build. This is intentional — it's the review step. If you ever want auto-publish, change `draft: true` to `draft: false`.
- **The `sed` command that strips HTML comments** uses a simple `<!--` to `-->` range. If `RELEASE_NOTES.md` contains `<!--` inside a bullet point (unlikely), it would be stripped. Keep comments only at the top of the file.
- **Auto-generated commit notes are developer-facing** (e.g. "fix: defer grab_set on macOS"). They're a fallback, not a replacement for hand-written teacher-friendly notes. Always try to update `RELEASE_NOTES.md` before tagging.
- **The download badge shows total downloads across ALL releases**, not per-release. This number only goes up, which is what you want for social proof.

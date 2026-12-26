"""Guards on the GitHub Actions workflow files.

Pushing a v* tag runs release.yml, which builds and publishes to teachers
straight away. That job cannot be run without a tag, which only Dave pushes,
so these tests check the files themselves on every push:

- every action is pinned to a full commit hash (a moved tag such as `v7`
  cannot swap in different code between the tests and a release);
- workflows start read-only, and only the publishing job may write;
- no `run:` script has a `${{ github.* }}` or `${{ inputs.* }}` expression
  pasted into it (values reach the shell through `env:` instead);
- the names other things depend on are still there: the `test` job (the
  required status check on `main`), the v* tag trigger, the asset names and
  `latest.json`;
- build-check.yml builds and starts the apps but can publish nothing.
"""
import re
import unittest
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).parent.parent / ".github" / "workflows"
PINNED = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[0-9a-f]{40}$")
# A hash pin with the version it stands for in a trailing comment.
PINNED_LINE = re.compile(r"uses:\s*\S+@[0-9a-f]{40}\s+#\s*v\d+(\.\d+)*\s*$")
UNSAFE_IN_RUN = ("${{ github.", "${{github.", "${{ inputs.", "${{inputs.")
WRITE_SCOPES = {"contents": "write", "pull-requests": "write"}


def _load(name):
    data = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    # PyYAML reads the bare key `on` as the boolean True.
    if True in data:
        data["on"] = data.pop(True)
    return data


def _steps(workflow):
    for job_name, job in workflow["jobs"].items():
        for step in job.get("steps", []):
            yield job_name, step


class TestEveryWorkflow(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.names = sorted(p.name for p in WORKFLOWS.glob("*.yml"))
        cls.workflows = {name: _load(name) for name in cls.names}

    def test_expected_workflows_exist(self):
        self.assertEqual(self.names, ["build-check.yml", "release.yml", "test.yml"])

    def test_every_action_is_pinned_to_a_commit_hash(self):
        loose = [f"{name} [{job}]: {step['uses']}"
                 for name, wf in self.workflows.items()
                 for job, step in _steps(wf)
                 if "uses" in step and not PINNED.match(step["uses"])]
        self.assertEqual(loose, [], "actions not pinned to a 40-character commit hash")

    def test_every_pin_names_its_version_in_a_comment(self):
        # Dependabot reads the trailing comment to know which version a hash is.
        bare = [f"{name}: {line.strip()}"
                for name in self.names
                for line in (WORKFLOWS / name).read_text(encoding="utf-8").splitlines()
                if re.search(r"^\s*(-\s*)?uses:", line) and not PINNED_LINE.search(line)]
        self.assertEqual(bare, [], "pinned actions without a `# vX.Y.Z` comment")

    def test_workflow_level_permissions_are_read_only(self):
        for name, wf in self.workflows.items():
            self.assertEqual(wf.get("permissions"), {"contents": "read"},
                             f"{name}: top-level permissions must be exactly contents: read")

    def test_no_job_but_release_can_write(self):
        for name, wf in self.workflows.items():
            for job_name, job in wf["jobs"].items():
                if (name, job_name) == ("release.yml", "release"):
                    continue
                perms = job.get("permissions", {"contents": "read"})
                self.assertIsInstance(perms, dict, f"{name} [{job_name}]")
                writers = {k: v for k, v in perms.items() if v != "read" and v != "none"}
                self.assertEqual(writers, {}, f"{name} [{job_name}] must not have write access")

    def test_no_run_script_has_a_github_expression_pasted_in(self):
        unsafe = [f"{name} [{job}] {step.get('name', '(unnamed)')}"
                  for name, wf in self.workflows.items()
                  for job, step in _steps(wf)
                  if any(marker in step.get("run", "") for marker in UNSAFE_IN_RUN)]
        self.assertEqual(unsafe, [],
                         "pass github.* / inputs.* values through env:, not into the script")

    def test_no_run_script_has_any_expression_pasted_in(self):
        # Stricter than the task needs, and true today: keep it that way.
        unsafe = [f"{name} [{job}] {step.get('name', '(unnamed)')}"
                  for name, wf in self.workflows.items()
                  for job, step in _steps(wf)
                  if "${{" in step.get("run", "")]
        self.assertEqual(unsafe, [])


class TestTestsWorkflow(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.wf = _load("test.yml")

    def test_required_check_job_is_still_called_test(self):
        # Branch protection on main requires a check named `test`.
        self.assertIn("test", self.wf["jobs"])
        self.assertNotIn("name", self.wf["jobs"]["test"],
                         "a `name:` would rename the check that main requires")

    def test_runs_on_the_working_branches(self):
        self.assertEqual(self.wf["on"]["push"]["branches"], ["main", "test", "excellence"])
        self.assertEqual(self.wf["on"]["pull_request"]["branches"], ["main", "test"])


class TestReleaseWorkflow(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.wf = _load("release.yml")
        cls.text = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")

    def test_only_v_tags_trigger_a_release(self):
        self.assertEqual(self.wf["on"], {"push": {"tags": ["v*"]}})

    def test_only_the_release_job_can_write(self):
        jobs = self.wf["jobs"]
        self.assertEqual(sorted(jobs),
                         ["build-macos", "build-windows", "check-tag", "release"])
        self.assertEqual(jobs["check-tag"]["permissions"], {"contents": "read"})
        self.assertEqual(jobs["build-windows"]["permissions"], {"contents": "read"})
        self.assertEqual(jobs["build-macos"]["permissions"], {"contents": "read"})
        self.assertEqual(jobs["release"]["permissions"], WRITE_SCOPES)
        self.assertEqual(jobs["release"]["needs"], ["build-windows", "build-macos"])

    def test_nothing_is_built_until_the_tag_is_checked(self):
        jobs = self.wf["jobs"]
        self.assertEqual(jobs["build-windows"]["needs"], "check-tag")
        self.assertEqual(jobs["build-macos"]["needs"], "check-tag")

    def test_release_step_publishes_the_same_three_files(self):
        step = next(s for _, s in _steps(self.wf) if s.get("name") == "Create GitHub Release")
        self.assertTrue(step["uses"].startswith("softprops/action-gh-release@"))
        self.assertIs(step["with"]["draft"], False)
        self.assertEqual(step["with"]["files"].split(), [
            "artifacts/Bulk.PDF.Generator.exe",
            "artifacts/Bulk.PDF.Generator.macOS.dmg",
            "artifacts/latest.json",
        ])
        self.assertIn("## What's new in ${{ github.ref_name }}", step["with"]["body"])

    def test_manifest_step_still_writes_latest_json_with_a_version_key(self):
        step = next(s for _, s in _steps(self.wf)
                    if s.get("name") == "Write update-check manifest")
        self.assertIn('{"version": "%s"', step["run"])
        self.assertIn("> artifacts/latest.json", step["run"])
        self.assertEqual(step["env"]["TAG_NAME"], "${{ github.ref_name }}")

    def test_pyinstaller_pin_is_unchanged(self):
        self.assertEqual(self.text.count("pip install pyinstaller==6.22.3"), 2)

    def test_tag_reaches_scripts_through_env_only(self):
        for _, step in _steps(self.wf):
            if "TAG_NAME" in step.get("run", ""):
                self.assertEqual(step.get("env", {}).get("TAG_NAME"),
                                 "${{ github.ref_name }}", step.get("name"))


class TestBuildCheckWorkflow(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.wf = _load("build-check.yml")
        cls.text = (WORKFLOWS / "build-check.yml").read_text(encoding="utf-8")
        cls.release_text = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")

    def test_triggers(self):
        self.assertEqual(self.wf["on"], {"push": {"branches": ["excellence"]},
                                         "workflow_dispatch": None})

    def test_job_names_do_not_collide_with_required_checks(self):
        names = set(self.wf["jobs"])
        self.assertEqual(names, {"build-check-windows", "build-check-macos"})
        self.assertEqual(self.wf["jobs"]["build-check-windows"]["runs-on"], "windows-latest")
        self.assertEqual(self.wf["jobs"]["build-check-macos"]["runs-on"], "macos-latest")

    def test_it_can_publish_nothing(self):
        for banned in ("contents: write", "pull-requests: write", "action-gh-release",
                       "gh release", "gh pr", "git push", "git tag", "latest.json",
                       "secrets."):
            self.assertNotIn(banned, self.text, f"build-check.yml must not contain {banned!r}")
        allowed = {"actions/checkout", "actions/setup-python", "actions/upload-artifact"}
        used = {step["uses"].split("@")[0] for _, step in _steps(self.wf) if "uses" in step}
        self.assertEqual(used - allowed, set())

    def test_it_builds_the_way_a_release_does(self):
        for line in ("pip install -r requirements.txt",
                     "pip install pyinstaller==6.22.3",
                     "python _generate_version.py",
                     "python -m PyInstaller BulkPDFGenerator.spec --clean --noconfirm",
                     "python -m PyInstaller BulkPDFGenerator_mac.spec --clean --noconfirm",
                     'codesign --force --deep --sign - "dist/Bulk PDF Generator.app"'):
            self.assertIn(line, self.release_text, f"release.yml no longer has: {line}")
            self.assertIn(line, self.text, f"build-check.yml must match release.yml: {line}")
        for _, step in _steps(self.wf):
            if step.get("uses", "").startswith("actions/setup-python@"):
                self.assertEqual(step["with"]["python-version"], "3.13")

    def test_each_job_runs_the_app_in_smoke_mode_and_needs_the_marker(self):
        for job_name, job in self.wf["jobs"].items():
            smoke = [s for s in job["steps"] if "BULKPDF_SMOKE_DIR" in s.get("run", "")]
            self.assertEqual(len(smoke), 1, job_name)
            self.assertIn("smoke-ok.txt", smoke[0]["run"])
            self.assertLessEqual(smoke[0]["timeout-minutes"], 10)
            self.assertLessEqual(job["timeout-minutes"], 45)

    def test_artifacts_expire_after_seven_days(self):
        uploads = [s for _, s in _steps(self.wf)
                   if s.get("uses", "").startswith("actions/upload-artifact@")]
        self.assertEqual(len(uploads), 2)
        for step in uploads:
            self.assertEqual(step["with"]["retention-days"], 7)


if __name__ == "__main__":
    unittest.main()

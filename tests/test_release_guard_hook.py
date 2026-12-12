"""The Claude Code hook that stops Claude publishing a release.

Pushing a v* tag builds and publishes to teachers straight away, and the gitlab
remote is retired. scripts/hooks/block-release.sh (wired up in
.claude/settings.json) must refuse those commands and let ordinary work through.
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
HOOK = ROOT / 'scripts' / 'hooks' / 'block-release.sh'

BLOCKED = [
    'git push origin v2.20',
    'git push --tags',
    'git push origin --follow-tags',
    'git push origin refs/tags/v2.1',
    'git status && git push origin refs/tags/v2.1',
    'git push gitlab test',
    'cd /x; git push gitlab main',
    'git -C /x push gitlab main',
    'git push --mirror backup',
    'git tag v2.20',
    'git tag -a v2.20 -m "Release"',
    'gh release create v2.2',
    'gh release upload v2.2 x.dmg',
    # A tag message containing -l must not exempt a real tag.
    'git tag -a v2.20 -m "fix -l flag"',
    # Second line of a multi-line command, and a command substitution.
    'git status\ngit push origin v2.20',
    'echo $(git push gitlab main)',
]

ALLOWED = [
    'git push origin test',
    'git push -u origin test',
    'git -C /x push origin test',
    'git tag -l v2*',
    'git tag --list',
    'git tag -d v2.20-test',
    'git log --oneline',
    'gh release view',
    'gh release list',
    # Words in a commit message are not a push.
    'git commit -m "docs: never push tags (--tags) to gitlab or git tag v2"',
]


@unittest.skipIf(shutil.which('bash') is None, 'bash not available')
class TestReleaseGuardHook(unittest.TestCase):

    def run_hook(self, command):
        payload = json.dumps({
            'tool_name': 'Bash',
            'tool_input': {'command': command, 'description': 'push gitlab v2 --tags'},
        })
        return subprocess.run(['bash', str(HOOK)], input=payload,
                              capture_output=True, text=True, timeout=10)

    def test_blocks_release_and_gitlab_commands(self):
        for command in BLOCKED:
            with self.subTest(command=command):
                result = self.run_hook(command)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn('ask Dave', result.stderr)

    def test_allows_ordinary_commands(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                result = self.run_hook(command)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_settings_wire_up_the_hook(self):
        settings = json.loads((ROOT / '.claude' / 'settings.json').read_text())
        commands = [h['command']
                    for entry in settings['hooks']['PreToolUse']
                    if entry.get('matcher') == 'Bash'
                    for h in entry['hooks']]
        self.assertTrue(any('scripts/hooks/block-release.sh' in c for c in commands))


if __name__ == '__main__':
    unittest.main()

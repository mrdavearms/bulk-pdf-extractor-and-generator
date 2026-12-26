"""The Claude Code hook that stops Claude publishing a release.

Pushing a v* tag builds and publishes to teachers straight away, and the gitlab
remote is retired. scripts/hooks/block-release.sh (wired up in
.claude/settings.json) must refuse those commands and let ordinary work through.
"""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
HOOK = ROOT / 'scripts' / 'hooks' / 'block-release.sh'


def _find_bash():
    """Git Bash on Windows (what Claude Code runs hooks with there); on Windows
    a bare `bash` is often the WSL launcher, which exits 1 with no distro."""
    if sys.platform != 'win32':
        return shutil.which('bash')
    git = shutil.which('git')
    if git:
        for candidate in (Path(git).parent.parent / 'bin' / 'bash.exe',
                          Path(git).parent.parent.parent / 'bin' / 'bash.exe'):
            if candidate.exists():
                return str(candidate)
    return None


BASH = _find_bash()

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
    # Ordinary slips found by the security review, 26 December 2026: quotes,
    # extra spaces, a git option before the verb, a wrapper word, brackets,
    # and making the tag through the GitHub API.
    "git tag 'v2.20'",
    'git push origin "v2.20"',
    'git  push  origin  v2.20',
    'git -c user.name=x tag v2.20',
    'git -c user.name=x push origin v2.20',
    'time git push origin v2.20',
    '(git push origin v2.20)',
    'gh api repos/o/r/git/refs -f ref=refs/tags/v2.20 -f sha=abc',
    # Making or changing a release through the GitHub API.
    'gh api repos/o/r/releases -f tag_name=v2.20',
    'gh api -X POST repos/o/r/releases --input body.json',
    'gh api --method=POST "repos/o/r/releases"',
    'gh api -XPATCH /repos/o/r/releases/123 -F draft=false',
    'gh api repos/o/r/releases/123 --method delete',
    "echo '{}' | gh api repos/o/r/releases --input -",
    'gh api -H "Accept: a; b" repos/o/r/releases -f "tag_name=v2.20"',
    "gh api graphql -f query='mutation { createRelease(input: {}) { x } }'",
    "gh api graphql -f query='\nmutation {\n  createRef(input: {}) { x }\n}'",
    # A tag or a query whose content is in a file the hook cannot read.
    'gh api repos/o/r/git/refs --input ref.json',
    'gh api graphql --input query.json',
    'gh api graphql -F query=@query.graphql',
    # The path and the field either side of a separator inside quotes.
    'gh api repos/o/r/releases -H "Accept: a; b" --input body.json',
    'gh api -H "Accept: a; b" repos/o/r/releases --input body.json',
    # A command substitution before the part that gives it away.
    'gh api repos/o/r/git/refs -f sha=$(git rev-parse HEAD) -f ref=refs/tags/v2.20',
    'gh api repos/o/r/git/refs -f sha="$(git rev-parse HEAD)" -f ref=refs/tags/v2.20',
    'gh api graphql -f id=$(cat id.txt) -f query="mutation { createRef }"',
    'out=$(gh api repos/o/r/git/refs -f sha=$(git rev-parse HEAD) -f ref=refs/tags/v2.20)',
    'url=$(gh api -f tag_name=$(cat VERSION) repos/o/r/releases)',
    'out=$(gh api repos/o/r/releases/1 -X $(echo DELETE))',
    # A method in a variable cannot be read, so it counts as a write.
    'gh api -X "$M" repos/o/r/releases',
    'gh api --method=$M repos/o/r/releases/1',
    # A branch name elsewhere does not excuse another ref.
    'gh api repos/o/r/git/refs -f note=refs/heads/x -f ref=$REF',
    'gh api repos/o/r/git/refs -f ref=refs/heads/x --input ref.json',
    # The words "-X GET" in a value, a later method, joined short options.
    'gh api repos/o/r/releases -f body="was -X GET before"',
    'gh api -X GET repos/o/r/releases -X POST',
    'gh api -iX POST repos/o/r/releases',
    # A comment ending in a backslash does not join the next line.
    '# note \\\ngit push origin v2.20',
    # Git options before the verb: quoted values with spaces, long options.
    'git -c user.name="A B" tag v2.20',
    "git -c user.name='A B' push origin v2.20",
    'git -c "user.name=A B" push origin v2.20',
    'git -c user.name="A; B" tag v2.20',
    r'git -c user.name="A \"B\" C" tag v2.20',
    r'git -c user.name=A\ B tag v2.20',
    'git --no-pager tag v2.20',
    'git --git-dir=/x/.git push origin v2.20',
    'git --git-dir="/x y/.git" --work-tree "/x y" push origin v2.20',
    'git --git-dir /x/.git tag v2.20',
    'git -p -C "/x y" --no-pager -c a.b="c d" push gitlab main',
    'cd /x && git --no-pager push --tags',
    'git \\\n  push origin v2.20',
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
    # Reading releases through the GitHub API.
    'gh api repos/o/r/releases',
    'gh api repos/o/r/releases/latest',
    "gh api repos/o/r/releases --jq '.[] | .tag_name'",
    'gh api "repos/o/r/releases?per_page=5&page=2"',
    'gh api -X GET repos/o/r/releases -f per_page=5',
    'gh api --method GET repos/o/r/releases -F per_page=5',
    'gh api repos/o/r/issues -f title=x',
    "gh api repos/o/r/releases --jq '.[] | select(.tag_name==\"v2.19\")'",
    'gh api repos/o/r/releases | grep -f words.txt',
    'gh api repos/o/r/releases > out.json; rm -f old.json',
    'gh api repos/o/r/git/refs -f ref=refs/heads/x -f sha=abc',
    'gh api -X PATCH repos/o/r/git/refs/heads/x -f sha=abc',
    'gh api -XGET repos/o/r/releases -f per_page=5',
    "gh api graphql -f query='{ repository(owner: 1) { releases { x } } }'",
    # Git options before the verb of ordinary commands.
    'git --no-pager log --oneline',
    'git --no-pager tag -l v2*',
    'git -c user.name="A B" push origin test',
    'git --git-dir="/x y/.git" status',
    'git -c user.name="A B" commit -m "docs: git --no-pager tag v2.20, createRelease"',
    # Words in a commit message are not a push.
    'git commit -m "docs: never push tags (--tags) to gitlab or git tag v2"',
]


@unittest.skipIf(BASH is None, 'bash (Git Bash on Windows) not available')
class TestReleaseGuardHook(unittest.TestCase):

    def run_hook(self, command):
        payload = json.dumps({
            'tool_name': 'Bash',
            'tool_input': {'command': command, 'description': 'push gitlab v2 --tags'},
        })
        return subprocess.run([BASH, str(HOOK)], input=payload,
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

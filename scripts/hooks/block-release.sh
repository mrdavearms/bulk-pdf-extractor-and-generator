#!/usr/bin/env bash
# Claude Code PreToolUse hook: refuse commands that publish to teachers or
# write to the retired GitLab remote. Pushing a v* tag builds and publishes a
# release straight away (release.yml), so only Dave runs these, himself.
#
# Reads the hook's JSON on stdin and matches the raw text, so it needs no jq
# or Python. Exit 2 blocks the command and shows stderr to Claude.
input=$(cat)

# Only look at the command string, not the description.
cmd=$(printf '%s' "$input" | sed -nE 's/.*"command"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)".*/\1/p')
[ -z "$cmd" ] && exit 0

block() {
  echo "Blocked by scripts/hooks/block-release.sh: $1" >&2
  echo "This publishes to teachers or to a retired remote. Stop and ask Dave; if he agrees, he runs it himself in his own terminal." >&2
  exit 2
}

# Split on ; & | so each simple command is checked on its own.
while IFS= read -r part; do
  # Drop leading spaces and treat "git -C <dir> push" like "git push".
  # Patterns are anchored at the start, so words inside a commit message
  # (git commit -m "... git push ...") are not mistaken for a command.
  part=$(printf '%s' "$part" | sed -E 's/^[[:space:]]+//; s/^git -C [^ ]+ /git /')
  case "$part" in
    "git push"*gitlab*|"git push"*"--mirror"*)
      block "push to the gitlab remote or a mirror push" ;;
    "git push"*--tags*|"git push"*--follow-tags*|"git push"*refs/tags*)
      block "pushing tags" ;;
    "git push"*" v"[0-9]*)
      block "pushing a v* tag" ;;
    "gh release "create*|"gh release "edit*|"gh release "upload*|"gh release "delete*)
      block "changing a GitHub release" ;;
  esac
  case "$part" in
    "git tag"*" -l"*|"git tag"*--list*|"git tag"*" -d "*) ;;
    "git tag"*" v"[0-9]*) block "creating a v* release tag" ;;
  esac
done <<< "$(printf '%s\n' "$cmd" | tr ';&|' '\n\n\n')"

exit 0

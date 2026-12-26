#!/usr/bin/env bash
# Claude Code PreToolUse hook: refuse commands that publish to teachers or
# write to the retired GitLab remote. Pushing a v* tag builds and publishes a
# release straight away (release.yml), so only Dave runs these, himself.
#
# Reads the hook's JSON on stdin and matches the raw text, so it needs no jq
# or Python. Exit 2 blocks the command and shows stderr to Claude.
#
# This guards against Claude slipping, not against someone set on getting
# round it: wrappers such as `bash -c` or `env` are not unpicked. GitHub's
# tag ruleset is no backstop for that either: it blocks changing or deleting
# an existing v* tag, but not creating a new one, and creating one is what
# publishes. So nothing on GitHub stops a new v* tag; this hook and Dave
# pushing tags himself are the controls.
input=$(cat)

# Only look at the command string, not the description.
cmd=$(printf '%s' "$input" | sed -nE 's/.*"command"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)".*/\1/p')
[ -z "$cmd" ] && exit 0

block() {
  echo "Blocked by scripts/hooks/block-release.sh: $1" >&2
  echo "This publishes to teachers or to a retired remote. Stop and ask Dave; if he agrees, he runs it himself in his own terminal." >&2
  exit 2
}

# Git's own options sit between "git" and the verb, so they are dropped while
# the quotes are still there to show where a value ends. The text is still JSON:
# a double quote reads as \" and a backslash as \\.
dquoted='\\"([^"\\]|\\\\\\"|\\[^"])*\\"'
word="([^[:space:]\"'\\;&|]|\\\\\\\\.|$dquoted|'[^']*')+"
valued="(-[cC]|--(git-dir|work-tree|namespace|super-prefix|config-env|attr-source))[[:space:]]+$word"
option="($valued|--[a-z-]+(=$word)?|-[pP])"

# Split on newlines (JSON-escaped as \n), ; & | and $( so each simple
# command is checked on its own. A backslash at the end of a line joins it to
# the next one.
parts=$(printf '%s\n' "$cmd" \
  | sed -E 's/\\\\\\n/ /g; s/\\n/;/g' \
  | sed -E "s/(^|[^[:alnum:]_.-])git([[:space:]]+$option)+[[:space:]]+/\\1git /g" \
  | sed -E 's/\$\(/;/g' | tr ';&|' '\n\n\n')

in_gh_api=
while IFS= read -r part; do
  # Patterns are anchored at the start, so words inside a commit message
  # (git commit -m "... git push ...") are not mistaken for a command.
  #
  # Ordinary slips are flattened first so they cannot hide a release command:
  # quotes are removed ("v2.20" and 'v2.20' read as v2.20), runs of spaces
  # become one, and a leading bracket or wrapper word (time, command, exec,
  # sudo) is dropped.
  part=$(printf '%s' "$part" | sed -E "s/\\\\\"//g; s/[\"']//g; s/[[:space:]]+/ /g; s/^ //; s/^[(] ?//; s/^(time|command|exec|sudo) //")
  case "$part" in
    "gh api"*) in_gh_api=yes ;;
    "git "*|"gh "*) in_gh_api= ;;
  esac
  # A quoted header or query can hold a newline or ; so what follows a
  # "gh api" is checked with it, up to the next git or gh command.
  if [ -n "$in_gh_api" ]; then
    case "$part" in
      *refs/tags/v*|*createRef*)
        block "creating a tag through the GitHub API" ;;
      *tag_name=*|*createRelease*|*updateRelease*|*deleteRelease*)
        block "changing a release through the GitHub API" ;;
    esac
  fi
  case "$part" in
    "gh api"*/releases*)
      # gh sends a POST as soon as a field or a body is given, unless the
      # method is named, so only a named GET or no field at all is a read.
      if ! printf '%s' "$part" | grep -qiE -- ' (-X|--method)[ =]?GET( |$)' \
          && printf '%s' "$part" | grep -qE -- ' (-X|--method|-[fF]|--field|--raw-field|--input)'; then
        block "changing a release through the GitHub API"
      fi ;;
  esac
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
    # Listing or deleting only when that flag comes first, so a tag message
    # that happens to contain -l does not exempt a real tag.
    "git tag -l"*|"git tag --list"*|"git tag -d "*|"git tag --delete "*) ;;
    "git tag"*" v"[0-9]*) block "creating a v* release tag" ;;
  esac
done <<< "$parts"

exit 0

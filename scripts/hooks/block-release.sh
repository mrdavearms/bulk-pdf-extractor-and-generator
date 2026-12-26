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

# Read the quotes as the shell does: inside them, a space, a newline or ; & |
# becomes _, so a quoted value stays in one piece and its words cannot pass for
# options. A backslash at the end of a line joins it to the next one.
quoted_as_one() {
  awk '{
    out = ""; q = ""; n = length($0)
    for (i = 1; i <= n; i++) {
      c = substr($0, i, 1); two = substr($0, i, 2)
      if (two == "\\\"") {                      # a double quote
        if (q == "") q = "d"; else if (q == "d") q = ""
        out = out two; i++
      } else if (two == "\\\\" && q != "s") {   # a backslash and what follows
        next_two = substr($0, i + 2, 2)
        if (next_two == "\\n") { out = out " "; i += 3 }
        else if (substr(next_two, 1, 1) == "\\") { out = out "_"; i += 3 }
        else { out = out "_"; i += 2 }
      } else if (two == "\\n") {
        out = out (q == "" ? two : "_"); i++
      } else if (c == "\\") { out = out two; i++ }
      else if (c == "\047" && q != "d") { q = (q == "s" ? "" : "s"); out = out c }
      else if (q != "" && index(" ;&|", c)) out = out "_"
      else out = out c
    }
    print out
  }'
}

# Split on newlines (JSON-escaped as \n) and ; & | so each simple command is
# checked on its own.
split() {
  sed -E 's/\\n/;/g' \
    | sed -E "s/(^|[^[:alnum:]_.-])git([[:space:]]+$option)+[[:space:]]+/\\1git /g" \
    | tr ';&|' '\n\n\n'
}

# Both readings are checked: as plain text, which also looks inside quotes and
# $( ), and with each quoted value as one word, which keeps what follows a $( )
# with the command it belongs to. Either can refuse the command.
parts=$(printf '%s\n' "$cmd" | sed -E 's/\$\(/$(;/g' | split; printf '%s\n' "$cmd" | quoted_as_one | split)

# Does this "gh api" call write? gh sends a POST as soon as a field or a body
# is given, unless the method is named. A method that is not plainly GET, such
# as one in a variable, counts as a write.
api_writes() {
  local methods
  methods=$(printf '%s' "$1" | grep -oE -- ' (-[A-Za-z]*X|--method)[ =]?[^ ]+')
  if [ -n "$methods" ]; then
    printf '%s\n' "$methods" | grep -qivE '([ =X]|method)GET$'
  else
    printf '%s' "$1" | grep -qE -- ' (-[A-Za-z]*[fF]|--field|--raw-field|--input)'
  fi
}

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
    "gh api"*refs/tags/v*|"gh api"*createRef*)
      block "creating a tag through the GitHub API" ;;
    "gh api"*tag_name=[!=]*|"gh api"*createRelease*|"gh api"*updateRelease*|"gh api"*deleteRelease*)
      block "changing a release through the GitHub API" ;;
    "gh api"*graphql*--input*|"gh api"*graphql*=@*)
      block "a GitHub API query in a file, which this hook cannot read" ;;
    "gh api"*/releases*)
      api_writes "$part" && block "changing a release through the GitHub API" ;;
    "gh api"*/git/refs*--input*)
      block "a GitHub API write to a ref in a file, which this hook cannot read" ;;
    # Cut short at a $( ): the other reading has the whole command.
    "gh api"*/git/refs*'$(') ;;
    "gh api"*/git/refs/heads/*|"gh api"*" ref=refs/heads/"*) ;;
    "gh api"*/git/refs*)
      api_writes "$part" && block "a GitHub API write to a ref that is not plainly a branch" ;;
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

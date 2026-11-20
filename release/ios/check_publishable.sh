#!/bin/sh
# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

# Run before every push of this fork (ROUND5 8I.4, decision 48). It only reads: it never pushes,
# fetches or changes anything.
#
#     release/ios/check_publishable.sh [<base> [<tip>]]
#
# Checks every commit above <base> (default: 0beedec1782, the Blender commit this fork starts
# from) up to <tip> (default: HEAD, the commit a push would publish) and fails when:
#
# 1. a commit adds or changes a file through Git LFS: its blob is an LFS pointer, or the
#    `.gitattributes` of that commit send its path through the `lfs` filter. The public fork
#    cannot hold LFS objects (decision 44); a binary that must exist gets its own path with
#    `-filter -diff -merge`.
# 2. a commit's author or committer is not the repository's `user.email`, or that address is not
#    a GitHub no-reply address.
# 3. a file changed in that range, or a commit message, holds a home path or a private
#    identifier of this Mac: the home folder, the user name in a `/Users/…` path, and the team
#    ids and device ids in the local provisioning profiles. Those are read here, from the Mac,
#    and never written anywhere.
#
# Where the branch holds Blender releases (ROUND7 U1 B3), `release/ios/upstream_base.txt` at <tip>
# records them (P1): a commit reachable from a recorded release is upstream's and is not held to the
# owner's identity, nor is its change read (P2); the files that differ from the newest recorded
# release are read whole for Git LFS pointers (one passes only if `lfs_served.txt` lists its path and
# object id: R7-16) and private strings, and each other commit's own change
# as above, except a recorded synthetic commit (P3), whose tree must be byte-identical to its
# release's or the check fails (P4). Without that file the range is <base>..<tip> as always.
#
# Exits 0 when everything passes, 1 otherwise, printing each problem.

set -u

base="${1:-0beedec1782}"
tip="${2:-HEAD}"
root="$(git rev-parse --show-toplevel)" || exit 1
cd "$root" || exit 1
for commit in "$base" "$tip"; do
  git rev-parse --verify --quiet "$commit^{commit}" >/dev/null || {
    echo "check_publishable: no commit $commit"
    exit 1
  }
done

failures=0
fail() {
  echo "FAIL: $*"
  failures=$((failures + 1))
}

# P1: the recorded upstream releases, if any.
releases="" synthetics="" newest=""
record="$(git show "$tip:release/ios/upstream_base.txt" 2>/dev/null || true)"
if [ -n "$record" ]; then
  while read -r word tag release_commit kind synthetic rest; do
    case "$word" in ''|'#'*) continue ;; esac
    if [ "$word" != release ] || [ -z "$tag" ] || [ -z "$release_commit" ] ||
        { [ -n "$kind" ] && { [ "$kind" != synthetic ] || [ -z "$synthetic" ]; }; } || [ -n "$rest" ]; then
      fail "upstream_base.txt: not \`release <tag> <commit> [synthetic <commit>]\`: $word $tag $release_commit $kind $synthetic $rest"
      continue
    fi
    if ! git rev-parse --verify --quiet "$release_commit^{commit}" >/dev/null ||
        ! git merge-base --is-ancestor "$release_commit" "$tip"; then
      fail "upstream_base.txt: release $tag ($release_commit) is not in this history"
      continue
    fi
    releases="$releases $release_commit"
    newest="$release_commit"
    if [ -n "$synthetic" ]; then
      # P4: nothing can hide in a synthetic step.
      if ! git rev-parse --verify --quiet "$synthetic^{commit}" >/dev/null ||
          ! git merge-base --is-ancestor "$synthetic" "$tip"; then
        fail "upstream_base.txt: the synthetic step to $tag ($synthetic) is not in this history"
      elif [ "$(git rev-parse "$synthetic^{tree}")" != "$(git rev-parse "$release_commit^{tree}")" ]; then
        fail "the synthetic step to $tag ($(git rev-parse --short "$synthetic")) does not have exactly $tag's tree"
      else
        synthetics="$synthetics $(git rev-parse "$synthetic")"
      fi
    fi
  done <<EOF_RECORD
$record
EOF_RECORD
fi

if [ -n "$releases" ]; then
  # P2: every commit above <base> not reachable from a recorded release.
  # shellcheck disable=SC2086
  commits="$(git rev-list "$tip" --not "$base" $releases)"
  upstream="$(( $(git rev-list --count "$base..$tip") - $(printf '%s\n' "$commits" | grep -c .) ))"
  count="$(printf '%s\n' "$commits" | grep -c .)"
  echo "Recorded releases:$(printf '%s\n' "$record" | awk '$1 == "release" {printf " %s", $2}'); synthetic steps: $(echo $synthetics | wc -w | tr -d ' ')"
  echo "Checking $count commits above $base that are not upstream's ($upstream upstream commits not held to the identity)"
else
  commits="$(git rev-list "$base..$tip")"
  count="$(printf '%s\n' "$commits" | grep -c .)"
  echo "Checking $count commits above $base"
fi

# 1. Git LFS.
lfs_checked=0
for commit in $commits; do
  case " $synthetics " in *" $commit "*) continue ;; esac
  git diff-tree --no-commit-id -r --diff-filter=AMT --no-renames --raw "$commit" |
    while IFS= read -r line; do
      blob="$(printf '%s' "$line" | awk '{print $4}')"
      path="$(printf '%s' "$line" | cut -f2-)"
      if [ "$(git check-attr --source="$commit" filter -- "$path" | sed 's/.*: filter: //')" = "lfs" ]; then
        echo "FAIL: $(git rev-parse --short "$commit") sends $path through Git LFS (.gitattributes)"
      fi
      size="$(git cat-file -s "$blob" 2>/dev/null || echo 0)"
      if [ "$size" -lt 1024 ] &&
          git cat-file -p "$blob" 2>/dev/null | head -n 1 | grep -q '^version https://git-lfs'; then
        echo "FAIL: $(git rev-parse --short "$commit") stores $path as a Git LFS pointer"
      fi
    done
  lfs_checked=$((lfs_checked + 1))
done >"${TMPDIR:-/tmp}/check_publishable_lfs.$$"
if [ -s "${TMPDIR:-/tmp}/check_publishable_lfs.$$" ]; then
  cat "${TMPDIR:-/tmp}/check_publishable_lfs.$$"
  failures=$((failures + $(grep -c . "${TMPDIR:-/tmp}/check_publishable_lfs.$$")))
fi
rm -f "${TMPDIR:-/tmp}/check_publishable_lfs.$$"
echo "Git LFS: $lfs_checked commits read"
if [ -n "$newest" ]; then
  # P3: what the tree holds beyond the newest release, read whole at <tip>.
  # A pointer passes only if its path and object id are on `lfs_served.txt` at <tip>: an object
  # Blender's large-file server serves (ROUND7 R7-16, U1 C4; `check_lfs_served.py` asks it).
  served="$(git show "$tip:release/ios/lfs_served.txt" 2>/dev/null | awk '!/^#/ && NF == 4 {print $1 " " $2}')"
  pointers=0 listed=0
  for path in $(git diff --name-only --diff-filter=AMT "$newest" "$tip"); do
    size="$(git cat-file -s "$tip:$path" 2>/dev/null || echo 0)"
    if [ "$size" -lt 1024 ] &&
        git cat-file -p "$tip:$path" 2>/dev/null | head -n 1 | grep -q '^version https://git-lfs'; then
      oid="$(git cat-file -p "$tip:$path" | sed -n 's/^oid sha256://p')"
      if printf '%s\n' "$served" | grep -qxF "$path $oid"; then
        listed=$((listed + 1))
      else
        fail "$path differs from the newest release and is a Git LFS pointer not on lfs_served.txt"
        pointers=$((pointers + 1))
      fi
    fi
  done
  echo "Git LFS: the files that differ from the newest release read ($listed pointers served by Blender's server and listed, $pointers not)"
fi

# 2. Identity.
email="$(git config user.email)"
case "$email" in
  *@users.noreply.github.com) ;;
  *) fail "the repository's user.email is not a GitHub no-reply address" ;;
esac
others=""
if [ -n "$commits" ]; then
  # shellcheck disable=SC2086
  others="$(git log --no-walk=unsorted --format='%h %ae%n%h %ce' $commits | awk -v email="$email" '$2 != email')"
fi
if [ -n "$others" ]; then
  printf '%s\n' "$others" | while IFS= read -r line; do
    echo "FAIL: commit ${line%% *} has an author or committer other than user.email"
  done
  failures=$((failures + $(printf '%s\n' "$others" | grep -c .)))
fi
echo "Identity: every author and committer checked"

# 3. Private strings. Gathered from this Mac; printed only by kind.
patterns="${TMPDIR:-/tmp}/check_publishable_patterns.$$"
: >"$patterns"
printf '%s\n' "$HOME" >>"$patterns"
user_name="$(basename "$HOME")"
[ -n "$user_name" ] && printf '/Users/%s\n' "$user_name" >>"$patterns"
for profile in "$HOME/Library/Developer/Xcode/UserData/Provisioning Profiles/"*.mobileprovision \
    "$HOME/Library/MobileDevice/Provisioning Profiles/"*.mobileprovision; do
  [ -f "$profile" ] || continue
  values="$(security cms -D -i "$profile" 2>/dev/null | /usr/bin/python3 -I -c '
import plistlib, sys
data = plistlib.loads(sys.stdin.buffer.read())
for key in ("TeamIdentifier", "ProvisionedDevices"):
    for value in data.get(key, []):
        print(value)
')"
  if [ -z "$values" ]; then
    # A profile that cannot be read would let its ids through unchecked.
    fail "could not read the team and device ids of a provisioning profile: $(basename "$profile")"
    continue
  fi
  printf '%s\n' "$values" >>"$patterns"
done
sort -u -o "$patterns" "$patterns"
echo "Private strings: $(grep -c . "$patterns") gathered from this Mac"

# A `/Users/<name>/` path is a home path, except `/Users/Shared/`: macOS's shared folder, which is
# no one's (the iPad libraries are built under `/Users/Shared/satsuma3d` so they name no one's home;
# ROUND7 U2b). The exact home folder of this Mac is still among the private strings above.
holds_home_path() {
  sed 's#/Users/Shared/##g' | grep -q -E '/Users/[A-Za-z0-9._-]+/'
}

files="$(git diff --name-only --diff-filter=AMT "${newest:-$base}" "$tip")"
if [ -n "$files" ]; then
  hits="$(printf '%s\n' "$files" | tr '\n' '\0' |
    xargs -0 git grep -l -F -f "$patterns" "$tip" -- 2>/dev/null | sed "s/^$tip://")"
  generic=""
  for path in $(printf '%s\n' "$files" | tr '\n' '\0' |
      xargs -0 git grep -l -E '/Users/[A-Za-z0-9._-]+/' "$tip" -- 2>/dev/null | sed "s/^$tip://"); do
    git show "$tip:$path" | holds_home_path && generic="$generic $path"
  done
  for path in $hits; do
    fail "$path holds a private string of this Mac (home path, team id or device id)"
  done
  for path in $generic; do
    case " $hits " in *" $path "*) continue ;; esac
    fail "$path holds a home path (/Users/<name>/)"
  done
fi
for commit in $commits; do
  message="$(git log -1 --format=%B "$commit")"
  if printf '%s\n' "$message" | grep -q -F -f "$patterns" ||
      printf '%s\n' "$message" | holds_home_path; then
    fail "the message of $(git rev-parse --short "$commit") holds a home path, team id or device id"
  fi
done
rm -f "$patterns"
echo "Private strings: $(printf '%s\n' "$files" | grep -c .) changed files and $count messages read"

if [ "$failures" -ne 0 ]; then
  echo "Not publishable: $failures problems"
  exit 1
fi
echo "Publishable"
exit 0

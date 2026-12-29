#!/usr/bin/env bash
# Prove a guard catches a real past mistake: check that HEAD passes, put the mistake
# back in a temporary checkout, then check that the guard fails as expected.
#
#   prove-guard.sh <fix-commit | mistake.patch> <expected-text> -- <check command...>
#
#   <fix-commit>     the commit that fixed the mistake; its *.rs changes are reversed
#   <mistake.patch>  use this when the reversal conflicts: a patch that adds the mistake
#   <expected-text>  fixed string the guard prints, e.g. 'disallowed method `std::env::var`'
#
# Only committed changes are tested. Both checks share a temporary Cargo cache.
# Exit: 0 proven, 1 not proven, 2 could not run the proof.
set -uo pipefail

usage() { sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; }
case "${1-}" in -h|--help) usage; exit 0 ;; esac
[[ $# -ge 4 && $3 == -- && -n $2 ]] || { usage >&2; exit 2; }
mistake=$1 expected=$2; shift 3

root=$(git rev-parse --show-toplevel) || exit 2
prefix=$(git rev-parse --show-prefix) || exit 2
head=$(git rev-parse --verify HEAD) || exit 2
# A Git hook can export variables that point Git at the caller's index.
while IFS= read -r name; do unset "$name"; done < <(git rev-parse --local-env-vars)
tmp=$(mktemp -d) || exit 2
[[ $tmp == /* ]] || tmp=$PWD/$tmp
tree=$tmp/checkout patch=$tmp/mistake.patch out=$tmp/check.log
cleanup() {
  rm -rf -- "$tmp" || { echo "could not remove $tmp" >&2; exit 2; }
}
trap cleanup EXIT
trap 'exit 2' INT TERM HUP

if [[ -f $mistake ]]; then
  cat -- "$mistake" >"$patch" || exit 2
  reverse=()
else
  sha=$(git -C "$root" rev-parse --verify --quiet --end-of-options "$mistake^{commit}") || {
    echo "not a commit or file: $mistake" >&2; exit 2; }
  # First parent, so a merge commit reverses everything the merge brought in.
  git -C "$root" diff --binary "$sha^1" "$sha" -- '*.rs' >"$patch" || exit 2
  reverse=(-R)
fi
[[ -s $patch ]] || { echo "nothing to apply: no *.rs changes in $mistake" >&2; exit 2; }

# Borrow local Git objects for these two checks. The refs and index are private.
git clone -q --shared --no-checkout -- "$root" "$tree" || exit 2
git -C "$tree" -c core.hooksPath=/dev/null checkout -q --detach "$head" || exit 2
[[ -d "$tree/$prefix" ]] || { echo "working directory missing from HEAD" >&2; exit 2; }
export CARGO_TARGET_DIR="$tree/target" CARGO_BUILD_BUILD_DIR="$tree/target"
run() { (cd "$tree/$prefix" && "$@") >"$out" 2>&1; }

echo "== HEAD must pass: $*"
if ! run "$@"; then
  tail -20 "$out"
  echo "NOT PROVEN: the check already fails on HEAD, so a failure would prove nothing" >&2; exit 1
fi

git -C "$tree" diff --quiet "$head" -- || {
  echo "baseline check changed tracked files" >&2; exit 2; }
git -C "$tree" apply --index ${reverse[@]+"${reverse[@]}"} "$patch" || {
  echo "the mistake no longer applies; write it by hand as a patch and pass that file" >&2; exit 2; }

echo "== mistake restored, must fail with: $expected"
if run "$@"; then
  echo "NOT PROVEN: the check passes with the mistake in place" >&2; exit 1
fi
if ! grep -F -- "$expected" "$out"; then
  tail -20 "$out"
  echo "NOT PROVEN: the check failed, but not with the expected text" >&2; exit 1
fi
echo "PROVEN"

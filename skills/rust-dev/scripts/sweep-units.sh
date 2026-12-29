#!/usr/bin/env bash
# Remove build units that cargo has not read for N days (Cargo 1.100+ layout:
# <target>/[<triple>/]<profile>/build/<pkg>/<hash>/). Dry run unless --delete is given.
#
# Usage: sweep-units.sh [--delete] [--days N] [target-dir]
#
# A unit keeps its fingerprint and its outputs in one directory, so removing it
# only makes cargo rebuild that unit. "Not read" relies on file access times: on
# a filesystem that doesn't record them (e.g. noatime), units still in use look
# old and get rebuilt. Run it while no cargo process is running.
set -euo pipefail

delete=0 days=14 target=
while [ $# -gt 0 ]; do
  case "$1" in
    --delete) delete=1 ;;
    --days) [[ $# -gt 1 ]] || { echo "--days needs a value" >&2; exit 2; }
            days=$2; shift ;;
    -h|--help) sed -n '2,10s/^# \{0,1\}//p' "$0"; exit 0 ;;
    -*) echo "unknown option: $1" >&2; exit 2 ;;
    *) [[ -z $target && -n $1 ]] || { echo "expected one target directory" >&2; exit 2; }
       target=$1 ;;
  esac
  shift
done
[[ $days =~ ^[1-9][0-9]*$ ]] || { echo "--days needs a positive integer" >&2; exit 2; }
target=${target:-target}
while [[ $target == */ ]]; do target=${target%/}; done
tag=$target/CACHEDIR.TAG
if [[ ! -d $target || -L $target || ! -f $tag || -L $tag ]] ||
   ! head -n 1 "$tag" | grep -q '^Signature: 8a477f597d28d172789f06886806bc55'; then
  echo "missing cache tag or symlinked target: $target" >&2
  exit 2
fi

# A '*' in find -path can span directories. Match the full relative layout
# before considering any removal, and abort if traversal itself fails.
list=$(mktemp)
trap 'rm -f -- "$list"' EXIT
find "$target" -mindepth 5 -maxdepth 6 -type d -name fingerprint -prune -print0 >"$list"
units=0 stale=0 kb=0
while IFS= read -r -d '' fp; do
  relative=${fp#"$target"/}
  [[ $relative =~ ^([^/]+/)?[^/]+/build/[^/]+/[0-9a-f]{16}/fingerprint$ ]] || continue
  units=$((units + 1))
  # An empty or unreadable fingerprint cannot establish a unit's age.
  first=$(find "$fp" -type f -print -quit)
  [[ -n $first ]] || continue
  recent=$(find "$fp" \( -type l -o \( -type f \( -atime "-$days" -o -mtime "-$days" \) \) \) -print -quit)
  [[ -z $recent ]] || continue
  unit="${fp%/fingerprint}"
  size=$(du -sk "$unit" | cut -f1)
  stale=$((stale + 1)) kb=$((kb + size))
  if [ "$delete" = 1 ]; then rm -rf -- "$unit"; else echo "$unit"; fi
done <"$list"

if [ "$units" = 0 ]; then
  echo "no matching build units found, check the target layout" >&2
  exit 1
fi
[ "$delete" = 1 ] && verb=removed || verb="would remove"
echo "$verb $stale of $units units, $((kb / 1024)) MB"

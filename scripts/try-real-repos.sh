#!/bin/sh
# Runs this golden-run on fresh copies of the repos it was made from, against
# the recordings they already have.
#
#   scripts/try-real-repos.sh                    all of them
#   scripts/try-real-repos.sh cpp98 cpp98-00     settings, then repos
#   CXX=clang++ scripts/try-real-repos.sh cpp98 cpp98-02
set -eu
here=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)

if [ $# = 0 ]; then
  "$0" cpp98 cpp98-00 cpp98-01 cpp98-02 cpp98-03 cpp98-04 cpp98-05 cpp98-06 cpp98-07 cpp98-08
  exec "$0" python-data python-data-0 python-data-1 python-data-2 python-data-3 python-data-4
fi

settings=$1
shift
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
failed=0

for repo in "$@"; do
  echo "== $repo"
  git clone -q --depth 1 "https://github.com/manuel-software/$repo.git" "$work/$repo"
  cp "$here/examples/$settings.cfg" "$work/$repo/golden.cfg"
  "${PYTHON:-python3}" "$here/golden_run.py" --config "$work/$repo/golden.cfg" || failed=1
done

exit $failed

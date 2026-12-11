#!/usr/bin/env bash
# Saves (or removes) ONE result file on the `collected` data branch. Used by the "Yearly question check" workflow.
#
#   push_collected.sh DIR NAME SOURCE_FILE "commit message"      add DIR/NAME on the branch (DIR: myschool | myschool-theory | waec)
#   push_collected.sh --remove DIR NAME                          take DIR/NAME off the branch again (used when an import failed,
#                                                                so the next run collects those questions again)
#
# Run a COPY of this script (cp tools/push_collected.sh /tmp/pc.sh): it switches branches, so the file would vanish under bash.
# Retries a few times because other collectors may push to the same branch. Nothing to commit = success, no empty commits.
set -euo pipefail
mode=add
if [ "${1:-}" = "--remove" ]; then mode=remove; shift; fi
dir="${1:?dir}"; name="${2:?name}"; src="${3:-}"; msg="${4:-collector $name}"
case "$dir" in myschool|myschool-theory|waec) ;; *) echo "Bad folder: $dir"; exit 1;; esac
case "$name" in *[!A-Za-z0-9._-]*|"") echo "Bad file name: $name"; exit 1;; esac
if [ "$mode" = add ] && [ ! -s "$src" ]; then echo "Nothing to save ($src is empty)."; exit 0; fi

git config user.name "collector"
git config user.email "collector@users.noreply.github.com"
for i in 1 2 3 4 5; do
  git fetch origin collected || true
  if git rev-parse --verify origin/collected >/dev/null 2>&1; then
    git checkout -q -B collected origin/collected
  else
    if [ "$mode" = remove ]; then echo "No collected branch; nothing to remove."; exit 0; fi
    git checkout -q --orphan collected
    git rm -rfq . >/dev/null 2>&1 || true
  fi
  if [ "$mode" = add ]; then
    mkdir -p "$dir"
    cp "$src" "$dir/$name"
    git add "$dir/$name"
  else
    git rm -q --ignore-unmatch "$dir/$name"
  fi
  if git diff --cached --quiet; then echo "Nothing to commit."; exit 0; fi
  git commit -q -m "$msg"
  if git push origin collected; then echo "Saved on the collected branch: $dir/$name ($mode)."; exit 0; fi
  sleep $((i * 5))
done
echo "Could not push to the collected branch."
exit 1

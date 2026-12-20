#!/usr/bin/env bash
# Open an autonomous PR from the current working tree.
# Usage: tools/autopr.sh <branch> "<commit message>" "<PR title>" ["<PR body>"]
# The PR gets the label "autopr". CI runs the fast test suite. On success the
# Auto-merge workflow merges the PR with squash and deletes the branch.
set -euo pipefail

if [ "$#" -lt 3 ]; then
  echo "usage: tools/autopr.sh <branch> <commit-message> <pr-title> [pr-body]" >&2
  exit 2
fi

BRANCH="$1"
MSG="$2"
TITLE="$3"
BODY="${4:-$TITLE}"

if ! git diff --quiet || ! git diff --cached --quiet || [ -n "$(git status --porcelain)" ]; then
  :
else
  echo "nothing to commit" >&2
  exit 1
fi

git switch -c "$BRANCH"
git add -A
git commit -m "$MSG"
git push -u origin "$BRANCH"
gh pr create --base main --head "$BRANCH" --title "$TITLE" --body "$BODY" --label autopr
echo "PR created. CI will run, then the Auto-merge workflow merges it on success."

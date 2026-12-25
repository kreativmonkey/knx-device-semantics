set positional-arguments

# List available commands
default:
    @just --list

[group('test')]
test:
    uv run pytest

[group('lint')]
lint:
    uv run ruff check
    uv run ruff format --check
    uv run pyright

[group('validate')]
validate:
    uv run kds validate

[group('run')]
build:
    uv run kds build

[group('run')]
scaffold file *args:
    uv run kds scaffold "$@"

[group('run')]
fingerprint file *args:
    uv run kds fingerprint "$@"

# Publish today's release from main, optionally specifying a positive suffix
[group('release')]
release *n:
    #!/usr/bin/env bash
    set -euo pipefail
    fail() { echo "$1" >&2; exit 1; }
    [[ $(git branch --show-current) == main ]] || fail "Release from main only."
    status=$(git status --porcelain)
    [[ -z $status ]] || fail "Release requires a clean working tree."
    git fetch --tags origin
    commit=$(git rev-parse HEAD)
    [[ $commit == $(git rev-parse origin/main) ]] || fail "Sync main with origin/main first."
    tag=$(uv run kds release next-version)
    if (( $# )); then
      [[ $# == 1 && $1 =~ ^[1-9][0-9]*$ ]] || fail "Usage: just release [positive integer]"
      tag="${tag:0:11}.$1"
      if git show-ref --verify --quiet "refs/tags/$tag"; then fail "$tag already exists."; fi
    fi
    just lint
    just test
    uv run kds schema export --check
    just validate
    uv run kds build --data-version "${tag#v}"
    git tag -a "$tag" -m "Release $tag" "$commit"
    git push origin "refs/tags/$tag"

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

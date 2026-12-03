#!/bin/sh
# Claude Wrapped, straight from the terminal:
#
#   curl -fsSL https://wrapped.zachnguyen.com | sh
#
# Fetches the code into a temporary folder, runs it, and deletes the folder.
# Options go after "sh -s --", for example:  ... | sh -s -- --demo
#
#   --install    keep it, as a "claude-wrapped" command in ~/.local/bin
#   --uninstall  remove that command again
#
# Everything lives in functions and starts on the last line, so a download that
# gets cut off halfway runs nothing.

set -eu

URL="${CLAUDE_WRAPPED_URL:-https://wrapped.zachnguyen.com/claude-wrapped.tar.gz}"
TMP=""

say() { printf '%s\n' "claude-wrapped: $*" >&2; }
die() { say "$*"; exit 1; }
cleanup() { [ -z "$TMP" ] || rm -rf "$TMP"; }

find_python() {
    for p in python3 python3.14 python3.13 python3.12 python3.11 python3.10 python3.9 python; do
        if "$p" -c 'import sys; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1; then
            command -v "$p"
            return 0
        fi
    done
    return 1
}

fetch() {
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL "$URL" -o "$1"
    elif command -v wget >/dev/null 2>&1; then
        wget -qO "$1" "$URL"
    else
        die "needs curl or wget."
    fi
}

install_to_home() {
    share="$HOME/.local/share/claude-wrapped"
    bin="$HOME/.local/bin"
    mkdir -p "$share" "$bin"
    rm -rf "$share/claude_wrapped"
    cp -R "$1/claude_wrapped" "$share/"
    cp "$1/launch.py" "$share/"
    cat >"$bin/claude-wrapped" <<EOF
#!/bin/sh
if [ "\${1:-}" = --uninstall ]; then
    rm -rf "\$HOME/.local/share/claude-wrapped" "\$HOME/.local/bin/claude-wrapped" "\${XDG_CACHE_HOME:-\$HOME/.cache}/claude-wrapped"
    echo "claude-wrapped: removed." >&2
    exit 0
fi
python="$2"
[ -x "\$python" ] || python=python3
exec "\$python" "\$HOME/.local/share/claude-wrapped/launch.py" "\$@"
EOF
    chmod +x "$bin/claude-wrapped"
    say "installed. Run it with: claude-wrapped"
    case ":$PATH:" in
        *":$bin:"*) ;;
        *) say "$bin isn't on your PATH yet. Until it is, run: $bin/claude-wrapped" ;;
    esac
}

main() {
    install=no
    case "${1:-}" in
        --install) install=yes ;;
        --uninstall)
            rm -rf "$HOME/.local/share/claude-wrapped" "$HOME/.local/bin/claude-wrapped" "${XDG_CACHE_HOME:-$HOME/.cache}/claude-wrapped"
            say "removed."
            return 0
            ;;
    esac

    python=$(find_python) || die "needs Python 3.9 or newer. Get it from https://www.python.org/downloads/"

    TMP=$(mktemp -d)
    trap cleanup EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM HUP

    fetch "$TMP/src.tar.gz" || die "couldn't download $URL"
    mkdir "$TMP/src"
    tar -xzf "$TMP/src.tar.gz" -C "$TMP/src" --strip-components=1 || die "the download was damaged. Try again."
    [ -f "$TMP/src/claude_wrapped/cli.py" ] || die "the download is missing files. Try again."
    printf '%s\n' 'import sys' 'from claude_wrapped.cli import main' 'sys.exit(main())' >"$TMP/src/launch.py"

    if [ "$install" = yes ]; then
        # Not the one from a virtual environment, which might get deleted.
        python=$("$python" -c 'import sys; print(getattr(sys, "_base_executable", "") or sys.executable)')
        install_to_home "$TMP/src" "$python"
        return 0
    fi

    # Piped into sh, stdin is this script, so read keys from the terminal itself.
    # --no-cache because a one-off run shouldn't leave anything behind.
    if [ ! -t 0 ] && [ -t 1 ] && (: </dev/tty) 2>/dev/null; then
        "$python" -B "$TMP/src/launch.py" --no-cache "$@" </dev/tty
    else
        "$python" -B "$TMP/src/launch.py" --no-cache "$@"
    fi
}

main "$@"

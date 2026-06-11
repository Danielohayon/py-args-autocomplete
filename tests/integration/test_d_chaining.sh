#!/usr/bin/env bash
# Verifies `complete -D` cooperation with the bash-completion package.
# Needs bash >= 4.2 and bash-completion installed (Linux CI; macOS bash 3.2
# has no -D and uses per-command registration only).
set -euo pipefail

fail() { echo "FAIL: $1" >&2; exit 1; }

for candidate in /usr/share/bash-completion/bash_completion /etc/bash_completion; do
    if [ -f "$candidate" ]; then
        # shellcheck disable=SC1090
        source "$candidate"
        break
    fi
done
declare -F _completion_loader >/dev/null || fail "bash-completion did not load"

eval "$(py-args-autocomplete init bash)"

complete -p -D 2>/dev/null | grep -q _pyac_default \
    || fail "our default dispatcher does not own -D after init"

# A python-shebang command gets bound to our completer on first dispatch.
workdir=$(mktemp -d)
trap 'rm -rf "$workdir"' EXIT
printf '#!/usr/bin/env python3\nprint(1)\n' > "$workdir/fakecli"
chmod +x "$workdir/fakecli"
PATH="$workdir:$PATH"

set +e
_pyac_default fakecli; rc=$?
set -e
[ "$rc" -eq 124 ] || fail "dispatcher should return 124 after binding (got $rc)"
complete -p fakecli 2>/dev/null | grep -q '_pyac' \
    || fail "fakecli was not bound to our completer"

# A non-python command chains through to bash-completion's loader.
set +e
COMP_WORDS=(git); COMP_CWORD=0 _pyac_default git
set -e
if complete -p git 2>/dev/null | grep -q '_pyac'; then
    fail "git was wrongly claimed by our completer"
fi

echo "OK: -D dispatch binds python commands and chains the rest"

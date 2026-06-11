#!/bin/bash
# Compatibility shim: py-args-autocomplete v2.
#
# v1 was implemented entirely in this file and sourced from ~/.bashrc.
# v2 is a pip-installed Python engine; this shim keeps old `source` lines
# working by delegating to `py-args-autocomplete init bash`.
#
# Fresh installs should instead use:
#     pipx install py-args-autocomplete
#     eval "$(py-args-autocomplete init bash)"     # ~/.bashrc
#     eval "$(py-args-autocomplete init zsh)"      # ~/.zshrc

if command -v py-args-autocomplete >/dev/null 2>&1; then
    eval "$(py-args-autocomplete init bash)"
elif python3 -c "import py_args_autocomplete" >/dev/null 2>&1; then
    eval "$(python3 -m py_args_autocomplete init bash)"
else
    echo "py-args-autocomplete v2 needs the Python engine installed:" >&2
    echo "    pipx install py-args-autocomplete    (or: pip install --user py-args-autocomplete)" >&2
    return 0 2>/dev/null || exit 0
fi

# v1 helper functions, kept as no-ops so old dotfiles don't error.
register_python_command() {
    echo "py-args-autocomplete v2 registers python commands automatically; 'register_python_command' is a no-op (see: py-args-autocomplete doctor)" >&2
}
detect_venv_commands() {
    echo "py-args-autocomplete v2 detects venv commands automatically on Tab; 'detect_venv_commands' is a no-op" >&2
}
list_registered_commands() {
    echo "py-args-autocomplete v2 completes python/python3 plus any python-shebang command on PATH automatically (bash >= 4.1 or zsh)"
}

"""Shell completion scripts and candidates for the Strix CLI."""

from __future__ import annotations

import sys

from strix.interface.terminal_text import sanitize_terminal_text


_ROOT_COMMANDS = ("auth", "review-ca", "view", "completions", "completion")


def run_completions(argv: list[str]) -> int:
    """Print a shell integration script or hidden completion candidates."""
    if argv and argv[0] == "--candidates":
        for candidate in completion_candidates(argv[1:]):
            sys.stdout.write(candidate + "\n")
        return 0
    if not argv or argv[0] in ("-h", "--help", "help"):
        sys.stdout.write(
            "Usage: strix completions <zsh|bash|fish>\n\n"
            "Enable tab completion for the current shell:\n"
            "  zsh:  source <(strix completions zsh)\n"
            "  bash: source <(strix completions bash)\n"
            "  fish: strix completions fish | source\n"
        )
        return 0
    shell = argv[0].lower()
    scripts = {"zsh": _zsh_script, "bash": _bash_script, "fish": _fish_script}
    generator = scripts.get(shell)
    if generator is None:
        sys.stderr.write(
            f"Unknown shell: {sanitize_terminal_text(shell)}. Choose zsh, bash, or fish.\n"
        )
        return 2
    sys.stdout.write(generator())
    return 0


def completion_candidates(words: list[str]) -> list[str]:
    """Return candidates for words after the ``strix`` executable."""
    if len(words) > 1:
        return []
    prefix = words[0] if words else ""
    return sorted(command for command in _ROOT_COMMANDS if command.startswith(prefix))


def _zsh_script() -> str:
    return r"""#compdef strix
_strix() {
  local -a candidates
  candidates=("${(@f)$($words[1] completions --candidates "${words[@]:2}")}")
  _describe 'strix' candidates
}
compdef _strix strix
"""


def _bash_script() -> str:
    return r"""_strix_completion() {
  local -a candidates
  local candidate
  while IFS= read -r candidate; do
    candidates+=("$candidate")
  done < <(strix completions --candidates "${COMP_WORDS[@]:1:$COMP_CWORD}")
  COMPREPLY=("${candidates[@]}")
  for candidate in "${COMPREPLY[@]}"; do
    if [[ $candidate == */ ]]; then
      if type compopt >/dev/null 2>&1; then
        compopt -o nospace
      fi
      break
    fi
  done
}
complete -F _strix_completion strix
"""


def _fish_script() -> str:
    return r"""function __strix_candidates
  set -l words (commandline -opc)
  set -e words[1]
  command strix completions --candidates $words (commandline -ct)
end
complete -c strix -f -a '(__strix_candidates)'
"""

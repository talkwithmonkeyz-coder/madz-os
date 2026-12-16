# shellcheck shell=bash
# Madz OS shell integration (bash + zsh)
# Security tools (netdiscover, arp-scan, hping3, airmon-ng ...) live in sbin: keep them reachable for the user.
case ":$PATH:" in *:/usr/sbin:*) ;; *) PATH="$PATH:/usr/local/sbin:/usr/sbin:/sbin"; export PATH ;; esac
alias ai='madz'
alias '??'='madz'
alias ls='eza --icons --group-directories-first' 2>/dev/null
alias cat='batcat --paging=never --style=plain' 2>/dev/null
alias fd='fdfind'

# Type plain English at the prompt: if it is not a command and looks like a sentence, Madz answers.
__madz_nl() {
  if [ "$#" -ge 3 ] && [ -t 1 ] && command -v madz >/dev/null; then
    printf '\033[38;5;201m◆ not a command, asking Madz AI…\033[0m\n'
    madz "$*"
    return $?
  fi
  # A typo or a missing tool: say which package has it (Debian command-not-found), in plain words
  if [ -x /usr/lib/command-not-found ]; then
    /usr/lib/command-not-found -- "$1" 2>&1 | sed '/^$/d' >&2
  else
    printf '%s: command not found\n' "$1" >&2
  fi
  printf '\033[2mTip: type what you want in plain words (e.g. "show my ip address") and Madz AI does it. Help: Meta+F1\033[0m\n' >&2
  return 127
}
command_not_found_handle() { __madz_nl "$@"; }   # bash
command_not_found_handler() { __madz_nl "$@"; }  # zsh

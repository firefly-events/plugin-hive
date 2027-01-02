#!/usr/bin/env bash
# common.sh — shared Hive hook helpers.
#
# The authoritative resolver for paths.state_dir and paths.target_project from
# the ROOT hive.config.yaml (the consumer override layer). Shipped skills,
# hooks, and workflows should source this file and call _read_paths_config()
# or the per-key convenience helpers rather than reading the config directly.
#
# Usage (from another hook):
#   SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
#   HIVE_ROOT="${HIVE_ROOT:-$(dirname "$SCRIPT_DIR")}"
#   . "$HIVE_ROOT/hooks/common.sh"
#   state_dir=$(_resolve_state_dir)
#   target_project=$(_resolve_target_project)
#
# Pattern: source-and-resolve-at-use (Pattern B). No pre-hook sequencing; a
# cold hook invocation gets a correct answer on its first call.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HIVE_ROOT="${HIVE_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"

# --- Hive-project guard (PANT-1651) ---------------------------------------
#
# Session hooks are registered globally by the plugin, so they fire in every
# Claude Code session, including ones started in $HOME or an unrelated repo.
# They must do nothing there. A directory is a Hive project only when it has
# a hive.config.yaml (root) or .pHive/hive.config.yaml. CONFIG_FILE, when set,
# names the project config explicitly.
#
# The project directory is CLAUDE_PROJECT_DIR (set by Claude Code for hooks),
# else $PWD. A session may start in a subfolder of its project, so when that
# directory has no config the ones above it are tried, up to and including the
# root of the Git repository it is in. Outside a repository there is no looking
# upwards: it would reach $HOME. Deliberately NOT the plugin install dir: the plugin repo ships its
# own hive.config.yaml, and falling back to it made every session look like a
# Hive project.
_hive_dir_config() {
  local file
  for file in "$1/hive.config.yaml" "$1/.pHive/hive.config.yaml"; do
    if [[ -f "$file" ]]; then
      printf '%s\n' "$file"
      return 0
    fi
  done
  return 1
}

_hive_project_dir() {
  local start="${CLAUDE_PROJECT_DIR:-$PWD}" dir="" found=""
  # HIVE_ROOT names the project, as it does for the resolvers, unless it is only
  # the hooks' fallback: the plugin's own folder.
  if [[ -n "${HIVE_ROOT:-}" && ! "$HIVE_ROOT" -ef "${BASH_SOURCE[0]%/*}/.." ]] \
    && _hive_dir_config "$HIVE_ROOT" >/dev/null; then
    printf '%s\n' "$HIVE_ROOT"
    return 0
  fi
  if ! _hive_dir_config "$start" >/dev/null; then
    dir="$(cd "$start" 2>/dev/null && pwd -P)" || dir=""
  fi
  while [[ -n "$dir" && "$dir" != "/" ]]; do
    if [[ -z "$found" ]] && _hive_dir_config "$dir" >/dev/null; then
      found="$dir"
    fi
    if [[ -e "$dir/.git" ]]; then
      printf '%s\n' "${found:-$start}"
      return 0
    fi
    dir="${dir%/*}"
  done
  printf '%s\n' "$start"
}

_hive_project_config() {
  # An explicit CONFIG_FILE that exists marks a Hive project; a missing one
  # means "defaults" to the resolvers, so fall through to the project dir.
  if [[ -n "${CONFIG_FILE:-}" && -f "$CONFIG_FILE" ]]; then
    printf '%s\n' "$CONFIG_FILE"
    return 0
  fi
  _hive_dir_config "$(_hive_project_dir)"
}

_is_hive_project() {
  _hive_project_config >/dev/null 2>&1
}

# Call at the top of a session hook: exits 0 (no-op) outside Hive projects.
# Must be called from the hook's top level, not a subshell. When the project is
# a folder above the one the session started in, the rest of the hook continues
# as if the session had started there, so config and state are the project's.
_hive_hook_guard() {
  _is_hive_project || exit 0
  [[ -n "${CONFIG_FILE:-}" && -f "$CONFIG_FILE" ]] && return 0
  local start="${CLAUDE_PROJECT_DIR:-$PWD}" dir
  dir="$(_hive_project_dir)"
  [[ "$dir" == "$start" ]] && return 0
  cd "$dir" 2>/dev/null || exit 0
  [[ "${HIVE_ROOT:-}" == "$start" ]] && HIVE_ROOT="$dir"
  export CLAUDE_PROJECT_DIR="$dir"
  return 0
}

# --- User-level Hive home (PANT-1651) ---------------------------------------
#
# Cross-project state (memories, kg.sqlite, chromadb pid/port/log, projects
# registry) lives in HIVE_HOME. Default ~/.claude/hive for compatibility.
# Canonical resolvers: hive/lib/hive_home.py (Python), hive/lib/hive-home.js
# (Node). Keep the three in step.
_resolve_hive_home() {
  local home_dir="${HIVE_HOME:-}"
  if [[ -z "$home_dir" ]]; then
    home_dir="${HOME}/.claude/hive"
  fi
  _canonicalize_path "$home_dir"
}

_canonicalize_path() {
  local path="$1"
  local resolved=""

  if command -v realpath &>/dev/null; then
    if resolved=$(realpath -m "$path" 2>/dev/null); then
      echo "$resolved"
      return
    fi
    if resolved=$(realpath "$path" 2>/dev/null); then
      echo "$resolved"
      return
    fi
  fi

  if command -v readlink &>/dev/null; then
    if resolved=$(readlink -f "$path" 2>/dev/null); then
      echo "$resolved"
      return
    fi
  fi

  local abs_path="$path"
  if [[ "$abs_path" != /* ]]; then
    abs_path="$PWD/$abs_path"
  fi

  local dir_path="${abs_path%/*}"
  local base_name="${abs_path##*/}"

  if [[ -d "$dir_path" ]]; then
    if resolved=$(cd "$dir_path" 2>/dev/null && pwd -P); then
      echo "${resolved%/}/$base_name"
      return
    fi
  fi

  echo "$abs_path"
}

_read_paths_config() {
  local key="$1"
  local default="$2"
  # Config-file resolution order (canonical: hive/lib/config.py):
  # CONFIG_FILE env > $HIVE_ROOT/hive.config.yaml when HIVE_ROOT is set and
  # non-empty > $PWD/hive.config.yaml.
  local config_path="${CONFIG_FILE:-${HIVE_ROOT:-$PWD}/hive.config.yaml}"
  local val=""

  if [[ ! -f "$config_path" ]]; then
    echo "$default"
    return
  fi

  if command -v yq &>/dev/null; then
    val=$(yq -r ".paths.${key}" "$config_path" 2>/dev/null || true)
  fi

  if [[ -z "${val:-}" ]] && command -v python3 &>/dev/null; then
    val=$(python3 - "$config_path" "$key" <<'PYEOF'
import sys
try:
    import yaml
    with open(sys.argv[1], encoding="utf-8") as f:
        config = yaml.safe_load(f) or {}
    value = (config.get("paths") or {}).get(sys.argv[2], "")
    if value is not None:
        print(str(value))
except Exception:
    pass
PYEOF
    2>/dev/null || true)
  fi

  if [[ -z "${val:-}" ]]; then
    val=$(awk -v key="$key" '
      /^paths:[[:space:]]*(#.*)?$/ { in_paths=1; next }
      in_paths && /^[^[:space:]#][^:]*:/ { in_paths=0 }
      in_paths && $0 ~ "^[[:space:]]+" key ":[[:space:]]*" {
        sub("^[[:space:]]+" key ":[[:space:]]*", "", $0)
        sub(/[[:space:]]*#.*$/, "", $0)
        print
        exit
      }
    ' "$config_path")
  fi

  val=$(printf '%s' "${val:-}" | awk '
    NR == 1 {
      sub(/^[[:space:]]+/, "", $0)
      sub(/[[:space:]]+$/, "", $0)
      if (($0 ~ /^".*"$/) || ($0 ~ /^'\''.*'\''$/)) {
        $0 = substr($0, 2, length($0) - 2)
      }
      print
    }
  ')

  if [[ -z "${val:-}" ]] || [[ "$val" == "null" ]]; then
    echo "$default"
  else
    echo "$val"
  fi
}

_resolve_state_dir() {
  local state_dir=""
  local target_project=""

  # HIVE_STATE_DIR env override wins over config; the value flows through the
  # same absolute/relative resolution below (contract: sdr-1 / Q2).
  state_dir="${HIVE_STATE_DIR:-}"
  if [[ -z "$state_dir" ]]; then
    state_dir=$(_read_paths_config "state_dir" ".pHive")
  fi
  if [[ "$state_dir" == /* ]]; then
    _canonicalize_path "$state_dir"
    return
  fi

  target_project=$(_resolve_target_project)
  _canonicalize_path "$target_project/$state_dir"
}

_resolve_target_project() {
  local target_project=""
  target_project=$(_read_paths_config "target_project" "")
  if [[ -z "$target_project" ]]; then
    echo "$PWD"
  elif [[ "$target_project" == /* ]]; then
    _canonicalize_path "$target_project"
  else
    _canonicalize_path "$PWD/$target_project"
  fi
}

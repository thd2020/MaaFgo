#!/usr/bin/env bash
set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ENTRY="$SCRIPT_DIR/agent/battle_editor/launcher.py"
EDITOR_PYTHON=""
EDITOR_OLD_PYTHON=0

pause_on_error() {
  if [ -t 0 ]; then
    printf '\n按回车键关闭窗口...'
    read -r _
  fi
}

fail() {
  printf '%s\n' "$1" >&2
  pause_on_error
  exit 1
}

check_python() {
  local candidate="$1"
  [ -x "$candidate" ] || return 1
  "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 2)' >/dev/null 2>&1
  local code=$?
  if [ "$code" -eq 0 ]; then
    EDITOR_PYTHON="$candidate"
    return 0
  fi
  if [ "$code" -eq 2 ]; then
    EDITOR_OLD_PYTHON=1
  fi
  return 1
}

if [ ! -f "$ENTRY" ]; then
  fail "[编队编辑器] 当前目录缺少编辑器入口或工程配置，无法启动。请从完整 MaaFGO 目录运行本脚本，不要单独复制 .command；也可重新解压完整 MXU 安装包。"
fi

# Packaged macOS release: always use bundled portable Python, never silently fall back to system Python.
if [ -f "$SCRIPT_DIR/python/bin/python3" ]; then
  if check_python "$SCRIPT_DIR/python/bin/python3"; then
    :
  else
    fail "[编队编辑器] 随包 Python 未能正常运行，编辑器尚未启动。请重新解压完整 MaaFGO MXU 安装包到新目录后重试，并先对目录执行 xattr -cr 解除隔离属性。"
  fi
elif [ -f "$SCRIPT_DIR/interface.json" ]; then
  fail "[编队编辑器] 安装目录缺少 python/bin/python3，无法启动随包编辑器。请重新解压完整 MaaFGO MXU 安装包到新目录，再打开包内的「打开编队编辑器.command」。"
elif [ ! -f "$SCRIPT_DIR/assets/interface.json" ]; then
  fail "[编队编辑器] 当前目录缺少编辑器入口或工程配置，无法启动。请从完整 MaaFGO 目录运行本脚本，不要单独复制 .command；也可重新解压完整 MXU 安装包。"
else
  # Source checkout: prefer local virtual environments, then Python 3.12+ on PATH.
  for candidate in \
    "$SCRIPT_DIR/.venv/bin/python" \
    "$SCRIPT_DIR/venv/bin/python" \
    "$(command -v python3.12 2>/dev/null || true)" \
    "$(command -v python3 2>/dev/null || true)"
  do
    if [ -n "$candidate" ] && check_python "$candidate"; then
      break
    fi
  done

  if [ -z "$EDITOR_PYTHON" ]; then
    if [ "$EDITOR_OLD_PYTHON" -eq 1 ]; then
      fail "[编队编辑器] 检测到的 Python 版本低于 3.12，无法运行当前编辑器。请安装 Python 3.12+ 或更新项目的 .venv 环境后重试；普通使用也可直接打开完整 MXU 包内的启动脚本。"
    fi
    fail "[编队编辑器] 源码目录未找到可用的 Python 3.12 或更高版本，编辑器尚未启动。普通使用请解压完整 MaaFGO MXU 安装包，双击包内的「打开编队编辑器.command」；开发使用请安装 Python 3.12+ 或在项目的 .venv 中准备 Python 环境后重试。"
  fi
fi

"$EDITOR_PYTHON" -X utf8 "$ENTRY" --restart "$@"
status=$?
if [ "$status" -ne 0 ]; then
  printf '[编队编辑器] Python 已启动，但编辑器未能成功运行。请先按上方错误处理后重试。\n' >&2
  if [ -f "$SCRIPT_DIR/config/BattleEditor/service.log" ]; then
    printf '如需反馈，请附上本安装目录的 config/BattleEditor/service.log。\n' >&2
  fi
  pause_on_error
  exit "$status"
fi

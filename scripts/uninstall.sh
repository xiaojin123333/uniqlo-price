#!/usr/bin/env bash
# 优衣查价 · 卸载脚本
set -euo pipefail

SERVICE_NAME="uniqlo-price.service"
APP_USER="uqprice"
DEFAULT_DIR="/opt/uniqlo-price"
INSTALL_DIR="$DEFAULT_DIR"
PURGE=0

log() { printf '\033[1;32m[优衣查价]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[提示]\033[0m %s\n' "$*"; }
err() { printf '\033[1;31m[错误]\033[0m %s\n' "$*" >&2; }
die() { err "$*"; exit 1; }

usage() {
  cat <<'EOF'
优衣查价 · 卸载脚本

用法：
  sudo bash scripts/uninstall.sh [--purge] [--dir DIR]

选项：
  --purge       同时删除整个安装目录（含价位记录数据库和 .env）以及专用系统用户
  --dir DIR     安装目录，默认 /opt/uniqlo-price
  -h, --help    显示帮助

不加 --purge 时：只停止并移除系统服务和程序文件，保留 data/ 中的价位记录，
并保留本卸载脚本，方便之后再次执行 --purge 彻底清理。
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --purge)
      PURGE=1
      shift
      ;;
    --dir)
      [[ $# -ge 2 ]] || die "--dir 需要一个目录路径"
      INSTALL_DIR="$2"
      shift 2
      ;;
    --dir=*)
      INSTALL_DIR="${1#*=}"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      die "未知参数：$1（使用 --help 查看用法）"
      ;;
  esac
done

if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
  die "请使用 root 权限运行：sudo bash $0"
fi

case "$INSTALL_DIR" in
  /*) ;;
  *) INSTALL_DIR="$(pwd)/$INSTALL_DIR" ;;
esac
INSTALL_DIR="$(printf '%s' "$INSTALL_DIR" | sed 's:/*$::')"
# 解析 .. 和符号链接，避免用 /opt/uniqlo-price/.. 之类的路径绕过保护。
if command -v realpath >/dev/null 2>&1; then
  INSTALL_DIR="$(realpath -m -- "$INSTALL_DIR")"
fi
if [[ -z "$INSTALL_DIR" || "$INSTALL_DIR" == "/" || "$INSTALL_DIR" == "/usr" || "$INSTALL_DIR" == "/opt" || "$INSTALL_DIR" == "/etc" || "$INSTALL_DIR" == "/var" || "$INSTALL_DIR" == "/home" || "$INSTALL_DIR" == "/root" || "$INSTALL_DIR" == "/bin" || "$INSTALL_DIR" == "/sbin" || "$INSTALL_DIR" == "/tmp" || "$INSTALL_DIR" == "/var/www" ]]; then
  die "安装目录过于宽泛或无效，拒绝删除：$INSTALL_DIR"
fi

UNIT_FILE="/etc/systemd/system/${SERVICE_NAME}"

if command -v systemctl >/dev/null 2>&1; then
  log "停止并禁用服务 ${SERVICE_NAME}…"
  systemctl disable --now "$SERVICE_NAME" >/dev/null 2>&1 || true
fi
rm -f "$UNIT_FILE"
if command -v systemctl >/dev/null 2>&1; then
  systemctl daemon-reload >/dev/null 2>&1 || true
  systemctl reset-failed "$SERVICE_NAME" >/dev/null 2>&1 || true
fi
log "已移除系统服务 ${UNIT_FILE}"

if [[ "$PURGE" -eq 1 ]]; then
  if [[ -d "$INSTALL_DIR" ]]; then
    if [[ ! -f "$INSTALL_DIR/app/uniqlo.py" && ! -f "$INSTALL_DIR/data/uqprice.db" && ! -f "$INSTALL_DIR/scripts/uninstall.sh" ]]; then
      die "目录里没有找到优衣查价的程序或数据，拒绝 --purge 删除：$INSTALL_DIR"
    fi
    rm -rf -- "$INSTALL_DIR"
    log "已删除安装目录：${INSTALL_DIR}"
  else
    warn "安装目录不存在，无需删除：${INSTALL_DIR}"
  fi
  if id -u "$APP_USER" >/dev/null 2>&1; then
    userdel "$APP_USER" >/dev/null 2>&1 || warn "系统用户 ${APP_USER} 未能自动删除（可能有残留进程），可稍后手动执行 userdel ${APP_USER}"
  fi
  log "彻底卸载完成（程序、数据、配置和专用系统用户均已清理）。"
else
  if [[ -d "$INSTALL_DIR" ]]; then
    for item in app app.new venv requirements.txt README.md docs docs.new .env .env.example scripts.new install.sh; do
      rm -rf "${INSTALL_DIR}/${item}"
    done
    if [[ -d "${INSTALL_DIR}/scripts" ]]; then
      find "${INSTALL_DIR}/scripts" -mindepth 1 ! -name 'uninstall.sh' -exec rm -rf {} + 2>/dev/null || true
    fi
  fi
  log "程序文件已移除。"
  if [[ -d "${INSTALL_DIR}/data" ]]; then
    warn "价位记录数据库和图片缓存已保留在：${INSTALL_DIR}/data"
    echo "  以后如需彻底删除，请执行：sudo bash ${INSTALL_DIR}/scripts/uninstall.sh --purge --dir ${INSTALL_DIR}"
    echo "  或者手动删除数据目录：rm -rf ${INSTALL_DIR}/data"
  fi
fi

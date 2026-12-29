#!/usr/bin/env bash
# 优衣查价 · 一键安装 / 更新脚本（curl / wget 远程运行，或项目目录内本地运行）
set -euo pipefail

REPO_SLUG="${UQ_REPO_SLUG:-xiaojin123333/uniqlo-price}"
REF="${UQ_REF:-main}"

log() { printf '\033[1;32m[优衣查价]\033[0m %s\n' "$*"; }
err() { printf '\033[1;31m[错误]\033[0m %s\n' "$*" >&2; }

# 在完整项目目录内运行时，直接使用仓库里的安装脚本（本地安装 / 更新）。
SELF="${BASH_SOURCE[0]:-}"
SCRIPT_DIR=""
if [[ -n "$SELF" && -f "$SELF" ]]; then
  SCRIPT_DIR="$(cd "$(dirname "$SELF")" && pwd)"
fi
if [[ -n "$SCRIPT_DIR" && -f "${SCRIPT_DIR}/scripts/install.sh" && -f "${SCRIPT_DIR}/requirements.txt" && -d "${SCRIPT_DIR}/app/static" ]]; then
  exec bash "${SCRIPT_DIR}/scripts/install.sh" "$@"
fi

# 通过 curl ... | sudo bash 或单独下载本脚本运行时：拉取最新源码再安装。
if ! command -v tar >/dev/null 2>&1; then
  err "缺少 tar，请先安装：apt-get install -y tar 或 dnf install -y tar"
  exit 1
fi
if ! command -v curl >/dev/null 2>&1 && ! command -v wget >/dev/null 2>&1; then
  err "缺少 curl / wget，请先安装：apt-get install -y curl 或 dnf install -y curl"
  exit 1
fi

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/uqprice.XXXXXX")"
cleanup() { rm -rf "$TMP_DIR"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

download_file() {
  local url="$1"
  local output="$2"
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL --connect-timeout 15 --retry 2 --retry-delay 2 -o "$output" "$url"
  else
    wget -q -T 20 -t 2 -O "$output" "$url"
  fi
}

ARCHIVE="${TMP_DIR}/source.tar.gz"
URLS=(
  "https://codeload.github.com/${REPO_SLUG}/tar.gz/refs/heads/${REF}"
  "https://github.com/${REPO_SLUG}/archive/refs/heads/${REF}.tar.gz"
  "https://api.github.com/repos/${REPO_SLUG}/tarball/${REF}"
)

DOWNLOADED=0
for url in "${URLS[@]}"; do
  log "下载项目源码…"
  if download_file "$url" "$ARCHIVE" && tar -tzf "$ARCHIVE" >/dev/null 2>&1; then
    DOWNLOADED=1
    break
  fi
  rm -f "$ARCHIVE"
  printf '\033[1;33m[提示]\033[0m 当前地址下载失败，尝试备用地址…\n' >&2
done

if [[ "$DOWNLOADED" -ne 1 ]]; then
  err "无法从 GitHub 下载项目源码。请检查 VPS 网络是否能访问 GitHub，或手动下载压缩包上传到 VPS 后执行：sudo bash scripts/install.sh"
  exit 1
fi

mkdir -p "${TMP_DIR}/src"
tar -xzf "$ARCHIVE" -C "${TMP_DIR}/src"
SRC_DIR=""
for path in "${TMP_DIR}/src"/*; do
  if [[ -d "$path" ]]; then
    SRC_DIR="$path"
    break
  fi
done
if [[ -z "$SRC_DIR" || ! -f "${SRC_DIR}/scripts/install.sh" || ! -d "${SRC_DIR}/app/static" ]]; then
  err "下载的源码包结构不完整，安装中止。"
  exit 1
fi

log "源码下载完成，开始安装…"
set +e
bash "${SRC_DIR}/scripts/install.sh" "$@"
STATUS=$?
set -e
exit "$STATUS"

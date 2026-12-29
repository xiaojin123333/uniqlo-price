#!/usr/bin/env bash
# 优衣查价 · Linux 一键安装 / 更新脚本（无需 Docker）
set -euo pipefail

SERVICE_NAME="uniqlo-price.service"
APP_USER="uqprice"
DEFAULT_DIR="/opt/uniqlo-price"
DEFAULT_PORT="8088"
DEFAULT_INTERVAL="21600"

INSTALL_DIR="$DEFAULT_DIR"
PORT=""
REFRESH_INTERVAL=""
PASSWORD=""
PASSWORD_SET=0

log()  { printf '\033[1;32m[优衣查价]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[提示]\033[0m %s\n' "$*"; }
err()  { printf '\033[1;31m[错误]\033[0m %s\n' "$*" >&2; }
die()  { err "$*"; exit 1; }

usage() {
  cat <<'EOF'
优衣查价 · 一键安装 / 更新脚本（Linux + systemd，无需 Docker）

用法：
  sudo bash scripts/install.sh [选项]

选项：
  --port PORT           监听端口，默认 8088
  --password PASSWORD   设置访问密码（可选；浏览器弹窗登录，用户名随意）
  --no-auth             关闭访问密码（清除已有配置）
  --interval SECONDS    自动刷新间隔（秒），默认 21600 = 6 小时，最低 300
  --dir DIR             安装目录，默认 /opt/uniqlo-price
  -h, --help            显示本帮助

说明：
  * 重复运行本脚本即为更新：会保留 data/ 中的关注和价位记录，以及已有 .env 配置。
  * 访问密码仅支持字母、数字和 @ . _ - 四种符号，长度 4～128 位。
  * 安装完成后访问：http://<你的VPS公网IP>:端口
  * 需要在云厂商安全组 / 防火墙放行对应 TCP 端口，脚本不会自动修改防火墙。
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --port)
      [[ $# -ge 2 ]] || die "--port 需要一个端口号"
      PORT="$2"
      shift 2
      ;;
    --port=*)
      PORT="${1#*=}"
      shift
      ;;
    --password)
      [[ $# -ge 2 ]] || die "--password 需要一个密码参数"
      PASSWORD="$2"
      PASSWORD_SET=1
      shift 2
      ;;
    --password=*)
      PASSWORD="${1#*=}"
      PASSWORD_SET=1
      shift
      ;;
    --no-auth)
      PASSWORD=""
      PASSWORD_SET=1
      shift
      ;;
    --interval)
      [[ $# -ge 2 ]] || die "--interval 需要一个秒数"
      REFRESH_INTERVAL="$2"
      shift 2
      ;;
    --interval=*)
      REFRESH_INTERVAL="${1#*=}"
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

# ---------- 基础检查 ----------
if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
  die "请使用 root 权限运行：sudo bash $0"
fi

if ! command -v systemctl >/dev/null 2>&1 || [[ ! -d /run/systemd/system ]]; then
  die "当前系统未使用 systemd，无法自动注册后台服务。本脚本支持带 systemd 的 Debian / Ubuntu / RHEL / Rocky / Alma 等常见 VPS 系统。"
fi

case "$INSTALL_DIR" in
  /*) ;;
  *) INSTALL_DIR="$(pwd)/$INSTALL_DIR" ;;
esac
INSTALL_DIR="$(printf '%s' "$INSTALL_DIR" | sed 's:/*$::')"
if [[ -z "$INSTALL_DIR" || "$INSTALL_DIR" == "/" || "$INSTALL_DIR" == "/usr" || "$INSTALL_DIR" == "/opt" || "$INSTALL_DIR" == "/etc" || "$INSTALL_DIR" == "/var" || "$INSTALL_DIR" == "/home" || "$INSTALL_DIR" == "/root" || "$INSTALL_DIR" == "/bin" || "$INSTALL_DIR" == "/sbin" ]]; then
  die "安装目录过于宽泛或无效：$INSTALL_DIR"
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
if [[ ! -f "$REPO_DIR/app/main.py" || ! -f "$REPO_DIR/requirements.txt" || ! -d "$REPO_DIR/app/static" ]]; then
  die "找不到完整的项目文件。请在解压后的 uniqlo-price 目录中运行：sudo bash scripts/install.sh"
fi

if [[ -n "$PORT" ]]; then
  [[ "$PORT" =~ ^[0-9]+$ ]] || die "--port 必须是数字"
  PORT=$((10#$PORT))
  (( PORT >= 1 && PORT <= 65535 )) || die "端口必须在 1～65535 之间"
fi
if [[ -n "$REFRESH_INTERVAL" ]]; then
  [[ "$REFRESH_INTERVAL" =~ ^[0-9]+$ ]] || die "--interval 必须是数字"
  REFRESH_INTERVAL=$((10#$REFRESH_INTERVAL))
  (( REFRESH_INTERVAL >= 300 )) || die "自动刷新间隔最低为 300 秒（5 分钟）"
fi
if [[ "$PASSWORD_SET" -eq 1 && -n "$PASSWORD" ]]; then
  [[ "$PASSWORD" =~ ^[A-Za-z0-9@._-]{4,128}$ ]] || die "访问密码仅支持字母、数字和 @ . _ -，长度 4～128 位"
fi

ENV_FILE="$INSTALL_DIR/.env"
read_env_value() {
  local key="$1"
  [[ -f "$ENV_FILE" ]] || return 0
  sed -n "s/^${key}=//p" "$ENV_FILE" | tail -n 1
}

EXISTING_PORT="$(read_env_value UQ_PORT)"
EXISTING_INTERVAL="$(read_env_value UQ_REFRESH_INTERVAL)"
EXISTING_PASSWORD="$(read_env_value UQ_ACCESS_PASSWORD)"

if [[ -z "$PORT" ]]; then
  PORT="${EXISTING_PORT:-$DEFAULT_PORT}"
fi
if [[ -z "$REFRESH_INTERVAL" ]]; then
  REFRESH_INTERVAL="${EXISTING_INTERVAL:-$DEFAULT_INTERVAL}"
fi
if [[ "$PASSWORD_SET" -eq 0 ]]; then
  PASSWORD="$EXISTING_PASSWORD"
fi

[[ "$PORT" =~ ^[0-9]+$ ]] || die "已有配置中的 UQ_PORT 不是有效数字，请编辑 $ENV_FILE 后重试"
PORT=$((10#$PORT))
(( PORT >= 1 && PORT <= 65535 )) || die "端口必须在 1～65535 之间"
[[ "$REFRESH_INTERVAL" =~ ^[0-9]+$ ]] || die "已有配置中的 UQ_REFRESH_INTERVAL 不是有效数字，请编辑 $ENV_FILE 后重试"
REFRESH_INTERVAL=$((10#$REFRESH_INTERVAL))
(( REFRESH_INTERVAL >= 300 )) || die "自动刷新间隔最低为 300 秒（5 分钟），请检查 $ENV_FILE"

# ---------- 安装系统依赖 ----------
if command -v apt-get >/dev/null 2>&1; then
  log "安装系统依赖（apt）…"
  apt-get update -qq || die "apt-get update 失败，请检查 VPS 软件源和网络"
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 python3-venv python3-pip ca-certificates >/dev/null || die "apt 安装 Python 依赖失败"
elif command -v dnf >/dev/null 2>&1; then
  log "安装系统依赖（dnf）…"
  dnf install -y -q python3 python3-pip ca-certificates >/dev/null || die "dnf 安装 Python 依赖失败"
elif command -v yum >/dev/null 2>&1; then
  log "安装系统依赖（yum）…"
  yum install -y -q python3 python3-pip ca-certificates >/dev/null || die "yum 安装 Python 依赖失败"
else
  die "未识别的系统包管理器（需要 apt-get / dnf / yum）。请手动安装 Python 3.9+ 后自行部署。"
fi

PYTHON_BIN=""
for candidate in python3 python3.12 python3.11 python3.10 python3.9 python3.13; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v "$candidate")"
    break
  fi
done
if [[ -z "$PYTHON_BIN" ]]; then
  current_py="$(python3 --version 2>&1 || true)"
  die "需要 Python 3.9 或更高版本（当前 python3：${current_py:-未安装}）。请升级系统 Python 后重试。"
fi
PY_VERSION="$("$PYTHON_BIN" -c 'import sys; print(".".join(map(str, sys.version_info[:3])))')"
log "使用 Python ${PY_VERSION}：${PYTHON_BIN}"

# ---------- 创建用户与目录 ----------
if ! id -u "$APP_USER" >/dev/null 2>&1; then
  nologin_bin="$(command -v nologin 2>/dev/null || true)"
  [[ -n "$nologin_bin" ]] || nologin_bin="/bin/false"
  useradd --system --home-dir "$INSTALL_DIR" --no-create-home --shell "$nologin_bin" "$APP_USER" || die "创建系统用户 ${APP_USER} 失败"
  log "已创建专用系统用户 ${APP_USER}"
fi

install -d -m 0755 "$INSTALL_DIR"
mkdir -p "$INSTALL_DIR/data"

SOURCE_REAL="$(cd "$REPO_DIR" && pwd -P)"
INSTALL_REAL="$(cd "$INSTALL_DIR" && pwd -P)"

if [[ "$SOURCE_REAL" != "$INSTALL_REAL" ]]; then
  log "复制程序文件到 ${INSTALL_DIR}…"
  rm -rf "${INSTALL_DIR}/app.new"
  cp -R "${SOURCE_REAL}/app" "${INSTALL_DIR}/app.new"
  find "${INSTALL_DIR}/app.new" -type d -name '__pycache__' -prune -exec rm -rf {} + 2>/dev/null || true
  rm -rf "${INSTALL_DIR}/app"
  mv "${INSTALL_DIR}/app.new" "${INSTALL_DIR}/app"

  if [[ -d "${SOURCE_REAL}/scripts" ]]; then
    rm -rf "${INSTALL_DIR}/scripts.new"
    cp -R "${SOURCE_REAL}/scripts" "${INSTALL_DIR}/scripts.new"
    rm -rf "${INSTALL_DIR}/scripts"
    mv "${INSTALL_DIR}/scripts.new" "${INSTALL_DIR}/scripts"
  fi
  cp "${SOURCE_REAL}/requirements.txt" "${INSTALL_DIR}/requirements.txt"
  if [[ -f "${SOURCE_REAL}/README.md" ]]; then
    cp "${SOURCE_REAL}/README.md" "${INSTALL_DIR}/README.md"
  fi
  if [[ -d "${SOURCE_REAL}/docs" ]]; then
    rm -rf "${INSTALL_DIR}/docs.new"
    cp -R "${SOURCE_REAL}/docs" "${INSTALL_DIR}/docs.new"
    rm -rf "${INSTALL_DIR}/docs"
    mv "${INSTALL_DIR}/docs.new" "${INSTALL_DIR}/docs"
  fi
  if [[ -f "${SOURCE_REAL}/install.sh" ]]; then
    cp "${SOURCE_REAL}/install.sh" "${INSTALL_DIR}/install.sh"
    chmod +x "${INSTALL_DIR}/install.sh" 2>/dev/null || true
  fi
  chmod +x "${INSTALL_DIR}/scripts/"*.sh 2>/dev/null || true
else
  log "检测到安装目录就是项目目录，跳过复制程序文件"
  chmod +x "${INSTALL_DIR}/scripts/"*.sh "${INSTALL_DIR}/install.sh" 2>/dev/null || true
fi
chmod -R a+rX "${INSTALL_DIR}/app" 2>/dev/null || true

# ---------- Python 虚拟环境与依赖 ----------
VENV="$INSTALL_DIR/venv"
if [[ ! -x "$VENV/bin/python" ]] || ! "$VENV/bin/python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
  log "创建 Python 虚拟环境…"
  rm -rf "$VENV"
  "$PYTHON_BIN" -m venv "$VENV" || die "创建虚拟环境失败，请确认 python3-venv 已安装"
fi
if [[ ! -x "$VENV/bin/pip" ]]; then
  "$VENV/bin/python" -m ensurepip --upgrade >/dev/null 2>&1 || die "虚拟环境中缺少 pip，无法安装依赖"
fi

install_python_deps() {
  local mirrors=("https://pypi.tuna.tsinghua.edu.cn/simple" "https://mirrors.aliyun.com/pypi/simple" "https://pypi.org/simple")
  local mirror
  for mirror in "${mirrors[@]}"; do
    log "安装 Python 依赖（${mirror}）…"
    if "$VENV/bin/python" -m pip install --disable-pip-version-check --quiet --timeout 25 --retries 2 -i "$mirror" -r "$INSTALL_DIR/requirements.txt"; then
      return 0
    fi
    warn "从该源安装失败，尝试下一个软件源…"
  done
  return 1
}
install_python_deps || die "Python 依赖安装失败，请检查 VPS 网络后重试"

# ---------- 写入 / 更新 .env ----------
if [[ ! -f "$ENV_FILE" ]]; then
  cat > "$ENV_FILE" <<'ENVEOF'
# 优衣查价运行配置。修改后执行：systemctl restart uniqlo-price
UQ_HOST=0.0.0.0
UQ_PORT=8088
UQ_REFRESH_INTERVAL=21600
# 访问密码：留空表示不启用；设置后浏览器弹窗登录，用户名随意、密码填这里的值
UQ_ACCESS_PASSWORD=
# 单次请求官网的超时秒数
UQ_REQUEST_TIMEOUT=20
# 是否启用定时自动刷新（1 开启 / 0 关闭）
UQ_SCHEDULER=1
# 如 VPS 访问官网需要经由代理，取消下一行注释并填写
# UQ_PROXY=http://127.0.0.1:7890
ENVEOF
fi

upsert_env() {
  local key="$1"
  local value="$2"
  if grep -q "^${key}=" "$ENV_FILE"; then
    sed -i "s|^${key}=.*$|${key}=${value}|" "$ENV_FILE"
  else
    printf '\n%s=%s\n' "$key" "$value" >> "$ENV_FILE"
  fi
}
upsert_env "UQ_PORT" "$PORT"
upsert_env "UQ_REFRESH_INTERVAL" "$REFRESH_INTERVAL"
if [[ "$PASSWORD_SET" -eq 1 ]]; then
  upsert_env "UQ_ACCESS_PASSWORD" "$PASSWORD"
fi

chown -R "${APP_USER}:${APP_USER}" "${INSTALL_DIR}/data"
chmod 0750 "${INSTALL_DIR}/data"
chown "root:${APP_USER}" "$ENV_FILE"
chmod 0640 "$ENV_FILE"

# ---------- systemd 服务 ----------
UNIT_FILE="/etc/systemd/system/${SERVICE_NAME}"
log "写入 systemd 服务：${UNIT_FILE}"
cat > "$UNIT_FILE" <<UNIT
[Unit]
Description=Uniqlo Price Checker (优衣查价)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${APP_USER}
Group=${APP_USER}
WorkingDirectory=${INSTALL_DIR}
EnvironmentFile=${ENV_FILE}
Environment=PYTHONUNBUFFERED=1
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStart=${VENV}/bin/python -m app
Restart=on-failure
RestartSec=5
TimeoutStopSec=20
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable "$SERVICE_NAME" >/dev/null 2>&1 || die "设置开机自启失败"
systemctl restart "$SERVICE_NAME" || {
  err "服务启动失败，最近日志如下："
  journalctl -u "$SERVICE_NAME" -n 50 --no-pager || true
  exit 1
}

# ---------- 健康检查 ----------
log "等待服务启动…"
HEALTHY=0
for _ in $(seq 1 30); do
  if "$VENV/bin/python" - "$PORT" >/dev/null 2>&1 <<'PY'
import json
import sys
import urllib.request

with urllib.request.urlopen("http://127.0.0.1:%s/api/health" % sys.argv[1], timeout=2) as resp:
    data = json.loads(resp.read().decode("utf-8"))
    if not data.get("ok"):
        raise SystemExit(1)
PY
  then
    HEALTHY=1
    break
  fi
  sleep 1
done

if [[ "$HEALTHY" -ne 1 ]]; then
  err "健康检查未通过，服务可能没有正常启动。最近日志如下："
  journalctl -u "$SERVICE_NAME" -n 60 --no-pager || true
  exit 1
fi

LOCAL_IP="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"

echo
echo "============================================================"
echo "  优衣查价 安装完成 / 更新完成"
echo "============================================================"
echo "  本机访问：http://127.0.0.1:${PORT}"
if [[ -n "$LOCAL_IP" ]]; then
  echo "  内网地址：http://${LOCAL_IP}:${PORT}"
fi
echo "  公网访问：http://<你的VPS公网IP>:${PORT}"
if [[ -n "$PASSWORD" ]]; then
  echo "  访问密码：已启用（浏览器弹窗时用户名任意，密码为通过 --password 设置的值）"
else
  echo "  访问密码：未启用"
fi
echo "  安装目录：${INSTALL_DIR}"
echo "  数据目录：${INSTALL_DIR}/data"
echo "  自动刷新：每 ${REFRESH_INTERVAL} 秒（可在 .env 中修改 UQ_REFRESH_INTERVAL）"
echo "  查看日志：journalctl -u uniqlo-price -f"
echo "  重启服务：systemctl restart uniqlo-price"
echo "  卸载程序：sudo bash ${INSTALL_DIR}/scripts/uninstall.sh"
echo "  彻底卸载：sudo bash ${INSTALL_DIR}/scripts/uninstall.sh --purge"
echo "------------------------------------------------------------"
echo "  请确认云厂商安全组 / 防火墙已放行 TCP ${PORT} 端口。"
if [[ -z "$PASSWORD" ]]; then
  warn "当前未启用访问密码。如果端口对公网开放，建议执行以下命令启用登录保护："
  echo "      sudo bash ${INSTALL_DIR}/scripts/install.sh --password 你的密码"
fi
if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -qi "Status: active"; then
  warn "检测到 ufw 已启用，如无法访问请按需执行：ufw allow ${PORT}/tcp"
fi
if command -v firewall-cmd >/dev/null 2>&1 && firewall-cmd --state >/dev/null 2>&1; then
  warn "检测到 firewalld 正在运行，如无法访问请按需放行 ${PORT}/tcp"
fi
echo

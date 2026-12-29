# 优衣查价 · 自用优衣库查价站

一个给个人自用的优衣库中国官网查价工具：输入货号或关键词查询当前价格、原价、促销活动和各颜色尺码库存；把想买的商品加入关注清单后，服务会定时检查价格并在变化时写入价位记录。**不需要降价提醒，不需要 Docker，一条命令脚本部署到中国大陆普通 VPS。**

**GitHub 仓库（公开）：** <https://github.com/xiaojin123333/uniqlo-price>

> 本工具与优衣库品牌方无隶属关系，不是官方产品。价格、促销和库存均来自优衣库中国官网公开页面/接口，可能存在延迟或口径差异，最终以官网商品页和结算页为准。

![首页](docs/screenshots/home-desktop.png)

![商品详情与价位记录](docs/screenshots/detail-desktop.png)

更多界面截图：[关键词搜索](docs/screenshots/search-desktop.png) · [手机首页](docs/screenshots/home-mobile.png) · [手机详情](docs/screenshots/detail-mobile.png)

## 功能

- **货号 / 关键词查价**：支持 6 位货号精确匹配，也支持中文关键词（如「羽绒服」）搜索并加载更多。
- **商品详情**：当前价、原价、折扣、限时特优截止时间、商品主图、去官网链接、复制货号。
- **各色尺码余量**：按颜色展示每个尺码的有货 / 仅剩少量 / 无货状态，数据来自官网线上配送库存。
- **关注清单**：一键关注 / 取消关注；首页聚焦展示关注商品，单独有关注清单页面。
- **价格记录**：首次查询商品时开始记录；之后价格、原价、促销标签或有货尺码数量发生变化时写入一条快照，详情页有阶梯价格曲线和价位明细表。取消关注不会删除历史记录。
- **自动刷新**：服务内置定时任务，只刷新已关注商品，默认每 6 小时一次；也可在页面手动点「刷新关注价」。
- **自用细节**：手机 / 电脑响应式布局、可选访问密码、商品图由 VPS 后端代理并缓存（避免官网图床防盗链）、无外部 CDN 依赖。
- **刻意不做**：不做全站所有商品的爬取榜单、不做用户账号系统、不做降价通知 / 推送。自用工具保持轻量、低频，只追踪你关心的商品。

## 一键部署到 VPS

### 环境要求

- VPS 在中国大陆即可，推荐 Debian 11+ / Ubuntu 22.04+ / Rocky Linux 9+ 等使用 **systemd**、带 `apt-get` / `dnf` / `yum` 的常见 Linux。
- Python 3.9 及以上（脚本会自动用包管理器安装 / 选择可用版本）。
- 至少约 300MB 磁盘空间；1 核 1G 内存即可运行。纯 Python 虚拟环境 + SQLite，**不使用 Docker、不需要 Redis / MySQL / Nginx / Node**。
- 需要一个可用端口，默认 `8088`。

### 安装步骤

#### 方式一：直接从 GitHub 拉取（推荐）

在 VPS 上以 root 执行（全新安装，`/opt/uniqlo-price` 尚不存在）：

```bash
sudo apt-get update && sudo apt-get install -y git   # Debian/Ubuntu；RHEL 系用 dnf install -y git
sudo git clone https://github.com/xiaojin123333/uniqlo-price.git /opt/uniqlo-price
cd /opt/uniqlo-price
sudo bash scripts/install.sh --password 'MyUq@2026'
```

如果不需要访问密码，把最后一行换成 `sudo bash scripts/install.sh`。  
访问密码仅支持字母、数字和 `@ . _ -`，长度 4～128 位。浏览器打开后会弹出一个登录框，**用户名随便填，密码填你设置的值**。

脚本支持以下可选参数：

```bash
sudo bash scripts/install.sh --port 9000               # 换端口
sudo bash scripts/install.sh --interval 10800          # 每 3 小时自动刷新一次
sudo bash scripts/install.sh --dir /opt/uniqlo-price   # 自定义安装目录
sudo bash scripts/install.sh --help                    # 查看帮助
```

#### 方式二：上传本地压缩包 / 文件夹

把整个 `uniqlo-price` 文件夹上传到 VPS，例如 `/root/uniqlo-price`。在自己电脑上可以用 `scp`：

```bash
scp -r uniqlo-price root@你的VPS公网IP:/root/
```

也可以用 FinalShell、宝塔、WinSCP 等工具上传整个目录。SSH 登录 VPS 后执行：

```bash
cd /root/uniqlo-price
sudo bash scripts/install.sh
```

需要访问密码时：

```bash
sudo bash scripts/install.sh --password 'MyUq@2026'
```

### 访问

安装完成后，打开浏览器访问：

```text
http://你的VPS公网IP:8088
```

如果打不开，请先在 VPS 云厂商控制台的**安全组 / 防火墙**里放行对应的 TCP 端口（默认 `8088`）。脚本不会自动改防火墙；如果系统内启用了 `ufw` 或 `firewalld`，按脚本最后的提示放行端口。

脚本会自动完成：

- 安装系统依赖（Python3、venv、pip、CA 证书）
- 创建专用系统用户 `uqprice`
- 将程序放到安装目录（默认 `/opt/uniqlo-price`；如果直接克隆到该目录则原地使用）
- 创建虚拟环境并用清华 / 阿里云 / 官方 PyPI 镜像依次尝试安装 Python 依赖
- 生成 `/opt/uniqlo-price/.env` 配置
- 注册并启动 systemd 服务 `uniqlo-price.service`，设置为开机自启
- 自动做健康检查，并打印访问地址、日志命令、卸载命令

### 更新与卸载

```bash
# 方式一（/opt/uniqlo-price 是 git 仓库）更新：
cd /opt/uniqlo-price
sudo git pull --ff-only
sudo bash scripts/install.sh

# 方式二（上传压缩包到 /root/uniqlo-price 安装）更新：
# 解压新版本覆盖项目文件后，重新在项目目录运行安装脚本即可，data/ 和已有 .env 会保留
cd /root/uniqlo-price
sudo bash scripts/install.sh

# 卸载程序和系统服务，保留关注/价位记录（在 /opt/uniqlo-price/data）
sudo bash /opt/uniqlo-price/scripts/uninstall.sh

# 彻底卸载：同时删除安装目录、数据库、.env、专用系统用户
sudo bash /opt/uniqlo-price/scripts/uninstall.sh --purge
```

### 日常运维命令

```bash
systemctl status uniqlo-price          # 查看服务状态
systemctl restart uniqlo-price         # 重启服务（改 .env 后需要）
systemctl stop uniqlo-price            # 停止
systemctl start uniqlo-price           # 启动
journalctl -u uniqlo-price -f          # 实时查看日志
journalctl -u uniqlo-price -n 100 --no-pager   # 最近 100 行日志
```

## 使用说明

1. **先查价**：在首页输入货号（例如 `486819`、`491683`、`487424`）或关键词（例如「羽绒服」）。价格为向优衣库中国官网发起的实时查询结果。热门款或下架款没有数据时会给出空结果或错误提示。
2. **看详情**：点击商品卡片查看各颜色尺码余量与价位记录。首次打开详情页就会在本地记录该商品的当前价位。
3. **加入关注**：点「关注」后，服务端会再向官网确认一次最新价格和库存，然后加入关注清单。此后每 6 小时（可配置）自动检查一次；也可以随时手动点「刷新关注价」。
4. **看价格变化**：每次刷新如果发现价格、促销标签或有货尺码数量变化，就会追加一条记录。关注时间越长，价位曲线和「跟踪低价 / 上次价」越有参考价值。
5. **取消关注**：在首页 / 关注清单点删除图标即可；历史价位记录会保留，重新关注后继续累积。

关于价位记录的口径：

- 历史只从**本工具首次查询该商品**时开始，无法凭空补齐过去几年的价格。
- 默认只记录「变化」：如果价格、标签、有货尺码数量都没变化，不重复写入新记录点；但「最近查询时间」仍会更新。
- 「上次价」指上一次不同的价位；「跟踪低价」是本地记录里的最低现价；「较上次降价」统计最近一次价格变动为下调的关注商品数量。
- 促销截止时间来自官网接口时间戳，展示时按北京时间（Asia/Shanghai）格式化；官网页面文案与接口时间可能存在口径差异，一切以官网实际结算为准。

## 配置项

配置文件位置：`/opt/uniqlo-price/.env`（安装脚本生成，权限 `640`）。修改后执行 `sudo systemctl restart uniqlo-price` 生效。

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `UQ_HOST` | `0.0.0.0` | 监听地址。只允许本机反向代理访问可改成 `127.0.0.1` |
| `UQ_PORT` | `8088` | 监听端口。建议优先用安装脚本 `--port` 修改，避免与 `.env` 不一致 |
| `UQ_DATA_DIR` | `/opt/uniqlo-price/data` | SQLite 数据库与图片缓存目录 |
| `UQ_REFRESH_INTERVAL` | `21600` | 自动刷新关注商品的间隔（秒），最低 `300`，默认 6 小时 |
| `UQ_ACCESS_PASSWORD` | 空 | 可选访问密码；留空关闭登录保护。可用 `sudo bash scripts/install.sh --password 新密码` 或 `--no-auth` 关闭 |
| `UQ_REQUEST_TIMEOUT` | `20` | 单次请求优衣库官网的超时秒数（5～60） |
| `UQ_SCHEDULER` | `1` | 是否启用进程内自动刷新，`1` 开启 / `0` 关闭 |
| `UQ_PROXY` | 空 | 如 VPS 访问官网必须走代理，填 `http://127.0.0.1:7890` 之类地址；默认不读取系统代理变量 |

> 访问密码使用 HTTP Basic Auth。如果直接通过 `http://IP:端口` 暴露在公网，建议至少配合云安全组只允许自己的 IP 访问；如对安全有更高要求，可在前面加一层 HTTPS 反向代理（Caddy / Nginx）并关闭明文端口暴露。

## 数据、备份与迁移

- 主数据库：`/opt/uniqlo-price/data/uqprice.db`（SQLite，WAL 模式，同时可能出现 `-wal` / `-shm` 文件）。
- 商品图缓存：`/opt/uniqlo-price/data/cache/images/`，可以随时删除，删除后下次访问会自动重新从官网抓取。
- 备份最简单的方式：短暂停止服务后复制整个 `data/` 目录，再启动。

  ```bash
  sudo systemctl stop uniqlo-price
  sudo cp -a /opt/uniqlo-price/data /opt/uniqlo-price-data-backup-$(date +%F)
  sudo systemctl start uniqlo-price
  ```

- 换 VPS 时把 `data/` 目录和 `.env` 一起复制到新机器，重新运行安装脚本即可继续使用原来的关注和价位记录。

数据表结构很简单：`products`（商品最新资料、关注状态、完整详情 JSON）、`snapshots`（每次价格 / 促销 / 有货尺码变化的快照）、`refresh_runs`（每次手动或自动刷新的结果记录）。

## 技术架构

```text
Browser (原生 HTML/CSS/JS，无外部 CDN)
   │ 同源 HTTP API
   ▼
FastAPI (Uvicorn，单进程) ── 进程内 asyncio 定时器（每 6 小时刷新关注）
   │                              │
   │ httpx（直连官网公开接口）      ▼
   │                        SQLite (data/uqprice.db)
   ▼
优衣库中国官网公开接口 / 页面
```

上游地址（均为浏览器访问 `www.uniqlo.cn` 时公开调用的接口，不登录账号、不访问购物车、不提交订单）：

- 搜索：`POST https://d.uniqlo.cn/p/hmall-sc-service/search/searchWithDescriptionAndConditions/zh_CN`
- 实时商品价格：`GET https://d.uniqlo.cn/p/product/i/product/spu/pc/query/{productId}/zh_CN`
- 线上库存：`POST https://d.uniqlo.cn/p/stock/stock/query/zh_CN`
- 商品静态资料（颜色 / 尺码 / SKU 映射）：`GET https://www.uniqlo.cn/data/products/spu/zh_CN/{productId}.json`
- 商品图：由后端代理 `/api/image?url=...`，只允许 `https://www.uniqlo.cn/hmall/test/` 下图片路径并校验图片魔数，同时缓存到本地；浏览器不直接访问官网图床。

接口适配集中在 [app/uniqlo.py](app/uniqlo.py)，官网接口字段变化时主要改这个文件。

### 目录结构

```text
uniqlo-price/
├── app/
│   ├── __init__.py          版本号
│   ├── __main__.py          `python -m app` 启动入口
│   ├── config.py            .env / 环境变量配置
│   ├── db.py                SQLite schema 与数据访问
│   ├── main.py              FastAPI 路由、可选 Basic Auth、安全响应头
│   ├── service.py           查价 / 关注 / 刷新 / 价格统计 / 图片缓存 / 定时器
│   ├── uniqlo.py            官网接口客户端、字段归一化、图片地址校验
│   └── static/              原生前端（index.html / styles.css / app.js / favicon.svg）
├── scripts/
│   ├── install.sh           一键安装 / 更新（systemd，无 Docker）
│   └── uninstall.sh         卸载（--purge 彻底清理）
├── tests/                   pytest 单元测试与 API 流程测试（含官网响应夹具）
├── docs/screenshots/        界面截图
├── requirements.txt         运行时依赖（固定版本）
├── requirements-dev.txt     开发 / 测试依赖
├── .env.example             配置示例
└── README.md
```

前端没有构建步骤、没有 CDN、没有第三方 JS 库；价格曲线是用原生 SVG 手写的响应式阶梯折线图，支持鼠标 / 触摸查看价位点。

## 本地开发与测试

需要 Python 3.9+（本次开发和验证使用 Python 3.12；依赖版本锁定为 `fastapi==0.115.14`、`uvicorn==0.35.0`、`httpx==0.28.1`）。

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# 运行测试
pytest -q

# 本地启动（不启用自动刷新也可以用）
UQ_SCHEDULER=0 UQ_PORT=8088 python -m app
```

Windows PowerShell 示例：

```powershell
$env:UQ_SCHEDULER = "0"
$env:UQ_PORT = "8088"
python -m app
```

测试覆盖：

- 官网响应归一化：搜索标签优先级、折扣计算、颜色尺码排序、实时价格覆盖静态价格、库存状态阈值。
- SQLite：快照去重、价格 / 尺码变化记录、统计计算（上次价 / 跟踪低价 / 趋势）、关注状态、刷新记录。
- API 全流程（使用 mock 上游）：搜索 → 详情 → 关注 → 关注清单 → 手动刷新 → 官网断开时的缓存降级 → 图片代理缓存 → 取消关注。
- 安全：图片代理拒绝非官网 / 非图片路径（防 SSRF），可选 Basic Auth，保护所有页面和接口（健康检查除外）。
- 真实浏览器端到端验证（开发时执行）：桌面 1440px 与手机 390px 下的搜索、加载更多、关注 / 取消关注、详情图片、各色尺码、价格曲线提示框、手动刷新、自动定时刷新，无控制台报错且无横向溢出。

## 常见问题与排查

**Q：页面能打开，但查价提示「优衣库官网暂时无法访问」？**  
先看日志：`journalctl -u uniqlo-price -n 100 --no-pager`。然后确认 VPS 能访问官网，例如 `curl -I --max-time 10 https://www.uniqlo.cn/`。部分机房 IP 可能被官网风控，可尝试更换 VPS 地区 / IP，或在 `.env` 中配置 `UQ_PROXY`。官网接口属于公开但非承诺稳定的接口，改版时可能需要调整 [app/uniqlo.py](app/uniqlo.py)。

**Q：关注后多久刷新一次？会发通知吗？**  
默认每 6 小时刷新一次关注商品。不会发送任何通知 / 邮件 / 微信 / Telegram；打开页面即可看到最新价格、跟踪低价和记录。如果手动点了「刷新关注价」，下次自动刷新会从这次完成时间重新计时。

**Q：为什么价位记录只有一条？**  
因为价位记录从首次查询该商品时开始，并且只在价格、促销标签或有货尺码数量变化时新增记录。刚部署时所有商品都只有第一条记录，这是正常的；关注后放着不管，等官网调价就会累积。可在详情页的「查看价位明细」里看到每次变化的现价、原价 / 促销标签和有货尺码数。

**Q：价格或库存和官网页面不一样？**  
本工具直接调用官网前端公开接口并做归一化，库存是线上配送口径的粗略快照；官网接口返回的库存数字可能按上限截断（例如最多显示 20），所以页面用「有货 / 仅剩少量 / 无货」展示，不承诺精确件数。促销时间以接口字段为准，可能存在几分钟延迟或口径差异。请以官网商品页和最终结算页为准。

**Q：安装脚本提示 Python 版本太低？**  
本工具需要 Python 3.9+。Ubuntu 22.04+、Debian 11+ 默认满足；Ubuntu 20.04 默认 Python 3.8，建议升级系统或安装更高版本 Python 后重试。若 `python3 -m venv` 报错，确认 `python3-venv` 已安装（脚本会尝试自动装）。

**Q：手机访问、端口访问不了？**  
确认在云服务器安全组 / 防火墙放行 TCP 端口；`systemctl status uniqlo-price` 确认服务正常；`ss -ltnp | grep 8088` 查看端口是否在监听。脚本默认监听 `0.0.0.0`。

**Q：忘记密码或想关闭密码？**  
重新运行 `sudo bash /opt/uniqlo-price/scripts/install.sh --password '新密码'` 设置新密码，或 `--no-auth` 关闭。也可以直接编辑 `/opt/uniqlo-price/.env` 的 `UQ_ACCESS_PASSWORD` 后 `systemctl restart uniqlo-price`。

**Q：图片显示「暂无商品图」？**  
商品图由 VPS 后端代理抓取并校验；如果瞬时网络失败，前端会显示占位图，稍后刷新或点详情页「刷新当前价」重试。若长期失败，查看日志里是否有「获取商品图失败」。

**Q：怎么备份或迁移？**  
只需要保留 `data/uqprice.db`（以及同目录 `-wal/-shm` 文件，建议停服务后整体复制 `data/`）和 `.env`。图片缓存 `data/cache/images` 可删可重建。

## 使用边界与免责声明

- 本项目是个人自用工具，与优衣库（UNIQLO）及其关联公司无任何隶属、合作或授权关系；商品名称、商标、图片等权利归其各自权利人所有。
- 数据来自优衣库中国官网面向公众的页面与接口，仅供个人查询参考；默认刷新频率为每 6 小时、刷新关注商品时最多 2 个并发，请勿改成高频抓取或用于商业转载、对外提供数据服务。
- 本工具不登录、不读写用户购物车、不代下单、不自动购买。官网接口随时可能调整或限制访问，本项目不保证永久可用，也不对因数据延迟、接口变化或使用造成的任何损失负责。
- 最终价格、促销资格、库存和订单结果一律以优衣库官网页面及结算页为准。

# uniqlo-price

放在自己 VPS 上用的优衣库查价小工具。页面名「优衣查价」，但它**不是要做一个公开的比价网站，也不是复刻哪一家的查价站**，只解决个人买衣服前的三个问题：

1. 这件现在官网卖多少钱？
2. 我想穿的尺码还有没有货？
3. 我先关注着，之后价格变了没有？

仓库地址（公开）：<https://github.com/xiaojin123333/uniqlo-price>

> 个人自用项目，与优衣库品牌方无关。价格、促销和库存均来自优衣库中国官网公开接口，最终以官网商品页和结算页为准。

## 和公开查价站的区别

| | 公开查价站（最初参考的那类网站） | 这个仓库 |
| --- | --- | --- |
| 使用对象 | 面向所有访客的第三方网站 | 只有我自己用的私人工具，可加访问密码 |
| 内容范围 | 逛全站：今日降价、往期降价、好价精选、上新联名、全站查价、榜单 | 只查我输入的货号或关键词，只跟踪我加入关注的商品 |
| 数据归属 | 由站方采集、整理并长期维护的全站数据 | 我的 VPS 直接向官网公开接口查询，数据存在我自己的 SQLite 文件里 |
| 历史记录 | 站方已经积累好的丰富历史 | 从我第一次查询某件商品时才开始记；不伪造历史，也不承诺一上来就很完整 |
| 购买建议 | 有「好价可入」「值不值得买」之类的站方评分或推荐 | 不做推荐评分。只展示官网现价、原价、折扣、促销标签和我本地记录的最低价 |
| 社区 / 账号 | 可能有收藏、用户、分享等站点功能 | 没有注册登录、没有多用户、没有社区 |
| 通知 | 公开站可能配套推送等 | 没有任何通知，需要看的时候打开页面就行 |
| 运行方式 | 访问别人部署好的网站 | 我自己的 VPS 上用脚本部署成 systemd 服务，不用 Docker |

一句话：公开站是「给所有人逛的优衣库折扣社区」，这个是「只盯我自己想买的几件衣服的私人查价记录本」。

## 功能（只保留自己会用到的）

- **查价**：输入 6 位货号精确查，也可以输入关键词（如「羽绒服」）搜索，支持加载更多。
- **看当前信息**：现价、原价、折扣、限时特优截止时间、商品图、去官网链接、复制货号。
- **看尺码库存**：按颜色列出每个尺码的状态——有货 / 仅剩少量 / 无货，来源是官网线上配送口径。
- **关注清单**：想买的点「关注」；不想看了取消关注。取消关注不会删除历史记录。
- **价位记录**：首次查询某商品时记录第一条；之后价格、原价、促销标签或有货尺码数量发生变化时追加一条，详情页有价格曲线和明细表。
- **自动刷新**：只刷新已关注商品，默认每 6 小时一次；也能在页面手动点「刷新关注价」。
- **私人访问**：可选设置访问密码（HTTP Basic Auth）；也可以不设，只靠安全组限制来源 IP。
- **界面适配**：电脑和手机浏览器都能用，页面资源全部自托管，不依赖外部 CDN 或前端构建。

没做的：全站扫描、全站降价榜、新品/联名栏目、好价评分、推送通知、用户系统。这些不是自用查价的刚需，也会让工具变重。

## 部署到自己的 VPS

适合：Debian 11+ / Ubuntu 22.04+ / Rocky Linux 9+ 等带 `systemd` 的常见 Linux。1 核 1G 就够，不需要 Docker、Nginx、MySQL、Redis、Node。脚本会自动安装 Python 依赖并注册 `uniqlo-price.service`。

### 从 GitHub 直接拉取（全新安装）

```bash
# 没装 git 的话先装：Debian/Ubuntu 用 apt-get，RHEL 系用 dnf install -y git
sudo apt-get update && sudo apt-get install -y git

sudo git clone https://github.com/xiaojin123333/uniqlo-price.git /opt/uniqlo-price
cd /opt/uniqlo-price
sudo bash scripts/install.sh
```

推荐加一个访问密码（只支持字母、数字和 `@ . _ -`，4～128 位）：

```bash
sudo bash scripts/install.sh --password 'MyUq@2026'
```

其他参数：

```bash
sudo bash scripts/install.sh --port 9000       # 改监听端口，默认 8088
sudo bash scripts/install.sh --interval 10800  # 自动刷新间隔（秒），默认 21600 = 6 小时，最低 300
sudo bash scripts/install.sh --dir /srv/uniqlo-price  # 自定义安装目录
sudo bash scripts/install.sh --help
```

也可以把仓库下载成压缩包，上传到 VPS 后解压，进入目录执行 `sudo bash scripts/install.sh`。

### 访问

```text
http://你的VPS公网IP:8088
```

如果设置了访问密码，浏览器会弹登录框：用户名随意，密码填通过 `--password` 设置的值。

打不开时依次检查：

1. 云厂商安全组 / 防火墙有没有放行 TCP 端口（默认 `8088`）；系统内 `ufw` / `firewalld` 也要放行。
2. `systemctl status uniqlo-price` 看服务是否在运行。
3. `journalctl -u uniqlo-price -n 100 --no-pager` 看最近日志。

> 如果只允许自己访问，建议安全组里只放行自己的 IP；HTTP Basic Auth 是明文传输密码，对安全要求高的话可以自己前面加一层 HTTPS 反向代理。

## 日常使用

1. 首页输入货号或关键词查价。
2. 点商品卡片看详情、各色尺码和价位记录；首次查看就会在本地记下该商品。
3. 想盯价格的商品点「关注」。之后服务会按间隔自动刷新，也能手动刷新。
4. 首页看关注清单和统计，详情页看价格曲线、跟踪低价和变化明细。
5. 不需要了就在清单里取消关注，历史记录仍保留。

价位记录口径：

- 只从**本工具第一次查询该商品**开始记录，无法凭空补出过去的官网价格。
- 只在价格、原价、促销标签或有货尺码数量变化时新增记录，不重复堆相同数据。
- 库存数量是官网接口返回值，部分会按上限显示（例如最多 20），所以页面侧重「有货 / 仅剩少量 / 无货」，不保证精确件数。
- 页面显示的时间按北京时间（Asia/Shanghai）格式化；促销具体截止时间以官网结算页为准。

## 常用运维

```bash
# 查看状态 / 日志
systemctl status uniqlo-price
journalctl -u uniqlo-price -f

# 改配置或换端口后重启
sudo nano /opt/uniqlo-price/.env
sudo systemctl restart uniqlo-price

# 从 GitHub 更新到最新版本（保留 data/ 和 .env）
cd /opt/uniqlo-price
sudo git pull --ff-only
sudo bash scripts/install.sh
```

卸载：

```bash
# 移除服务和程序，保留 /opt/uniqlo-price/data 里的价位记录
sudo bash /opt/uniqlo-price/scripts/uninstall.sh

# 彻底删除程序、数据库、.env 和专用系统用户
sudo bash /opt/uniqlo-price/scripts/uninstall.sh --purge
```

## 配置

配置文件在 `/opt/uniqlo-price/.env`（权限 640），改完执行 `sudo systemctl restart uniqlo-price`。

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `UQ_PORT` | `8088` | 监听端口，建议用安装脚本 `--port` 一起改 |
| `UQ_HOST` | `0.0.0.0` | 监听地址；只给本机反代访问时改 `127.0.0.1` |
| `UQ_REFRESH_INTERVAL` | `21600` | 自动刷新间隔（秒），最低 300 |
| `UQ_ACCESS_PASSWORD` | 空 | 访问密码；空为不启用。可用安装脚本 `--password 新密码` 或 `--no-auth` |
| `UQ_DATA_DIR` | `/opt/uniqlo-price/data` | 数据库与图片缓存目录 |
| `UQ_REQUEST_TIMEOUT` | `20` | 请求官网超时秒数（5～60） |
| `UQ_SCHEDULER` | `1` | 是否启用自动刷新，`0` 关闭 |
| `UQ_PROXY` | 空 | 需要时填 HTTP 代理地址；默认忽略系统代理环境变量 |

数据只有两样：`data/uqprice.db`（SQLite，关注、商品资料、价位快照、刷新记录）和 `data/cache/images/`（商品图缓存，可删，会自动重建）。备份或迁移时停掉服务，复制整个 `data/` 目录和 `.env` 即可。

## 实现说明

- 后端：Python + FastAPI + Uvicorn（单进程），SQLite（WAL），httpx 访问官网公开接口。
- 定时刷新：进程内 asyncio 定时器，只查已关注商品，最多 2 个并发；不需要系统 cron。
- 前端：原生 HTML/CSS/JS，无构建、无第三方库；价格曲线是手写的响应式 SVG。
- 商品图：官网图床会拦截浏览器热链，所以后端代理 `/api/image` 抓取并缓存；只允许 `www.uniqlo.cn/hmall/test/` 下的图片路径。
- 不登录账号、不访问购物车、不下单、不发送通知；默认低频访问官网。

主要文件：

```text
app/uniqlo.py     官网接口适配和字段归一化（官网改版时主要改这里）
app/service.py    查价、关注、刷新、价格统计、图片缓存、定时器
app/db.py         SQLite 表结构和读写
app/main.py       FastAPI 路由、可选访问密码、安全响应头
app/static/       前端页面
scripts/          install.sh / uninstall.sh
tests/            pytest 测试
docs/screenshots/ 界面截图
```

界面截图（可选看）：[首页](docs/screenshots/home-desktop.png) · [商品详情与价位记录](docs/screenshots/detail-desktop.png) · [关键词搜索](docs/screenshots/search-desktop.png) · [手机首页](docs/screenshots/home-mobile.png) · [手机详情](docs/screenshots/detail-mobile.png)

## 常见问题

**官网查不到数据 / 提示暂时无法访问**  
先看 `journalctl -u uniqlo-price -n 100 --no-pager`，再确认 VPS 能访问 `https://www.uniqlo.cn/`。部分机房 IP 可能被官网风控，可以换 IP/地区，或在 `.env` 配 `UQ_PROXY`。官网使用的是公开但非承诺稳定的接口，改版后可能需要更新 `app/uniqlo.py`。

**为什么历史价位只有一条？**  
因为刚从首次查询开始记，且只有变化才追加。关注后放一段时间，等官网调价就会积累起来。

**会不会推送提醒？**  
不会。除了页面上的关注清单和价位记录，没有任何邮件、微信、Telegram 通知。

**忘记密码 / 想关闭密码？**

```bash
sudo bash /opt/uniqlo-price/scripts/install.sh --password '新密码'
# 或者关闭密码
sudo bash /opt/uniqlo-price/scripts/install.sh --no-auth
```

**本地开发 / 测试**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
UQ_SCHEDULER=0 UQ_PORT=8088 python -m app
```

本次交付时测试为 27 项通过，并用真实浏览器验证了桌面 / 手机端的搜索、关注、刷新、详情图片、价格曲线和自动刷新。部署脚本已做 `bash -n` 语法检查，但尚未在真实 Linux VPS 上实际跑过 systemd 安装流程，第一次部署若有报错请把终端或日志发给我。

## 免责声明

这是个人自用工具，与优衣库（UNIQLO）及其关联公司没有隶属、合作或授权关系；相关商标、商品名称和图片归各自权利人所有。数据仅供自己买前参考，请低频使用，不要改成高频抓取或对外提供数据服务。最终价格、库存、促销和订单结果以优衣库官网为准。

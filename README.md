# uniqlo-price

个人自用的优衣库查价工具，部署在自己的 VPS 上，用来查官网价格、尺码库存，并记录关注商品的价格变化。

## 功能

- **查价**：输入 6 位货号精确查询，也支持中文关键词搜索。
- **商品详情**：现价、原价、折扣、限时特优截止时间、商品图、官网链接、复制货号。
- **尺码库存**：按颜色查看每个尺码是有货、仅剩少量还是无货。
- **关注清单**：关注想买的商品，可随时取消关注；取消后历史记录仍保留。
- **价位记录**：从首次查询该商品开始记录；价格、促销标签或有货尺码变化时追加一条，详情页可看价格曲线和明细。
- **自动刷新**：只刷新已关注的商品，默认每 6 小时一次，也可以手动刷新。
- **访问密码**：可选启用；不启用则直接访问。手机和电脑都能用。
- **其他**：不发送任何通知、不使用 Docker、不依赖外部 CDN；不登录账号、不下单。

## 部署

适用于带 systemd 的常见 Linux（Debian 11+ / Ubuntu 22.04+ / Rocky Linux 9+ 等），1 核 1G 内存即可。

```bash
# 没有 git 先安装（已有可跳过）
sudo apt-get update && sudo apt-get install -y git

sudo git clone https://github.com/xiaojin123333/uniqlo-price.git /opt/uniqlo-price
cd /opt/uniqlo-price
sudo bash scripts/install.sh
```

需要访问密码或换端口时：

```bash
sudo bash scripts/install.sh --password '你的密码'   # 密码仅支持字母、数字和 @ . _ -
sudo bash scripts/install.sh --port 9000            # 默认端口 8088
```

安装完成后访问 `http://你的VPS公网IP:8088`，并在云厂商安全组 / 防火墙放行对应的 TCP 端口。如果设置了访问密码，浏览器弹窗里用户名随意填，密码填你设置的值。

更新：

```bash
cd /opt/uniqlo-price
sudo git pull --ff-only
sudo bash scripts/install.sh
```

卸载：

```bash
sudo bash /opt/uniqlo-price/scripts/uninstall.sh          # 保留价位记录
sudo bash /opt/uniqlo-price/scripts/uninstall.sh --purge  # 连同数据一起删除
```

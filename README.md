# uniqlo-price 折扣数据归档

本分支由 VPS 在每日折扣扫描完成后自动生成并推送，只包含优衣库中国官网公开的折扣商品数据，不包含关注清单、个人价格记录、访问密码或数据库文件。

## 文件

- `latest.json`：最新一天的完整快照
- `archive/YYYY-MM-DD.json`：每天一份完整历史快照，永久保留（同一天重新扫描会更新当天文件）
- `summary.json`：所有历史日期的数量和档位汇总

## 分档规则

按官网原价折扣力度自动分类，仅供参考：

| 档位 | 规则 |
| --- | --- |
| 好价购买 `good` | 现价 ≤ 原价 × 50%（5折及以下） |
| 按需购买 `needed` | 5折 < 折扣 ≤ 7折 |
| 谨慎购买 `cautious` | 折扣 > 7折 |

## 主要字段

- `scan_date` / `captured_at`：扫描日期（北京时间）与时间戳
- `product_id`：官网内部商品 ID，用于拼接商品详情链接
- `code`：6 位货号
- `name` / `gender` / `gender_group` / `category` / `season`
- `price` / `origin_price` / `discount`
- `tier` / `tier_label`：折扣档位
- `label` / `status_label`：促销标签（限时特优 / 超值精选）
- `promo_end`：促销截止时间戳（可能为空）
- `image_url` / `product_url`：官网商品图与商品详情链接

数据仅供个人买前参考，最终价格、促销和库存以优衣库官网为准。

# 变更记录

格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循[语义化版本](https://semver.org/lang/zh-CN/)。

## [0.1.0] - 2026-12-02

首个版本。

### 新增

- 八平台取数：东方财富、同花顺、开盘啦、通达信、雪球、财联社、淘股吧、大智慧
- `HotRankClient` 客户端，支持线程池并发取数（默认 8 worker）
- `snapshot()` / `check()` / `platform_top()` 三个便捷函数
- 综合排名算法：至少 3 平台上榜，按上榜名次算术平均排序，同分时平台数多者优先
- 跨平台股票名回填，覆盖综合榜与各平台榜
- 富信息回填：概念标签、涨停原因、连板数、价格、涨幅、热度
- 失效自检：逐平台探测连通性与解析行数，并探活聚合页兜底入口
- `sources.json` 数据源配置：接口覆盖、禁用平台、聚合页入口
- 命令行 `ashare-hots`，支持 `--json` / `--top` / `--timeout` / `--config` / `--check`
- `Transport` 结构化协议，可注入自定义传输层
- `HotRankSnapshot.to_payload()` 输出与原脚本兼容的 JSON 结构
- 完整类型标注与 `py.typed` 标记，支持 mypy strict

### 说明

- 东方财富接口必须携带 `Content-Type: application/json`，否则返回 `data: null`
- 雪球榜单可能混入港股，非 6 位代码会被丢弃
- 已发布至 PyPI：`pip install ashare-hots`
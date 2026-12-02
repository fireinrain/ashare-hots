# ashare-hots

[![PyPI](https://img.shields.io/pypi/v/ashare-hots.svg)](https://pypi.org/project/ashare-hots/)
[![Python](https://img.shields.io/pypi/pyversions/ashare-hots.svg)](https://pypi.org/project/ashare-hots/)
[![Typed](https://img.shields.io/badge/typed-py.typed-blue.svg)](https://pypi.org/project/ashare-hots/)

多平台 A 股热门股票榜单聚合 SDK。

它把 8 个平台的公开热门榜接口聚合为一个综合榜单：候选股票至少在 3 个平台
上榜，按各平台上榜名次的平均值排序。接口口径与综合算法参考
[stock-hots-skill](https://github.com/awam-skills/stock-hots-skill)，
本 SDK 提供类型安全、可测试、可嵌入的 Python 实现，并附带同口径的命令行工具。

```python
from ashare_hots import HotRankClient

with HotRankClient() as client:
    snapshot = client.snapshot(top_n=10)

for stock in snapshot.top:
    print(stock.rank, stock.code, stock.name, stock.avg_rank)
```

---

## 目录

- [特性](#特性)
- [安装](#安装)
- [快速开始](#快速开始)
- [API 参考](#api-参考)
- [数据模型](#数据模型)
- [数据源配置](#数据源配置)
- [命令行](#命令行)
- [平台与接口说明](#平台与接口说明)
- [综合排名算法](#综合排名算法)
- [失效自检](#失效自检)
- [与原脚本的差异](#与原脚本的差异)
- [已知限制](#已知限制)
- [开发与测试](#开发与测试)
- [发布](#发布)
- [许可证](#许可证)

## 特性

- **八平台聚合**：东方财富、同花顺、开盘啦、通达信、雪球、财联社、淘股吧、大智慧
- **并发取数**：线程池并行请求，默认 8 个 worker，单平台失败不影响整体
- **类型安全**：全部返回值是 Pydantic 不可变模型，字段有明确语义
- **富信息回填**：概念标签、涨停原因、连板数、价格、涨幅、热度跨平台互补
- **显式降级**：每平台状态为 `ok` / `disabled` / `empty` / `fail: 原因`，绝不静默吞错
- **失效自检**：逐平台探测连通性与解析行数，并探活聚合页兜底入口
- **零网络测试**：70 个用例基于真实接口报文快照，可离线复现
- **可替换传输层**：`Transport` 协议只要求 3 个方法，便于注入 Mock 或异步实现

## 安装

需要 Python 3.11 及以上。已发布至 PyPI：
[ashare-hots](https://pypi.org/project/ashare-hots/)。

### 从 PyPI 安装

```bash
pip install ashare-hots
```

或使用 uv：

```bash
uv add ashare-hots
```

安装后可验证：

```bash
ashare-hots --check
```

### 从源码安装

```bash
git clone https://github.com/fireinrain/ashare-hots.git
cd ashare-hots
uv sync
```

或在源码目录内用 pip 可编辑安装：

```bash
pip install -e .
```

### 版本说明

当前版本 `0.1.0`。版本号唯一来源是
[__init__.py](src/ashare_hots/__init__.py) 中的 `__version__`，
`pyproject.toml` 通过 `[tool.hatch.version]` 动态读取，避免两处不同步：

```python
import ashare_hots
print(ashare_hots.__version__)   # 0.1.0
```

## 快速开始

### 综合榜单

```python
from ashare_hots import HotRankClient

with HotRankClient() as client:
    snapshot = client.snapshot(top_n=10, min_platforms=3)

print(snapshot.snapshot_time)          # 2026-12-02T18:13:03+08:00
print(snapshot.ok_platforms)           # ['em', 'ths', 'kpl', ...]
for stock in snapshot.top:
    print(f"{stock.rank:2d} {stock.code} {stock.name} "
          f"avg={stock.avg_rank} platforms={stock.platform_count}")
```

输出示例：

```
 1  600410  华胜天成  avg=2.12 platforms=8
 2  000158  常山北明  avg=2.88 platforms=8
 3  002261  拓维信息  avg=3.14 platforms=7
```

### 单平台榜单

```python
stocks = client.platform_top("tdx", n=10)
for stock in stocks:
    print(stock.rank, stock.code, stock.name, stock.board)
```

### 便捷函数

无需管理客户端生命周期时，可用模块级函数：

```python
from ashare_hots import snapshot, check, platform_top

snap = snapshot(top_n=10)                 # 取一次综合榜单
report = check()                          # 跑一次失效自检
stocks = platform_top("em", n=5)          # 取单平台榜单
```

## API 参考

### `HotRankClient`

编排取数、解析、排名与自检的主入口。

```python
HotRankClient(
    config: SourcesConfig | None = None,
    transport: Transport | None = None,
    timeout: float = 20.0,
    max_workers: int = 8,
)
```

| 参数 | 说明 |
| --- | --- |
| `config` | 数据源配置，缺省读取工作目录 `sources.json`，再回落内置默认 |
| `transport` | 自定义传输层，主要用于测试；缺省用 httpx |
| `timeout` | 单请求超时秒数 |
| `max_workers` | 并发取数的最大线程数 |

支持 `with` 语句，退出时自动释放连接。

| 方法 | 返回 | 说明 |
| --- | --- | --- |
| `fetch(keys=None)` | `dict[PlatformKey, PlatformResult]` | 并行取数并解析指定平台 |
| `snapshot(top_n=10, min_platforms=3, keys=None)` | `HotRankSnapshot` | 取全量数据并生成综合榜单 |
| `platform_top(key, n=10)` | `list[HotStock]` | 取单个平台榜单前 n 名 |
| `check()` | `HealthReport` | 逐平台探测 + 聚合页探活 |
| `close()` | `None` | 释放传输层资源 |

### 模块级便捷函数

| 函数 | 说明 |
| --- | --- |
| `snapshot(top_n=10, min_platforms=3, config_path=None)` | 一次性综合榜单 |
| `check(config_path=None)` | 一次性失效自检 |
| `platform_top(key, n=10, config_path=None)` | 一次性单平台榜单 |
| `load_sources_config(path=None)` | 加载数据源配置 |
| `aggregate(results, top_n=10, min_platforms=3)` | 直接对已解析数据做综合排名 |
| `fill_names(results)` | 跨平台回填缺失的股票名 |
| `extract_code(value)` | 从 `SH600410` / `sz000158` 等提取 6 位代码 |

### 自定义传输层

`Transport` 是结构化协议，实现以下三个方法即可：

```python
from typing import Any

from ashare_hots import HotRankClient, PlatformKey, TransportError


class MyTransport:
    def fetch(self, key: PlatformKey, url: str, timeout: float) -> Any:
        """返回已解码的 JSON 载荷，失败时抛 TransportError。"""
        ...

    def probe(self, url: str, timeout: float) -> None:
        """页面可达时正常返回，失败时抛 TransportError。"""
        ...

    def close(self) -> None:
        """释放资源。"""
        ...


client = HotRankClient(transport=MyTransport())
```

## 数据模型

### `HotStock`

单个平台榜单中的一条股票。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `rank` | `int` | 平台内名次，1 为最热 |
| `code` | `str` | 6 位 A 股代码，不含交易所前缀 |
| `name` | `str \| None` | 股票名，部分平台不提供 |
| `price` | `float \| None` | 最新价 |
| `pct` | `float \| None` | 涨跌幅（百分比数值） |
| `heat` | `float \| None` | 平台原生热度值，各平台量纲不同 |
| `concepts` | `list[str]` | 概念或板块标签 |
| `reason` | `str \| None` | 涨停原因或分析说明 |
| `board` | `str \| None` | 连板描述，如 `5连板`、`4天3板` |

### `PlatformResult`

单个平台的取数结果与状态。

| 字段 / 属性 | 说明 |
| --- | --- |
| `key` / `label` / `depth` | 平台标识、中文名、采样深度 |
| `status` | `PlatformStatus` 枚举：`OK` / `DISABLED` / `EMPTY` / `FAIL` |
| `error` | 失败原因，仅 `FAIL` 时有值 |
| `stocks` | 解析出的榜单列表 |
| `status_text` | 契约字符串：`ok` / `disabled` / `empty` / `fail: <原因>` |
| `top(n)` | 取前 n 名 |

### `AggregateStock`

综合榜单中的一条股票。

| 字段 | 说明 |
| --- | --- |
| `rank` | 综合名次 |
| `avg_rank` | 上榜平台名次平均值，保留两位小数 |
| `platform_count` | 上榜平台数 |
| `ranks` | 各平台原始名次，未上榜为 `None` |
| `best_platforms` | 取得最优名次的平台中文名列表 |
| `concepts` / `reason` / `board` / `price` / `pct` | 跨平台回填的富信息 |

### `HotRankSnapshot`

一次完整取数的不可变快照。

| 字段 / 属性 / 方法 | 说明 |
| --- | --- |
| `snapshot_time` | 快照时间，固定 UTC+8 |
| `algorithm` / `min_platforms` / `top_n` | 本次计算口径 |
| `config_source` | 配置来源：`builtin-defaults` 或配置文件绝对路径 |
| `results` | 各平台 `PlatformResult` |
| `ok_platforms` | 状态为 `ok` 的平台 key 列表 |
| `top` | 综合榜单 |
| `unavailable` | 非 `ok` 平台列表（含禁用、空、失败） |
| `platform_top(key, n)` | 取指定平台前 n 名 |
| `to_payload()` | 生成与原脚本 `--json` 兼容的字典 |

### `HealthReport`

自检报告。

| 字段 / 属性 | 说明 |
| --- | --- |
| `platforms` | 各平台探测结果 |
| `aggregator_page` | 聚合页 URL |
| `aggregator_ok` | 聚合页是否可达 |
| `aggregator_error` | 探活失败原因 |
| `healthy` | 所有启用平台正常且聚合页可达时为 `True` |

## 数据源配置

`HotRankClient` 默认读取**工作目录**下的 `sources.json`；文件不存在时回落内置默认。
显式传入不存在的路径会抛 `FileNotFoundError`，避免拼错路径后静默用默认值。

```json
{
  "urls": {
    "em": "https://emappdata.eastmoney.com/stockrank/getAllCurrentList"
  },
  "disabled": ["cls"],
  "aggregator_page": "http://wzslinker.top/companys/情绪为王-01八一热榜.html"
}
```

| 键 | 说明 |
| --- | --- |
| `urls` | 覆盖内置接口地址，未知 key 会告警并忽略 |
| `disabled` | 禁用平台：不请求、不进综合、不计入自检失败 |
| `aggregator_page` | 聚合页兜底入口，自检时探活 |

加载与使用：

```python
from ashare_hots import HotRankClient, load_sources_config

config = load_sources_config("custom.json")
print(config.source)          # 配置来源
print(config.enabled)         # 未被禁用的平台

with HotRankClient(config=config) as client:
    snapshot = client.snapshot()
```

## 命令行

```bash
uv run ashare-hots                  # 人类可读的综合前十
uv run ashare-hots --json           # JSON 输出到 stdout
uv run ashare-hots --json out.json  # JSON 写入文件
uv run ashare-hots --check          # 失效自检，失效时退出码 1
uv run ashare-hots --top 20 --timeout 30 --config custom.json
```

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `--json [FILE]` | 不输出 JSON | 省略值或 `-` 表示 stdout，可跟文件路径 |
| `--top N` | `10` | 综合榜单取前 N |
| `--timeout S` | `20` | 请求超时秒数 |
| `--config PATH` | 自动查找 | `sources.json` 路径 |
| `--check` | 关闭 | 只做失效自检 |

人类可读输出示例：

```
综合前十（2026-12-02T18:13:03+08:00，上榜平台平均名次口径）
 1  华胜天成  600410  东财:1 同花顺:2 开盘啦:1 通达信:1 雪球:4 财联社:2 淘股吧:4 大智慧:2
 2  常山北明  000158  东财:2 同花顺:3 开盘啦:3 通达信:2 雪球:8 财联社:1 淘股吧:1 大智慧:3
 3  拓维信息  002261  东财:3 同花顺:4 开盘啦:2 通达信:3 雪球: - 财联社:3 淘股吧:3 大智慧:4
```

`--check` 输出示例：

```
配置来源：/path/to/sources.json
  em   东财     OK      rows=100
  ths  同花顺    OK      rows=100
  kpl  开盘啦    OK      rows=50
  tdx  通达信    OK      rows=100
  xq   雪球     OK      rows=7
  cls  财联社    OK      rows=30
  tgb  淘股吧    OK      rows=50
  dzh  大智慧    OK      rows=100
  agg  聚合页    OK
自检结果：通过
```

## 平台与接口说明

| key | 平台 | 方式 | 采样深度 | 名次来源 | 富信息 |
| --- | --- | --- | --- | --- | --- |
| `em` | 东方财富 | POST JSON | 100 | `rk` 或列表顺序 | 无 |
| `ths` | 同花顺 | GET | 100 | `order` | 热度、概念 |
| `kpl` | 开盘啦 | GET（代理） | 50 | 第 5 列 | 涨跌幅 |
| `tdx` | 通达信 | GET（代理） | 100 | `ranking` 列 | 价格、概念、原因、连板 |
| `xq` | 雪球 | GET（代理） | 100 | 列表顺序 | 热度、价格、涨跌幅 |
| `cls` | 财联社 | GET（代理） | 30 | 列表顺序 | 价格、涨跌幅 |
| `tgb` | 淘股吧 | GET（代理） | 50 | `ranking` | 热度、概念、原因、连板 |
| `dzh` | 大智慧 | GET | 100 | 列表顺序 | 热度值 |

几点实现细节：

- **东方财富必须带 `Content-Type: application/json`**，否则接口返回
  `{"status":-1,"data":null}`。这是实际接入时最容易踩的坑。
- 东方财富需 POST 一个 `{"pageNo":1,"pageSize":100}` 的 body，空 body 只回 10 行。
- 通达信返回 `[[meta], [header], row, ...]` 的数组结构，需按 header 的列名取值。
- 雪球返回的是 7 行而非 100 行，`depth` 只用于名次裁剪，不影响解析。
- 雪球榜单会混入港股（如 `00700`），`extract_code` 对不足 6 位的代码返回空串，
  这些条目会被丢弃。
- `wzslinker.top` 是上游作者自建的代理，用于转发跨域或需特殊签名的接口。

## 综合排名算法

1. **名次索引**：按各平台 `depth` 裁剪，超出深度的名次不计入（避免短榜单被稀释）。
2. **候选资格**：至少在 `min_platforms`（默认 3）个平台出现，防止单平台刷榜。
3. **得分**：上榜平台名次的算术平均，越小越热。
4. **同分裁决**：上榜平台数多者优先。
5. **排序**：按 `(平均名次, -上榜平台数)` 升序，取前 `top_n`。

代码位置：[ranking.py](src/ashare_hots/ranking.py)。

```python
from ashare_hots import aggregate

# 直接对已解析的 HotStock 列表做综合排名
stocks = aggregate(results, top_n=10, min_platforms=3)
```

## 失效自检

`check()` 会做两件事：

1. **逐平台探测**：请求接口并解析，统计行数。行数为 0 记为 `empty`
   （通常意味着接口结构变了），请求或解析异常记为 `fail`。
2. **聚合页探活**：请求兜底聚合页，非 2xx 视为不可达。

任一启用平台非 `ok` 或聚合页不可达，`healthy` 即为 `False`，CLI 退出码为 1。
禁用平台不计入失败判定。

```python
from ashare_hots import check

report = check()
if not report.healthy:
    for result in report.platforms.values():
        if result.status_text != "ok" and result.status_text != "disabled":
            print(result.label, result.status_text)
```

## 与原脚本的差异

| 方面 | stock-hots-skill | 本 SDK |
| --- | --- | --- |
| 依赖 | 仅标准库 | httpx / orjson / pydantic |
| 并发 | 串行 | 线程池并行（默认 8） |
| 数据模型 | 裸 dict | Pydantic 不可变模型 |
| 股票名回填 | 仅综合榜 | 综合榜 + 各平台榜 |
| 富信息 | 仅 code / name / rank | 概念、原因、连板、价格、涨幅、热度 |
| 配置缺失 | 静默回落 | 显式路径缺失抛错 |
| 编码兼容 | utf-8 → gbk | utf-8 → gbk → gb18030 |
| 测试 | 无 | 70 个用例，基于真实报文 |

## 已知限制

- 接口由第三方站点提供，**无 SLA 保证**，结构变更可能导致解析失败；
  请用 `--check` 或 `check()` 做定期巡检。
- 综合名次与上游「聚合页」展示的名次口径不同，两者不应直接比较。
- 各平台热度值量纲不同，`heat` 仅在同一平台内可比，不参与综合计算。
- 雪球榜单可能包含港股，非 6 位代码会被丢弃。
- 数据仅供研究参考，不构成投资建议。

## 开发与测试

```bash
uv sync                                  # 安装依赖（含 dev 组）
uv run ruff check src tests              # 静态检查
uv run ruff format --check src tests     # 格式检查
uv run mypy                              # 类型检查（strict）
uv run pytest                            # 运行测试
```

测试位于 `tests/`，使用 `tests/fixtures/` 中记录的真实接口报文，
**不依赖网络**。覆盖范围：

| 文件 | 覆盖内容 |
| --- | --- |
| `test_parsers.py` | 8 平台解析器、代码提取、空载荷容错 |
| `test_ranking.py` | 名次索引、深度裁剪、综合排序、同分裁决、名称回填 |
| `test_client.py` | 并发编排、失败/禁用/空结果状态、自检、JSON 契约 |
| `test_config.py` | 配置加载、覆盖、回落、异常路径 |
| `test_fetch.py` | 多编码解码、POST/GET 选择、HTTP 错误、探活 |

项目结构与包管理遵循仓库根目录的 `AGENTS.md`：uv 管理依赖、ruff 检查与格式化、
mypy strict、pytest 测试。

## 发布

### 版本号管理

版本号只有一个来源：`src/ashare_hots/__init__.py` 的 `__version__`。
`pyproject.toml` 用 `[tool.hatch.version] path` 动态读取，改一处即可。

发版步骤：

1. 修改 `__version__`（遵循语义化版本，例如 `0.1.0` → `0.2.0`）
2. 跑完整校验（见上节四条命令）
3. 构建并检查产物
4. 上传

### 构建

```bash
rm -rf dist
uv build
```

产物为 `dist/ashare_hots-<version>-py3-none-any.whl` 与 `.tar.gz`。
sdist 已显式排除 `.idea`、`AGENTS.md`、`uv.lock`、`sources.json`，
避免把本地环境文件打进发布包。

### 上传到 PyPI

`0.1.0` 已发布至 [PyPI](https://pypi.org/project/ashare-hots/)。

后续发版需配置 API token（在 PyPI 账号设置页创建，scope 建议限定到本项目）：

```bash
export UV_PUBLISH_TOKEN=pypi-xxxxxxxxxxxx
uv publish --trusted-publishing never
```

也可显式传 token：

```bash
uv publish -u __token__ -p pypi-xxxxxxxxxxxx
```

> 注意：PyPI 的版本号一旦上传即不可复用，发坏只能发新版本号。
> 因此建议每次发版前先做 `uv publish --dry-run` 与 TestPyPI 验证。

### 先发 TestPyPI 验证

正式发布前建议先在 TestPyPI 干跑一遍：

```bash
uv publish --publish-url https://test.pypi.org/legacy/ \
           -u __token__ -p <testpypi-token>
```

再从 TestPyPI 安装验证：

```bash
uv venv /tmp/verify && source /tmp/verify/bin/activate
pip install --index-url https://test.pypi.org/simple/ \
            --extra-index-url https://pypi.org/simple/ ashare-hots
ashare-hots --check
```

### 检查产物元数据

```bash
uv publish --dry-run
```

这会校验两个分发包可被索引接受，但不上传。发布前务必确认：

- `METADATA` 中 `Description-Content-Type: text/markdown` 存在（README 会渲染到 PyPI 项目页）
- `entry_points.txt` 中有 `ashare-hots = ashare_hots.cli:main`
- wheel 内含 `py.typed`（下游可获得类型提示）

### 可选：CI 可信发布

若用 GitHub Actions，可配置 Trusted Publishing 免 token：

```yaml
- uses: pypa/gh-action-pypi-publish@release/v1
```

需在 PyPI 项目设置中登记 workflow 的 `owner/repo`、workflow 文件名与环境名。

## 许可证

本 SDK 为独立实现，未复制上游代码。上游接口与数据归各平台所有，
使用前请自行确认各平台的服务条款。
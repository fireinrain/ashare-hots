"""Command line interface mirroring the stock-hots reference script."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import orjson

from ashare_hots.client import HotRankClient
from ashare_hots.config import ORDER, PLATFORMS, load_sources_config
from ashare_hots.models import (
    HealthReport,
    HotRankSnapshot,
    PlatformResult,
    PlatformStatus,
)

_STATUS_ZH = {"disabled": "已禁用", "empty": "解析为空"}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ashare-hots",
        description="多平台热门股票榜单聚合：综合排名、各平台 TOP 与失效自检",
    )
    parser.add_argument(
        "--json",
        nargs="?",
        const="-",
        default=None,
        metavar="FILE",
        help="输出 JSON（省略值或 - 表示 stdout，可跟文件路径）",
    )
    parser.add_argument("--top", type=int, default=10, help="综合榜单取前 N")
    parser.add_argument("--timeout", type=float, default=20.0, help="请求超时秒数")
    parser.add_argument("--config", default=None, help="sources.json 路径")
    parser.add_argument(
        "--check", action="store_true", help="只做失效自检，不做综合计算"
    )
    return parser


def _status_reason(result: PlatformResult) -> str:
    return _STATUS_ZH.get(result.status.value, result.status_text)


def _print_snapshot(snapshot: HotRankSnapshot) -> None:
    labels = {key: PLATFORMS[key].label for key in ORDER}
    print(f"综合前十（{snapshot.snapshot_time.isoformat()}，上榜平台平均名次口径）")
    for stock in snapshot.top:
        ranks = " ".join(
            f"{labels[key]}:{value}" if value is not None else f"{labels[key]}: -"
            for key, value in stock.ranks.items()
        )
        print(f"{stock.rank:2d}  {stock.name or ''}  {stock.code}  {ranks}")
    if snapshot.unavailable:
        parts = [
            f"{result.label}（{_status_reason(result)}）"
            for result in snapshot.unavailable
        ]
        print(f"不可用平台：{'、'.join(parts)}")
    if len(snapshot.ok_platforms) < snapshot.min_platforms:
        print(
            f"警告：可用平台不足 {snapshot.min_platforms} 个，综合口径无候选；"
            "请检查 sources.json 或改走聚合页兜底路径。"
        )


def _print_health(report: HealthReport) -> None:
    print(f"配置来源：{report.config_source}")
    for key, result in report.platforms.items():
        if result.status is PlatformStatus.DISABLED:
            print(f"  {key:<4} {result.label:<6} DISABLED（已在配置中禁用）")
        elif result.status is PlatformStatus.OK:
            print(f"  {key:<4} {result.label:<6} OK      rows={len(result.stocks)}")
        elif result.status is PlatformStatus.EMPTY:
            print(f"  {key:<4} {result.label:<6} EMPTY   解析为空（疑似结构变动）")
        else:
            print(f"  {key:<4} {result.label:<6} FAIL    {result.error}")
    if report.aggregator_ok:
        print(f"  agg  {'聚合页':<6} OK")
    else:
        print(f"  agg  {'聚合页':<6} FAIL    {report.aggregator_error}")
    print(
        f"自检结果：{'通过' if report.healthy else '存在失效源，docs 结论可能已过期'}"
    )


def _write_json(payload: dict[str, object], target: str) -> None:
    text = orjson.dumps(payload, option=orjson.OPT_INDENT_2).decode("utf-8")
    if target == "-":
        print(text)
        return
    Path(target).write_text(text + "\n", encoding="utf-8")
    print(f"written: {target}")


def main(argv: list[str] | None = None) -> int:
    """Run the command line interface.

    Args:
        argv: Argument vector overriding ``sys.argv``.

    Returns:
        Process exit code, 1 when a self-check fails.

    """
    logging.basicConfig(
        level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s"
    )
    args = _build_parser().parse_args(argv)
    config = load_sources_config(args.config)

    with HotRankClient(config=config, timeout=args.timeout) as client:
        if args.check:
            report = client.check()
            _print_health(report)
            return 0 if report.healthy else 1
        result = client.snapshot(top_n=args.top)

    if args.json is not None:
        _write_json(result.to_payload(), args.json)
    else:
        _print_snapshot(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())

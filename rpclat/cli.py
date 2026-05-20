"""Command line interface for the rpclat probe."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .probe import EndpointReport, ProbeConfig, probe_endpoints, read_endpoints


def format_reports(reports: Sequence[EndpointReport]) -> str:
    """Render reports as a simple aligned text table."""
    header = 'endpoint'.ljust(42) + ' ' + 'ms'.rjust(8) + ' ' + 'block'.rjust(10) + ' ' + 'age_s'.rjust(8) + ' status'
    lines = [header, '-' * len(header)]
    for report in reports:
        latency = '-' if report.latency_ms is None else f'{report.latency_ms:.1f}'
        block = '-' if report.block_number is None else str(report.block_number)
        age = '-' if report.block_age_seconds is None else f'{report.block_age_seconds:.1f}'
        status = 'ok' if report.ok else f'error: {report.error}'
        lines.append(
            report.url.ljust(42) + ' ' + latency.rjust(8) + ' ' + block.rjust(10) + ' ' + age.rjust(8) + ' ' + status
        )
    return '\n'.join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='rpclat',
        description='Measure JSON-RPC latency and latest block age.',
    )
    parser.add_argument('endpoints', type=Path, help='file with one endpoint URL per line')
    parser.add_argument('--samples', type=int, default=5, help='samples per endpoint')
    parser.add_argument('--timeout', type=float, default=5.0, help='request timeout in seconds')
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        config = ProbeConfig(samples=args.samples, timeout=args.timeout)
        config.validate()
        urls = read_endpoints(args.endpoints)
    except (OSError, ValueError) as exc:
        print(f'rpclat: {exc}', file=sys.stderr)
        return 2
    if not urls:
        print('rpclat: no endpoints found', file=sys.stderr)
        return 2
    reports = probe_endpoints(urls, config)
    print(format_reports(reports))
    return 0 if any(report.ok for report in reports) else 1

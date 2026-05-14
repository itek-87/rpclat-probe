"""Core probing logic for JSON-RPC endpoints."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Callable, Sequence

JsonObject = dict[str, object]
Transport = Callable[[str, JsonObject, float], JsonObject]


@dataclass(frozen=True)
class ProbeConfig:
    """Settings shared by every endpoint probe."""

    samples: int = 5
    timeout: float = 5.0
    block_method: str = 'eth_getBlockByNumber'

    def validate(self) -> None:
        if self.samples < 1:
            raise ValueError('samples must be at least 1')
        if self.timeout <= 0:
            raise ValueError('timeout must be positive')


@dataclass(frozen=True)
class EndpointReport:
    """One endpoint's latency and latest-block freshness result."""

    url: str
    latency_ms: float | None
    block_number: int | None
    block_age_seconds: float | None
    samples: int
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def read_endpoints(path: Path) -> list[str]:
    """Read one endpoint URL per non-empty line, ignoring comments."""
    urls: list[str] = []
    for raw_line in path.read_text(encoding='utf-8').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#'):
            continue
        urls.append(line)
    return urls


def http_transport(url: str, payload: JsonObject, timeout: float) -> JsonObject:
    """Send one JSON-RPC request over HTTP and return the parsed object."""
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode('utf-8'),
        headers={'Content-Type': 'application/json'},
        method='POST',
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode('utf-8')
    except urllib.error.URLError as exc:
        raise RuntimeError(f'request failed: {exc.reason}') from exc
    parsed = json.loads(body)
    if not isinstance(parsed, dict):
        raise ValueError('JSON-RPC response was not an object')
    return parsed


def _rpc_result(response: JsonObject) -> object:
    if response.get('error') is not None:
        raise ValueError('RPC error: ' + str(response['error']))
    if 'result' not in response:
        raise ValueError('RPC response missing result')
    return response['result']


def _hex_to_int(value: object, label: str) -> int:
    if not isinstance(value, str) or not value.startswith('0x'):
        raise ValueError(f'{label} was not a hex string')
    try:
        return int(value, 16)
    except ValueError as exc:
        raise ValueError(f'{label} was not valid hex') from exc


def _block_timestamp(block: object) -> int:
    if not isinstance(block, dict):
        raise ValueError('block result was not an object')
    return _hex_to_int(block.get('timestamp'), 'block timestamp')


def probe_endpoint(
    url: str,
    config: ProbeConfig,
    transport: Transport = http_transport,
) -> EndpointReport:
    """Sample one endpoint and return latency plus latest block age."""
    config.validate()
    latencies: list[float] = []
    latest_block: int | None = None
    block_age: float | None = None
    try:
        for sample in range(config.samples):
            payload: JsonObject = {
                'jsonrpc': '2.0',
                'id': sample + 1,
                'method': 'eth_blockNumber',
                'params': [],
            }
            started = time.perf_counter()
            response = transport(url, payload, config.timeout)
            latencies.append((time.perf_counter() - started) * 1000.0)
            block_number = _hex_to_int(_rpc_result(response), 'block number')
            if latest_block is None or block_number > latest_block:
                latest_block = block_number

        if latest_block is None:
            raise ValueError('no samples completed')

        block_payload: JsonObject = {
            'jsonrpc': '2.0',
            'id': config.samples + 1,
            'method': config.block_method,
            'params': [hex(latest_block), False],
        }
        block_response = transport(url, block_payload, config.timeout)
        timestamp = _block_timestamp(_rpc_result(block_response))
        block_age = max(0.0, time.time() - timestamp)
    except (RuntimeError, ValueError, OSError) as exc:
        return EndpointReport(
            url=url,
            latency_ms=median(latencies) if latencies else None,
            block_number=latest_block,
            block_age_seconds=block_age,
            samples=len(latencies),
            error=str(exc),
        )

    return EndpointReport(
        url=url,
        latency_ms=median(latencies),
        block_number=latest_block,
        block_age_seconds=block_age,
        samples=len(latencies),
    )


def probe_endpoints(
    urls: Sequence[str],
    config: ProbeConfig,
    transport: Transport = http_transport,
) -> list[EndpointReport]:
    """Probe every endpoint in order."""
    return [probe_endpoint(url, config, transport) for url in urls]

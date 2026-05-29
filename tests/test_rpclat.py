import io
import time
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory

from rpclat.cli import format_reports, main
from rpclat.probe import EndpointReport, ProbeConfig, probe_endpoint, probe_endpoints, read_endpoints


def fake_transport(url, payload, timeout):
    if payload['method'] == 'eth_blockNumber':
        block = 0x11 if 'slow' in url else 0x10
        return {'jsonrpc': '2.0', 'id': payload['id'], 'result': hex(block)}
    timestamp = int(time.time()) - 12
    return {
        'jsonrpc': '2.0',
        'id': payload['id'],
        'result': {'number': '0x10', 'timestamp': hex(timestamp)},
    }


class ProbeTests(unittest.TestCase):
    def test_probe_endpoint_reports_latest_block_and_age(self):
        report = probe_endpoint('http://node.test', ProbeConfig(samples=3), fake_transport)
        self.assertTrue(report.ok)
        self.assertEqual(report.block_number, 16)
        self.assertEqual(report.samples, 3)
        self.assertIsNotNone(report.latency_ms)
        self.assertGreaterEqual(report.block_age_seconds or 0, 0)

    def test_rpc_error_is_reported(self):
        def broken_transport(url, payload, timeout):
            return {'jsonrpc': '2.0', 'id': payload['id'], 'error': {'message': 'nope'}}

        report = probe_endpoint('http://node.test', ProbeConfig(samples=1), broken_transport)
        self.assertFalse(report.ok)
        self.assertIn('nope', report.error or '')

    def test_probe_endpoints_keeps_input_order(self):
        reports = probe_endpoints(
            ['http://one.test', 'http://two.test'],
            ProbeConfig(samples=1),
            fake_transport,
        )
        self.assertEqual([report.url for report in reports], ['http://one.test', 'http://two.test'])

    def test_read_endpoints_skips_blanks_and_comments(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'endpoints.txt'
            path.write_text('\n# comment\nhttp://one.test\nhttp://two.test\n', encoding='utf-8')
            self.assertEqual(read_endpoints(path), ['http://one.test', 'http://two.test'])


class CliTests(unittest.TestCase):
    def test_format_reports_includes_error_status(self):
        reports = [
            EndpointReport('http://one.test', 12.3, 16, 4.5, 2),
            EndpointReport('http://two.test', None, None, None, 0, 'timeout'),
        ]
        text = format_reports(reports)
        self.assertIn('12.3', text)
        self.assertIn('error: timeout', text)

    def test_main_rejects_zero_samples(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'endpoints.txt'
            path.write_text('http://one.test\n', encoding='utf-8')
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                code = main([str(path), '--samples', '0'])
            self.assertEqual(code, 2)
            self.assertIn('samples', stderr.getvalue())

    def test_main_rejects_empty_endpoint_file(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'endpoints.txt'
            path.write_text('\n# nothing\n', encoding='utf-8')
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                code = main([str(path)])
            self.assertEqual(code, 2)
            self.assertIn('no endpoints', stderr.getvalue())

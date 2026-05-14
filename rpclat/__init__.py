'''JSON-RPC latency and block freshness probe.'''

from .probe import EndpointReport, ProbeConfig, probe_endpoints

__all__ = ['EndpointReport', 'ProbeConfig', 'probe_endpoints']

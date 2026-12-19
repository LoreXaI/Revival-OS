"""Only software demand is enabled. No inferred CESA offload."""
from dataclasses import dataclass


@dataclass(frozen=True)
class CesaSample:
    request: int
    payload_bytes: int
    queued_ns: int
    hardware_ns: int
    completion_ns: int
    irq: int
    prepare_cpu_ns: int
    fallback_cpu_ns: int


def software_ns(size, median_ns):
    # Sensitivity anchored to observed 8 MiB responses, not a fit to small messages.
    return (size * median_ns + (1 << 22)) // (1 << 23)

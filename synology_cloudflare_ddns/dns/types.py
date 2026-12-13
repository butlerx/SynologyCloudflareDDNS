"""Types shared by the DNS helpers."""

from typing import Literal

RecordType = Literal["A", "AAAA"]
"""The record types this tool manages: A for IPv4 and AAAA for IPv6."""

"""End-to-end tests of update_records against an in-memory Cloudflare API."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypedDict, Unpack

import pytest

import synology_cloudflare_ddns.__main__ as cli

Rows = list[dict]
"""Records or zones as plain dicts; named because the fakes define a list() method."""
Calls = list[tuple]
"""Logged write calls, for assertions."""


class RecordFilter(TypedDict):
    """The filters update_records passes to dns.records.list."""

    name: dict[str, str]
    type: str
    match: str


class FakeModel(dict):
    """A dict that answers to_dict(), like the SDK's response models."""

    def to_dict(self) -> dict:
        """Return a plain copy."""
        return dict(self)


class FakeRecords:
    """dns.records endpoint backed by a list; records writes for assertions."""

    def __init__(self, records: Rows) -> None:
        """Store the records and empty write logs."""
        self.records = records
        self.puts: Calls = []
        self.posts: Calls = []

    def list(self, *, zone_id: str, **params: Unpack[RecordFilter]) -> Rows:
        """Return records in the zone matching the exact name and type."""
        assert params["match"] == "all"
        return [
            FakeModel(r)
            for r in self.records
            if r["zone_id"] == zone_id
            and r["name"] == params["name"]["exact"]
            and r["type"] == params["type"]
        ]

    def update(self, *, dns_record_id: str, zone_id: str, **data: object) -> None:
        """Record an update call."""
        self.puts.append((zone_id, dns_record_id, data))

    def create(self, *, zone_id: str, ttl: int, **data: object) -> None:
        """Record a create call."""
        assert ttl == 1
        self.posts.append((zone_id, data))


class FakeDns:
    """The dns namespace of the client."""

    def __init__(self, records: Rows) -> None:
        """Build the records endpoint."""
        self.records = FakeRecords(records)


class FakeZones:
    """Zones endpoint that matches on exact name."""

    def __init__(self, zones: Rows) -> None:
        """Store the zones."""
        self.zones = zones

    def list(self, *, name: str) -> Rows:
        """Return zones with the requested name."""
        return [FakeModel(z) for z in self.zones if z["name"] == name]


class FakeCloudflare:
    """Just enough of the Cloudflare client for update_records."""

    def __init__(self, zones: list, records: list) -> None:
        """Build the fake client."""
        self.zones = FakeZones(zones)
        self.dns = FakeDns(records)


ZONE = {"id": "z1", "name": "example.com"}


def record(name: str, content: str, *, rid: str = "r1", proxied: bool = False, rtype: str = "A") -> dict:
    return {
        "id": rid,
        "zone_id": "z1",
        "name": name,
        "type": rtype,
        "content": content,
        "proxied": proxied,
        "ttl": 300,
    }


FakeInstaller = Callable[[list], FakeCloudflare]


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeInstaller:
    """Patch the CloudFlare client so update_records uses the given records."""
    holder: dict = {}

    def install(records: list) -> FakeCloudflare:
        """Install a fake account holding records."""
        holder["cf"] = FakeCloudflare([ZONE], records)
        return holder["cf"]

    monkeypatch.setattr(cli, "Cloudflare", lambda api_token: holder["cf"])  # noqa: ARG005
    return install


def test_updates_only_the_named_record(fake: FakeInstaller) -> None:
    cf = fake([record("nas.example.com", "1.1.1.1"), record("www.example.com", "9.9.9.9", rid="r2")])
    assert cli.update_records("key", "nas.example.com", "2.2.2.2") == 0
    assert [(rid, data["name"], data["content"]) for _, rid, data in cf.dns.records.puts] == [
        ("r1", "nas.example.com", "2.2.2.2")
    ]


def test_keeps_proxied_and_ttl(fake: FakeInstaller) -> None:
    cf = fake([record("nas.example.com", "1.1.1.1", proxied=False)])
    cli.update_records("key", "nas.example.com", "2.2.2.2")
    (_, _, data) = cf.dns.records.puts[0]
    assert data["proxied"] is False
    assert data["ttl"] == 300


def test_unchanged_address_makes_no_calls(fake: FakeInstaller) -> None:
    cf = fake([record("nas.example.com", "1.1.1.1")])
    assert cli.update_records("key", "nas.example.com", "1.1.1.1") == 0
    assert cf.dns.records.puts == []
    assert cf.dns.records.posts == []


def test_creates_missing_record_for_hostname_not_apex(fake: FakeInstaller) -> None:
    cf = fake([])
    assert cli.update_records("key", "a.b.example.com", "2.2.2.2") == 0
    assert cf.dns.records.posts == [("z1", {"name": "a.b.example.com", "type": "A", "content": "2.2.2.2"})]


def test_ipv6_uses_aaaa(fake: FakeInstaller) -> None:
    cf = fake([])
    cli.update_records("key", "nas.example.com", "2001:db8::1")
    assert cf.dns.records.posts[0][1]["type"] == "AAAA"


def test_unknown_zone_fails(fake: FakeInstaller) -> None:
    fake([])
    assert cli.update_records("key", "nas.example.org", "2.2.2.2") == 2

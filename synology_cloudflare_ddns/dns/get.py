"""Look up DNS records."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from cloudflare import APIError

from synology_cloudflare_ddns.utils.logger import get_logger

if TYPE_CHECKING:
    from cloudflare import Cloudflare

    from .types import RecordType

logger = get_logger("dns.get")


def get_dns_records(
    cf: Cloudflare, zone_id: str, dns_name: str, ip_address_type: RecordType
) -> list[dict[str, Any]] | None:
    """Fetch the records of one type for one hostname, or None if the API call failed."""
    try:
        records = cf.dns.records.list(
            zone_id=zone_id, name={"exact": dns_name}, type=ip_address_type, match="all"
        )
        return [r.to_dict() for r in records]
    except APIError as err:
        # TRY400: API failures are expected here, so log the error without a traceback.
        logger.error(  # noqa: TRY400
            "api call failed",
            extra={
                "err": err,
                "method": "dns.records.list",
                "dns_name": dns_name,
                "ip_address_type": ip_address_type,
                "zone_id": zone_id,
            },
        )
        return None

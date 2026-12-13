"""Create DNS records."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cloudflare import APIError

from synology_cloudflare_ddns.utils.logger import get_logger

if TYPE_CHECKING:
    from cloudflare import Cloudflare

    from .types import RecordType

logger = get_logger("dns.add")


def add_record(
    cf: Cloudflare, zone_id: str, dns_name: str, ip_address_type: RecordType, ip_address: str
) -> bool:
    """No existing dns record to update, so create one. Returns True on success."""
    log_fields = {"dns_name": dns_name, "type": ip_address_type, "content": ip_address}
    try:
        # ttl=1 is Cloudflare's "automatic", the API default the v2 client relied on.
        cf.dns.records.create(zone_id=zone_id, name=dns_name, type=ip_address_type, content=ip_address, ttl=1)
    except APIError as err:
        # TRY400: API failures are expected here, so log the error without a traceback.
        logger.error(  # noqa: TRY400
            "failed to create dns entry",
            extra={**log_fields, "method": "dns.records.create", "err": err},
        )
        return False
    logger.info("DNS record added", extra=log_fields)
    return True

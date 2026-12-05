import json
import logging
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.core.config import settings

logger = logging.getLogger(__name__)


def _send_template(recipient: str, template_name: str, parameters: list[str]) -> None:
    """Send an approved WhatsApp template through Meta Cloud API."""
    url = (
        f"https://graph.facebook.com/{settings.WHATSAPP_GRAPH_API_VERSION}/"
        f"{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    )
    payload = {
        "messaging_product": "whatsapp",
        "to": recipient,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": settings.WHATSAPP_TEMPLATE_LANGUAGE},
            "components": [{
                "type": "body",
                "parameters": [{"type": "text", "text": value} for value in parameters],
            }],
        },
    }
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=12) as response:
            if response.status >= 300:
                logger.warning("WhatsApp API rejected an order notification (HTTP %s)", response.status)
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        # Order checkout has already committed; a messaging outage must not
        # turn a successful order into an apparent checkout failure.
        status = getattr(error, "code", "network error")
        logger.warning("WhatsApp order notification was not sent (%s)", status)


def _number(value: str) -> str:
    digits = "".join(character for character in value if character.isdigit())
    # The bakery currently collects Indian mobile numbers in local 10-digit form.
    return f"91{digits}" if len(digits) == 10 else digits


def notify_order_placed(
    *, reference: str, customer_name: str, customer_phone: str,
    address: dict, items: list, total: Decimal, customer_opted_in: bool,
) -> None:
    """Best-effort admin and customer notifications; credentials are backend-only."""
    common_ready = bool(settings.WHATSAPP_ACCESS_TOKEN and settings.WHATSAPP_PHONE_NUMBER_ID)
    if not common_ready:
        return

    if settings.WHATSAPP_ADMIN_NUMBER and settings.WHATSAPP_ADMIN_TEMPLATE:
        item_summary = "; ".join(
            f"{item['quantity']} x {item['product_name']} ({item['weight_grams']} g)"
            for item in items
        )
        delivery = ", ".join(
            part for part in (
                address.get("recipient_name"),
                address.get("phone"),
                address.get("address_line1"),
                address.get("address_line2"),
                address.get("city"),
                address.get("postal_code"),
            ) if part
        )
        admin_details = (
            f"Order: {reference}\nCustomer: {customer_name} ({customer_phone})\n"
            f"Items: {item_summary}\nTotal: ₹{total}\nDelivery: {delivery}"
        )
        _send_template(
            _number(settings.WHATSAPP_ADMIN_NUMBER),
            settings.WHATSAPP_ADMIN_TEMPLATE,
            [admin_details],
        )

    if customer_opted_in and customer_phone and settings.WHATSAPP_CUSTOMER_TEMPLATE:
        _send_template(
            _number(customer_phone),
            settings.WHATSAPP_CUSTOMER_TEMPLATE,
            [reference, f"₹{total}"],
        )

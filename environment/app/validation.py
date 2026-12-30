"""Input shape checks shared by the HTTP surface and the batch loaders.

These helpers only judge the shape of a value. Whether a sku exists or a
coupon is still redeemable is decided by the checkout flow itself.
"""
import re

IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
MAX_QTY_PER_ORDER = 10000
MAX_AMOUNT_CENTS = 10 ** 12


class ValidationError(ValueError):
    def __init__(self, field, reason):
        super().__init__("%s: %s" % (field, reason))
        self.field = field
        self.reason = reason


def check_identifier(value, field):
    if not isinstance(value, str) or not IDENTIFIER_PATTERN.match(value):
        raise ValidationError(field, "identifier has an unsupported shape")
    return value


def check_quantity(value, field="qty"):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(field, "quantity must be an integer")
    if value < 1 or value > MAX_QTY_PER_ORDER:
        raise ValidationError(field, "quantity is outside the accepted range")
    return value


def check_amount(value, field="amount_cents"):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(field, "amount must be integer cents")
    if value < 0 or value > MAX_AMOUNT_CENTS:
        raise ValidationError(field, "amount is outside the accepted range")
    return value


def normalise_coupon_id(value):
    if value is None:
        return None
    trimmed = str(value).strip()
    return trimmed or None


def validate_checkout_payload(payload):
    cleaned = {
        "order_id": check_identifier(payload.get("order_id"), "order_id"),
        "sku_id": check_identifier(payload.get("sku_id"), "sku_id"),
        "account_id": check_identifier(payload.get("account_id"), "account_id"),
        "qty": check_quantity(payload.get("qty")),
        "coupon_id": normalise_coupon_id(payload.get("coupon_id")),
    }
    if cleaned["coupon_id"] is not None:
        check_identifier(cleaned["coupon_id"], "coupon_id")
    return cleaned


def validate_webhook_payload(payload):
    return {
        "provider_tx_id": check_identifier(
            payload.get("provider_tx_id"), "provider_tx_id"),
        "order_id": check_identifier(payload.get("order_id"), "order_id"),
        "amount_cents": check_amount(payload.get("amount_cents")),
    }


def collect_errors(payload, validator):
    try:
        return validator(payload), []
    except ValidationError as exc:
        return None, [{"field": exc.field, "reason": exc.reason}]


def is_identifier(value):
    return isinstance(value, str) and bool(IDENTIFIER_PATTERN.match(value))


def describe_limits():
    return {
        "max_qty_per_order": MAX_QTY_PER_ORDER,
        "max_amount_cents": MAX_AMOUNT_CENTS,
        "identifier_max_length": 64,
    }

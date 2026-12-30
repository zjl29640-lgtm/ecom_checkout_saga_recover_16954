"""Cent-denominated arithmetic for catalogue pricing and order totals.

All amounts in the checkout hub are integer cents. Keeping the rounding
rules in one place means the API surface, the reporting jobs and the
reconciliation checks agree on what a basket costs.
"""


def compute_total(unit_price_cents, qty, discount_cents=0):
    gross = unit_price_cents * qty
    net = gross - discount_cents
    return net if net > 0 else 0


def apply_percent_discount(amount_cents, percent):
    if percent <= 0:
        return amount_cents
    if percent >= 100:
        return 0
    reduction = (amount_cents * percent + 50) // 100
    return amount_cents - reduction


def tax_component(amount_cents, rate_basis_points):
    if amount_cents <= 0 or rate_basis_points <= 0:
        return 0
    return (amount_cents * rate_basis_points + 5000) // 10000


def split_evenly(amount_cents, parts):
    if parts <= 0:
        raise ValueError("parts must be positive")
    base, remainder = divmod(amount_cents, parts)
    shares = [base] * parts
    for index in range(remainder):
        shares[index] += 1
    return shares


def allocate_discount(line_totals, discount_cents):
    total = sum(line_totals)
    if total <= 0 or discount_cents <= 0:
        return [0 for _ in line_totals]
    capped = min(discount_cents, total)
    shares = []
    assigned = 0
    for position, line in enumerate(line_totals):
        if position == len(line_totals) - 1:
            share = capped - assigned
        else:
            share = capped * line // total
            assigned += share
        shares.append(share)
    return shares


def format_cents(amount_cents, currency="USD"):
    sign = "-" if amount_cents < 0 else ""
    magnitude = abs(amount_cents)
    return "%s%s %d.%02d" % (sign, currency, magnitude // 100, magnitude % 100)


def parse_cents(text):
    cleaned = text.strip().replace(",", "")
    negative = cleaned.startswith("-")
    if negative:
        cleaned = cleaned[1:]
    if "." in cleaned:
        whole, fraction = cleaned.split(".", 1)
        fraction = (fraction + "00")[:2]
    else:
        whole, fraction = cleaned, "00"
    if not whole.isdigit() or not fraction.isdigit():
        raise ValueError("not a monetary amount: %r" % text)
    value = int(whole) * 100 + int(fraction)
    return -value if negative else value


def clamp_discount(discount_cents, gross_cents, cap_cents=None):
    value = max(0, discount_cents)
    value = min(value, max(0, gross_cents))
    if cap_cents is not None:
        value = min(value, max(0, cap_cents))
    return value


def weighted_average_price(pairs):
    quantity = sum(qty for _price, qty in pairs)
    if quantity == 0:
        return 0
    weighted = sum(price * qty for price, qty in pairs)
    return (weighted + quantity // 2) // quantity


def basket_summary(lines):
    gross = sum(price * qty for price, qty, _disc in lines)
    discount = sum(disc for _price, _qty, disc in lines)
    return {
        "gross_cents": gross,
        "discount_cents": discount,
        "net_cents": compute_total(1, gross, discount),
        "line_count": len(lines),
        "unit_count": sum(qty for _price, qty, _disc in lines),
    }

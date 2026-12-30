"""Catalogue read models built over the store sku rows.

The flash-sale landing page and the operator console both read through
these projections so price bands and availability labels stay consistent
between the two surfaces.
"""

PRICE_BANDS = (
    ("budget", 0, 999),
    ("standard", 1000, 4999),
    ("premium", 5000, 19999),
    ("flagship", 20000, None),
)


def price_band(price_cents):
    for name, low, high in PRICE_BANDS:
        if price_cents >= low and (high is None or price_cents <= high):
            return name
    return "budget"


def availability_label(available, initial):
    if available <= 0:
        return "sold_out"
    if initial > 0 and available * 10 <= initial:
        return "low_stock"
    if initial > 0 and available * 2 <= initial:
        return "selling_fast"
    return "in_stock"


def sku_view(sku_id, row):
    available, initial, price = row
    return {
        "sku_id": sku_id,
        "available": available,
        "initial": initial,
        "price_cents": price,
        "band": price_band(price),
        "availability": availability_label(available, initial),
        "sold": max(0, initial - available),
    }


def list_skus(store, band=None, only_available=False, limit=None):
    views = []
    for sku_id in sorted(store.skus):
        view = sku_view(sku_id, store.skus[sku_id])
        if band is not None and view["band"] != band:
            continue
        if only_available and view["available"] <= 0:
            continue
        views.append(view)
        if limit is not None and len(views) >= limit:
            break
    return views


def search_skus(store, fragment):
    needle = fragment.lower()
    return [view for view in list_skus(store)
            if needle in view["sku_id"].lower()]


def band_counts(store):
    counts = {name: 0 for name, _low, _high in PRICE_BANDS}
    for row in store.skus.values():
        counts[price_band(row[2])] += 1
    return counts


def sell_through(store):
    initial = sum(row[1] for row in store.skus.values())
    available = sum(row[0] for row in store.skus.values())
    if initial == 0:
        return {"initial": 0, "available": 0, "sold": 0, "rate": 0.0}
    sold = initial - available
    return {
        "initial": initial,
        "available": available,
        "sold": sold,
        "rate": round(sold / initial, 6),
    }


def cheapest_available(store, count=5):
    views = [v for v in list_skus(store) if v["available"] > 0]
    views.sort(key=lambda v: (v["price_cents"], v["sku_id"]))
    return views[:count]


def scarcest(store, count=5):
    views = list_skus(store)
    views.sort(key=lambda v: (v["available"], v["sku_id"]))
    return views[:count]


def catalogue_value_cents(store):
    return sum(row[0] * row[2] for row in store.skus.values())

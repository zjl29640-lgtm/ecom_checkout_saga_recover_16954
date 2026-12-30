"""Cursor pagination for the operator console list endpoints.

Cursors encode the last identifier of the previous page so pages stay
stable while new orders arrive during a sale event.
"""
import base64
import json


def encode_cursor(last_key):
    raw = json.dumps({"after": last_key}, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(cursor):
    if not cursor:
        return None
    padded = cursor + "=" * (-len(cursor) % 4)
    raw = base64.urlsafe_b64decode(padded.encode("ascii"))
    return json.loads(raw.decode("utf-8")).get("after")


def paginate(items, key, page_size=25, cursor=None):
    if page_size < 1:
        raise ValueError("page_size must be positive")
    ordered = sorted(items, key=key)
    after = decode_cursor(cursor)
    if after is not None:
        ordered = [item for item in ordered if key(item) > after]
    page = ordered[:page_size]
    next_cursor = None
    if len(ordered) > page_size and page:
        next_cursor = encode_cursor(key(page[-1]))
    return {"items": page, "next_cursor": next_cursor,
            "page_size": page_size, "returned": len(page)}


def page_count(total, page_size):
    if page_size < 1:
        raise ValueError("page_size must be positive")
    return (total + page_size - 1) // page_size


def offset_page(items, offset=0, limit=25):
    if offset < 0 or limit < 1:
        raise ValueError("offset and limit are out of range")
    window = items[offset:offset + limit]
    return {
        "items": window,
        "offset": offset,
        "limit": limit,
        "total": len(items),
        "has_more": offset + limit < len(items),
    }

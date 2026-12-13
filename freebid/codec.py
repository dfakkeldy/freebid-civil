"""Deterministic JSON with exact decimal text at the record boundary."""

import hashlib
import json
from decimal import Decimal


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def nonblank(value):
    require(isinstance(value, str) and value.strip(), "missing_text")
    return value


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate_key")
        result[key] = value
    return result


def _invalid_number(_):
    raise ValueError("float")


def decode(raw, *, legacy=False):
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    return json.loads(raw, object_pairs_hook=_pairs, parse_constant=_invalid_number,
                      parse_float=Decimal if legacy else _invalid_number)


def _validate(value):
    if isinstance(value, dict):
        for key, child in value.items():
            require(type(key) is str, "non_string_key")
            _validate(child)
    elif isinstance(value, list):
        for child in value:
            _validate(child)
    elif type(value) not in (str, int, bool, type(None)):
        raise ValueError("float" if isinstance(value, float) else "unsupported_type")


def canonical(value):
    _validate(value)
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def digest(value):
    return hashlib.sha256(value if isinstance(value, bytes) else canonical(value)).hexdigest()

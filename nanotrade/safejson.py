"""Strict JSON decoding for bounded untrusted input at CLI trust boundaries."""
import json
import math


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _nonstandard_number(_):
    raise ValueError("non-finite JSON number")


def _float(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("non-finite JSON number")
    return result


def _int(value):
    if len(value) > 128:
        raise ValueError("JSON integer exceeds bounds")
    return int(value)


def loads(data):
    """Reject ambiguous keys, nonfinite numbers and excessive decoder nesting.

    Callers must enforce a byte limit before handing over untrusted input.
    This is a structural check, not proof of provenance.
    """
    if isinstance(data, (bytes, bytearray)):
        data = data.decode("utf-8-sig")
    depth = 0
    quoted = escaped = False
    for character in data:
        if quoted:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                quoted = False
        elif character == '"':
            quoted = True
        elif character in "[{":
            depth += 1
            if depth > 64:
                raise ValueError("JSON is nested too deeply")
        elif character in "]}":
            depth -= 1
    try:
        return json.loads(data, object_pairs_hook=_unique_pairs,
                          parse_constant=_nonstandard_number,
                          parse_float=_float, parse_int=_int)
    except RecursionError as exc:
        raise ValueError("JSON is nested too deeply") from exc

import hashlib
import json
import math
import re
from datetime import datetime, timezone

from shapely.geometry import shape


class SceneError(ValueError):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?(Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value
    ):
        raise SceneError("expected an offset-aware instant with up to six fractional digits")
    try:
        return datetime.fromisoformat(value).astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    except (ValueError, OverflowError) as error:
        raise SceneError("invalid instant") from error


def interval(value):
    if not isinstance(value, str) or value.count("/") != 1:
        raise SceneError("expected a closed pair of instants separated by /")
    start, end = map(timestamp, value.split("/"))
    if start >= end:
        raise SceneError("interval start must precede its end")
    return start, end


def number(value, minimum, maximum):
    return type(value) in (int, float) and minimum <= value <= maximum and math.isfinite(value)


def polygon(value):
    if not isinstance(value, dict) or value.get("type") not in ("Polygon", "MultiPolygon"):
        raise SceneError("expected GeoJSON Polygon or MultiPolygon")
    data = value.get("coordinates")
    parts = [data] if value["type"] == "Polygon" else data
    if not isinstance(parts, (list, tuple)) or not parts:
        raise SceneError("expected nonempty polygon coordinates")
    count = 0
    for part in parts:
        if not isinstance(part, (list, tuple)) or not part:
            raise SceneError("expected nonempty polygon rings")
        for ring in part:
            if not isinstance(ring, (list, tuple)) or len(ring) < 4:
                raise SceneError("expected rings with at least four vertices")
            count += len(ring)
            if count > 4096:
                raise SceneError("polygon exceeds 4096 coordinates")
            for coordinate in ring:
                if (not isinstance(coordinate, (list, tuple)) or len(coordinate) != 2
                        or not number(coordinate[0], -180, 180) or not number(coordinate[1], -90, 90)):
                    raise SceneError("expected finite two-dimensional longitude and latitude")
            if list(ring[0]) != list(ring[-1]):
                raise SceneError("polygon rings must close explicitly")
    geom = shape({"type": value["type"], "coordinates": data})
    if geom.is_empty or not geom.is_valid or geom.bounds[2] - geom.bounds[0] >= 180:
        raise SceneError("invalid polygon or unsupported antimeridian span")
    return geom


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,149}", value):
        raise SceneError("invalid collection or item identifier")
    return value


def digest_string(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise SceneError("invalid hash")
    return value

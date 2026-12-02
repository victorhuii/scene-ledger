from itertools import pairwise


def cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def on_segment(point, a, b):
    return (min(a[0], b[0]) <= point[0] <= max(a[0], b[0])
            and min(a[1], b[1]) <= point[1] <= max(a[1], b[1]) and cross(a, b, point) == 0)


def segment_intersects(a, b, c, d):
    ab_c, ab_d, cd_a, cd_b = cross(a, b, c), cross(a, b, d), cross(c, d, a), cross(c, d, b)
    if ab_c * ab_d < 0 and cd_a * cd_b < 0:
        return True
    return on_segment(c, a, b) or on_segment(d, a, b) or on_segment(a, c, d) or on_segment(b, c, d)


def contains(point, ring):
    x, y = point
    inside = False
    for a, b in pairwise(ring):
        if on_segment(point, a, b):
            return True
        if (a[1] > y) != (b[1] > y) and x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            inside = not inside
    return inside


def intersects_rectangle(geometry, bounds):
    west, south, east, north = bounds
    corners = [(west, south), (west, north), (east, north), (east, south), (west, south)]
    rectangle_edges = list(pairwise(corners))
    parts = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    for rings in parts:
        for ring in rings:
            if any(west <= x <= east and south <= y <= north for x, y in ring):
                return True
            if any(segment_intersects(a, b, c, d) for a, b in pairwise(ring) for c, d in rectangle_edges):
                return True
        if contains(corners[0], rings[0]) and not any(contains(corners[0], hole) for hole in rings[1:]):
            return True
    return False

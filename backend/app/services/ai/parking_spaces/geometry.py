"""Normalized image-space geometry. Coordinates use the original frame dimensions."""
from math import isfinite

Point = tuple[float, float]
Polygon = tuple[Point, ...]
Box = tuple[float, float, float, float]


def signed_area(poly) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1])) / 2


def area(poly) -> float:
    return abs(signed_area(poly)) if len(poly) >= 3 else 0.0


def cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _intersects(a, b, c, d):
    return cross(a, b, c) * cross(a, b, d) < 0 and cross(c, d, a) * cross(c, d, b) < 0


def validate_polygon(points) -> Polygon:
    poly = tuple((float(x), float(y)) for x, y in points)
    if len(poly) > 1 and poly[0] == poly[-1]:
        poly = poly[:-1]
    # Clipping can repeat a boundary vertex. Drop adjacent duplicates and
    # collinear middle vertices before intersection tests and triangulation.
    cleaned = []
    for point in poly:
        if not cleaned or point != cleaned[-1]:
            cleaned.append(point)
    if len(cleaned) > 1 and cleaned[0] == cleaned[-1]:
        cleaned.pop()
    changed = True
    while changed and len(cleaned) > 3:
        changed = False
        for i in range(len(cleaned)):
            a, b, c = cleaned[i - 1], cleaned[i], cleaned[(i + 1) % len(cleaned)]
            if abs(cross(a, b, c)) < 1e-12 and (b[0] - a[0]) * (b[0] - c[0]) + (b[1] - a[1]) * (b[1] - c[1]) <= 0:
                cleaned.pop(i)
                changed = True
                break
    poly = tuple(cleaned)
    if len(poly) < 3 or len(set(poly)) != len(poly):
        raise ValueError("Polygon requires at least three distinct vertices")
    if any(not isfinite(v) or not 0 <= v <= 1 for p in poly for v in p):
        raise ValueError("Polygon coordinates must be finite and normalized")
    if area(poly) < 1e-6:
        raise ValueError("Polygon area is too small")
    n = len(poly)
    for i in range(n):
        for j in range(i + 1, n):
            if j in (i, (i + 1) % n) or i == (j + 1) % n:
                continue
            if _intersects(poly[i], poly[(i + 1) % n], poly[j], poly[(j + 1) % n]):
                raise ValueError("Polygon edges must not cross")
    return poly


def bounding_box(poly: Polygon) -> Box:
    return min(p[0] for p in poly), min(p[1] for p in poly), max(p[0] for p in poly), max(p[1] for p in poly)


def box_polygon(box: Box) -> Polygon:
    x1, y1, x2, y2 = box
    return ((x1, y1), (x2, y1), (x2, y2), (x1, y2))


def clip(subject, convex_clip):
    """Clip a polygon against a convex boundary."""
    output = list(subject)
    boundary = list(convex_clip)
    if signed_area(boundary) < 0:
        boundary.reverse()
    for a, b in zip(boundary, boundary[1:] + boundary[:1]):
        incoming, output = output, []
        if not incoming:
            break
        prev = incoming[-1]
        for cur in incoming:
            cp, cc = cross(a, b, prev), cross(a, b, cur)
            if (cc >= 0) != (cp >= 0):
                t = cp / (cp - cc)
                output.append((prev[0] + t * (cur[0] - prev[0]), prev[1] + t * (cur[1] - prev[1])))
            if cc >= 0:
                output.append(cur)
            prev = cur
    return output


def _triangles(poly):
    points = list(poly)
    if signed_area(points) < 0:
        points.reverse()
    while len(points) > 3:
        for i in range(len(points)):
            a, b, c = points[i - 1], points[i], points[(i + 1) % len(points)]
            if cross(a, b, c) <= 1e-12:
                continue
            others = [p for j, p in enumerate(points) if j not in ((i - 1) % len(points), i, (i + 1) % len(points))]
            if any(cross(a, b, p) >= 0 and cross(b, c, p) >= 0 and cross(c, a, p) >= 0 for p in others):
                continue
            yield (a, b, c)
            points.pop(i)
            break
        else:
            raise ValueError("Polygon cannot be triangulated")
    if len(points) == 3:
        yield tuple(points)


def _convex(poly):
    turns = [cross(poly[i - 1], poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))]
    return all(v >= -1e-12 for v in turns) or all(v <= 1e-12 for v in turns)


def simplify_polygon(poly, tolerance=0.0015):
    """Reduce dense mask contours before geometric matching."""
    def rdp(points, epsilon):
        if len(points) <= 2:
            return points
        a, b = points[0], points[-1]
        length = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
        def distance(p):
            t = max(0, min(1, ((p[0] - a[0]) * (b[0] - a[0]) +
                               (p[1] - a[1]) * (b[1] - a[1])) / length)) if length else 0
            return (p[0] - a[0] - t * (b[0] - a[0])) ** 2 + (p[1] - a[1] - t * (b[1] - a[1])) ** 2
        index = max(range(1, len(points) - 1), key=lambda i: distance(points[i]))
        if distance(points[index]) <= epsilon ** 2:
            return [a, b]
        return rdp(points[:index + 1], epsilon)[:-1] + rdp(points[index:], epsilon)
    points = list(poly)
    if len(points) <= 12:
        return points
    pivot = max(range(1, len(points)), key=lambda i: (points[i][0] - points[0][0]) ** 2 +
                                                   (points[i][1] - points[0][1]) ** 2)
    while True:
        reduced = rdp(points[:pivot + 1], tolerance)[:-1] + rdp(points[pivot:] + [points[0]], tolerance)[:-1]
        if len(reduced) <= 64 or tolerance >= 0.05:
            return reduced
        tolerance *= 2


def polygon_iou(a: Polygon, b: Polygon) -> float:
    ax, ay, ar, ab = bounding_box(a)
    bx, by, br, bb = bounding_box(b)
    if ar <= bx or br <= ax or ab <= by or bb <= ay:
        return 0.0
    intersection = area(clip(a, b)) if _convex(b) else sum(area(clip(a, triangle)) for triangle in _triangles(b))
    union = area(a) + area(b) - intersection
    return max(0.0, min(1.0, intersection / union)) if union > 0 else 0.0


def box_coverage(poly: Polygon, box: Box) -> float:
    return area(clip(poly, box_polygon(box))) / area(poly) if area(poly) else 0.0

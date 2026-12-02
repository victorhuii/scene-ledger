import json
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from shapely.geometry import box

from .model import SceneError, canonical, identifier, interval, number, polygon, sha, timestamp

ORIGIN = "https://earth-search.aws.element84.com"
COLLECTION = "sentinel-2-l2a"
SEARCH = f"{ORIGIN}/v1/search"
MAX_PAGES = 50
MAX_PAGE_BYTES = 4 * 1024 * 1024
MAX_CAPTURE_BYTES = 32 * 1024 * 1024
MAX_ITEMS = 5000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SceneError("Earth Search redirect rejected")


@dataclass(frozen=True)
class Page:
    url: str
    content: bytes

    @property
    def digest(self):
        return sha(self.content)


def read_page(url):
    request = Request(url, headers={"User-Agent": "SceneLedger/0.1", "Accept": "application/geo+json, application/json"})
    with build_opener(NoRedirect()).open(request, timeout=15) as reply:
        return reply.read(MAX_PAGE_BYTES + 1)


def capture_request(bbox, date_range, page_size):
    if (len(bbox) != 4 or not all(number(x, -180, 180) for x in bbox)
            or not (-90 <= bbox[1] < bbox[3] <= 90)
            or not (0 < bbox[2] - bbox[0] < 180)):
        raise SceneError("expected west,south,east,north for one non-antimeridian box")
    if type(page_size) is not int or not 1 <= page_size <= 100:
        raise SceneError("page size must be between 1 and 100")
    start, end = interval(date_range)
    return {"collections": COLLECTION, "bbox": ",".join(map(str, bbox)),
            "datetime": f"{start}/{end}", "limit": str(page_size)}


def allowed(url, expected):
    parts = urlsplit(url)
    if (len(url) > 4096 or parts.scheme != "https" or parts.netloc != "earth-search.aws.element84.com"
            or parts.path != "/v1/search" or parts.fragment):
        raise SceneError("pagination endpoint is outside the Search allowlist")
    parameters = parse_qs(parts.query, keep_blank_values=True)
    if (any(parameters.get(key) != [value] for key, value in expected.items())
            or set(parameters) - (set(expected) | {"next"})
            or ("next" in parameters and (len(parameters["next"]) != 1 or not parameters["next"][0]))):
        raise SceneError("pagination link changed capture parameters")
    return canonical(parameters)


def observed_at():
    return timestamp(datetime.now(timezone.utc).isoformat())


def capture(bbox, date_range, page_size=20, fetch=read_page):
    request = capture_request(bbox, date_range, page_size)
    started = observed_at()
    url = SEARCH + "?" + urlencode(request)
    pages, visited = [], set()
    features, total_bytes, matched = {}, 0, None
    start, end = interval(request["datetime"])
    area = box(*bbox)
    while url:
        fingerprint = allowed(url, request)
        if fingerprint in visited:
            raise SceneError("Earth Search pagination loop")
        if len(pages) == MAX_PAGES:
            raise SceneError("page cap exceeded before end of capture")
        visited.add(fingerprint)
        content = fetch(url)
        total_bytes += len(content)
        if len(content) > MAX_PAGE_BYTES or total_bytes > MAX_CAPTURE_BYTES:
            raise SceneError("raw capture byte limit exceeded")
        page = Page(url, content)
        payload = json.loads(content)
        if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
            raise SceneError("expected an Earth Search FeatureCollection")
        if not isinstance(payload.get("features"), list) or not isinstance(payload.get("links"), list):
            raise SceneError("expected feature and link arrays")
        page_features = payload["features"]
        returned = payload.get("numberReturned", len(page_features))
        if isinstance(returned, bool) or returned != len(page_features) or len(page_features) > page_size:
            raise SceneError("returned scene count disagrees with the page")
        expected_count = payload.get("numberMatched")
        if expected_count is not None:
            if type(expected_count) is not int or expected_count < 0 or expected_count > MAX_ITEMS:
                raise SceneError("invalid reported scene count")
            if matched is not None and expected_count != matched:
                raise SceneError("reported scene count changed during capture")
            matched = expected_count
        page_digest = page.digest
        for offset, item in enumerate(page_features):
            row = project(item, page_digest, offset)
            key = (row["collection"], row["item_id"])
            if not (start <= row["acquired"] <= end and area.intersects(polygon(row["geometry"]))):
                raise SceneError("provider returned a scene outside the capture bounds")
            if key in features and features[key]["revision"] != row["revision"]:
                raise SceneError("conflicting duplicate scene during capture")
            features.setdefault(key, row)
        if len(features) > MAX_ITEMS:
            raise SceneError("scene cap exceeded")
        pages.append(page)
        if any(not isinstance(link, dict) for link in payload["links"]):
            raise SceneError("invalid STAC link")
        links = [link for link in payload["links"] if link.get("rel") == "next"]
        if (len(links) > 1 or links and (links[0].get("method", "GET") != "GET"
                                        or not isinstance(links[0].get("href"), str) or not page_features)):
            raise SceneError("expected a single GET pagination link with results")
        url = urljoin(url, links[0]["href"]) if links else None
    if matched is not None and matched != len(features):
        raise SceneError("observed scene count differs from reported total")
    manifest = {"version": 1, "kind": "earth-search-capture", "request": request, "started_at": started,
                "finished_at": observed_at(), "scenes": len(features), "bytes": total_bytes,
                "pages": [{"url": page.url, "sha256": page.digest, "bytes": len(page.content)} for page in pages]}
    return manifest, pages, list(features.values())


def project(item, page_digest, offset):
    if not isinstance(item, dict) or item.get("type") != "Feature" or item.get("collection") != COLLECTION:
        raise SceneError("expected Sentinel-2 L2A feature")
    item_id = identifier(item.get("id"))
    properties = item.get("properties")
    if not isinstance(properties, dict) or any(properties.get(key) is not None for key in ("start_datetime", "end_datetime")):
        raise SceneError("only instant scene datetimes are supported")
    acquired = timestamp(properties.get("datetime"))
    cloud = properties.get("eo:cloud_cover")
    if cloud is not None and not number(cloud, 0, 100):
        raise SceneError("invalid cloud cover")
    geom = polygon(item.get("geometry"))
    return {"collection": COLLECTION, "item_id": item_id, "acquired": acquired, "cloud": cloud,
            "geometry": item["geometry"], "bounds": geom.bounds, "revision": sha(canonical(item)),
            "page": page_digest, "offset": offset, "source": f"{ORIGIN}/v1/collections/{COLLECTION}/items/{item_id}"}

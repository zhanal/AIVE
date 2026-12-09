"""Bounded Commons search with provenance, license filtering and host-restricted downloads."""

import html
import re
from urllib.parse import urlparse

import httpx

from .story_audio import check_cancelled

HEADERS = {"User-Agent": "LocalVideoEditor/0.3 (https://github.com/bustler-asia/video_editor)"}
API = "https://commons.wikimedia.org/w/api.php"


def plain(value):
    return html.unescape(re.sub(r"<[^>]*>", "", str(value or ""))).strip()[:1500]


def image_query(topic, paragraph):
    # Place names are useful search anchors for biography essays. Other subjects
    # still work through the topic and can be refined with per-scene search prompts.
    anchors = ((r"toru[nń]", "Toruń old town"), (r"krak[oó]w|krakowsk", '"Courtyard of the Collegium Maius" Kraków'),
               (r"bolon|bologn", "Bologna university"), (r"frombork", "Frombork cathedral"),
               (r"revolutionibus|ksi[eę]ga|dzie[lł]o", '"De revolutionibus" 1543'),
               (r"heliocentr|s[lł]o[nń]c|planet", "Copernican heliocentric system"))
    if re.search(r"kopernik|copernic", topic, re.I):
        for pattern, query in anchors:
            if re.search(pattern, paragraph, re.I):
                return query
        return "Nicolaus Copernicus portrait"
    names = re.findall(r"\b[A-ZĄĆĘŁŃÓŚŹŻ][\w-]{3,}", paragraph)
    return " ".join(dict.fromkeys([topic.strip()[:120], *names[:3]]))[:240]


def candidates(query):
    try:
        response = httpx.get(API, params={"action": "query", "format": "json", "generator": "search",
            "gsrnamespace": 6, "gsrsearch": query, "gsrlimit": 16, "prop": "imageinfo",
            "iiprop": "url|extmetadata|size|mime", "iiurlwidth": 1600}, headers=HEADERS, timeout=30)
        response.raise_for_status()
        pages = response.json().get("query", {}).get("pages", {}).values()
    except (httpx.HTTPError, ValueError) as error:
        raise ValueError("Commons image search is unavailable. Retry or upload your own photos.") from error
    results = []
    for page in pages:
        info = next(iter(page.get("imageinfo", [])), {})
        meta = {key: plain(value.get("value")) for key, value in info.get("extmetadata", {}).items()}
        license_name = meta.get("LicenseShortName", "")
        if not (re.fullmatch(r"CC (?:BY(?:-SA)? [1-4]\.0|0)", license_name) or license_name in {"Public domain", "CC0"}):
            continue
        if info.get("mime") not in {"image/jpeg", "image/png", "image/webp"} or min(info.get("width", 0), info.get("height", 0)) < 500:
            continue
        results.append({"page_id": page["pageid"], "title": plain(page["title"].removeprefix("File:")),
            "artist": meta.get("Artist", "Unknown creator"), "license": license_name,
            "license_url": meta.get("LicenseUrl", ""), "page_url": info.get("descriptionurl", ""),
            "download_url": info.get("thumburl") or info["url"], "query": query,
            "mime": info["mime"], "rank": page.get("index", 99), "changes": "Resized/cropped; optional pan/zoom and captions."})
    return sorted(results, key=lambda item: item["rank"])


def safe_image_url(url):
    parsed = urlparse(url)
    return (parsed.scheme == "https" and parsed.hostname in {"upload.wikimedia.org", "thumb.wikimedia.org"}
            and parsed.port in (None, 443) and not parsed.username and not parsed.password)


def download_image(candidate, destination, cancelled):
    url = candidate["download_url"]
    try:
        for _ in range(4):
            if not safe_image_url(url):
                raise ValueError("Commons returned an unsupported image download host.")
            with httpx.stream("GET", url, headers=HEADERS, timeout=45, follow_redirects=False) as response:
                if response.is_redirect:
                    url = str(response.url.join(response.headers["location"]))
                    continue
                response.raise_for_status()
                size = 0
                with destination.open("wb") as target:
                    for chunk in response.iter_bytes(256 * 1024):
                        check_cancelled(cancelled)
                        size += len(chunk)
                        if size > 20 * 1024 * 1024:
                            raise ValueError("The online image exceeds the 20 MB import limit.")
                        target.write(chunk)
                return
        raise ValueError("Too many redirects while downloading an image.")
    except httpx.HTTPError as error:
        raise ValueError("The selected Commons image could not be downloaded.") from error


def credits_for(clips, assets):
    lines = ["IMAGE CREDITS — retain this file with the exported film.",
             "Automatic matches are suggestions: review their relevance and source descriptions before publication.", ""]
    seen = set()
    for clip in clips:
        asset = assets[clip["asset_id"]]
        source = asset["metadata"].get("commons")
        if not source or source["page_id"] in seen:
            continue
        seen.add(source["page_id"])
        lines += [source["title"], "Creator: " + source["artist"], "License: " + source["license"],
                  source["license_url"], source["page_url"], "Changes: " + source["changes"], ""]
    return "\n".join(lines)

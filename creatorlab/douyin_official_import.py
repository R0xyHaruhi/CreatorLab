"""Parse the verified self-work contract and stage the existing review flow."""

from datetime import datetime, timezone
from hashlib import sha256
import json
from urllib.parse import urlparse

from creatorlab.covers import cache_missing_covers, platform_cover_url
from creatorlab.douyin_capture import create_capture, finish_capture, stage_rows
from creatorlab.douyin_official import CliError
from creatorlab.hub import connect
from creatorlab.maintenance import database_gate


SOURCE = "douyin_official_cli"
METRICS = {
    "likes": "DiggCountI64",
    "comments": "CommentCountI64",
    "favorites": "CollectCount",
    "shares": "ShareCountI64",
}


def work_metadata(info, vid):
    images = info.get("Images")
    image_count = len(images) if isinstance(images, list) and images else None
    media_format = "image" if image_count else None
    video = info.get("VideoInfo")
    cover = video.get("Cover") if isinstance(video, dict) else None
    candidates = [cover]
    if image_count:
        candidates.append(images[0])
    cover_url = next((url for candidate in candidates if isinstance(candidate, dict)
                      for url in (candidate.get("UrlList") if isinstance(candidate.get("UrlList"), list) else [])
                      if platform_cover_url("douyin", url)), None)
    share = info.get("ShareInfo")
    url = share.get("Url") if isinstance(share, dict) else None
    share_url = None
    if isinstance(url, str):
        try:
            parsed = urlparse(url)
            if parsed.scheme == "https" and parsed.netloc in ("www.iesdouyin.com", "www.douyin.com"):
                for kind, fmt in (("video", "video"), ("slides", "image")):
                    if parsed.path.rstrip("/") == f"/share/{kind}/{vid}":
                        share_url = parsed._replace(query="", fragment="").geturl()
                        media_format = media_format or fmt
                        break
        except ValueError:
            pass
    return {"cover_url": cover_url, "url": share_url,
            "media_format": media_format, "image_count": image_count}


def parse_page(response, owner, previous_cursor=None):
    data = response.get("data")
    if type(response.get("err_no")) is not int or response["err_no"] != 0 or not isinstance(data, dict):
        raise CliError("INVALID_WORK_RESPONSE")
    items = data.get("AwemeList")
    has_more = data.get("HasMore")
    cursor = data.get("Cursor")
    if not isinstance(items, list) or type(has_more) is not bool:
        raise CliError("INVALID_WORK_RESPONSE")
    if has_more and (type(cursor) is not int or cursor <= 0 or
                     (previous_cursor is not None and cursor >= previous_cursor)):
        raise CliError("INVALID_CURSOR")

    owner_key = "official:" + sha256(owner.encode("utf-8")).hexdigest()
    rows = {}
    now = int(datetime.now(timezone.utc).timestamp())
    for item in items:
        info = item.get("ItemInfo") if isinstance(item, dict) else None
        base = info.get("BaseInfo") if isinstance(info, dict) else None
        if not isinstance(base, dict) or base.get("OpenUserId") != owner:
            raise CliError("OWNER_MISMATCH")
        work_id = base.get("Id")
        if type(work_id) is not int or not 0 < work_id < 2**63:
            raise CliError("INVALID_WORK_RESPONSE")
        vid = str(work_id)
        title = next((base[key].strip() for key in ("ItemTitle", "Desc", "Caption")
                      if isinstance(base.get(key), str) and base[key].strip()), None)
        created = base.get("CreateTime")
        published = (datetime.fromtimestamp(created, timezone.utc).isoformat()
                     if type(created) is int and 0 < created <= now else None)
        stats = info.get("StatisticsInfo")
        stats = stats if isinstance(stats, dict) else {}
        metrics = {field: value for field, key in METRICS.items()
                   if type(value := stats.get(key)) is int and 0 <= value < 2**63}
        rows[vid] = {
            "video_id": vid, "title": (title or f"未命名作品 {vid}")[:500],
            "published_at": published, "owner_key": owner_key, "source": SOURCE,
            **work_metadata(info, vid),
            **metrics,
        }
    return list(rows.values()), cursor if has_more else None


def stage_page(db, account_id, rows):
    if not rows:
        return None
    with database_gate(db):
        run = create_capture(db, account_id)
        stage_rows(db, run, rows)
        finish_capture(db, run)
    return run


def cache_committed_covers(db, run_id):
    """Cache confirmed thumbnails through a cookie-free HTTP client."""
    with connect(db) as con:
        records = con.execute("""SELECT e.row_json FROM clab_dy_events e JOIN clab_dy_runs r ON r.id=e.run_id
            WHERE r.id=? AND r.state='committed' ORDER BY e.id""", (run_id,)).fetchall()
    rows = [json.loads(record["row_json"]) for record in records]
    targets = [row for row in rows if row.get("source") == SOURCE and row.get("cover_url")]
    if not targets:
        return 0, 0
    from playwright.sync_api import Error, sync_playwright
    try:
        with sync_playwright() as playwright:
            request = playwright.request.new_context()
            try:
                return cache_missing_covers(request, db, "douyin", targets, budget=15)
            finally:
                request.dispose()
    except Error:
        return 0, len(targets)

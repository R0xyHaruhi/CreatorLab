import pytest

from creatorlab.douyin_capture import commit_capture, pending_captures
from creatorlab.douyin_official import CliError
from creatorlab.douyin_official_import import SOURCE, parse_page, stage_page
from creatorlab.hub import add_account, init_hub, latest_posts


def response(owner="example-open-id", cursor=2000):
    return {
        "err_no": 0,
        "data": {"HasMore": True, "Cursor": cursor, "AwemeList": [
            {"ItemInfo": {
                "BaseInfo": {"Id": 7, "OpenUserId": owner, "ItemTitle": "测试图文",
                             "CreateTime": 1700000000},
                "StatisticsInfo": {"DiggCountI64": 0, "CollectCount": 5, "ShareCountI64": -1},
                "Images": [{"placeholder": "synthetic"}],
                "VideoInfo": {"Cover": {"UrlList": ["https://example.org/cover.png",
                                                    "https://p5-sign.douyinpic.com/cover.png"]}},
                "ShareInfo": {"Url": "https://www.iesdouyin.com/share/slides/7/?from=example"},
            }}
        ]},
    }


def test_verified_fields_import_after_review_and_preserve_missing(tmp_path):
    db = tmp_path / "isolated.db"
    init_hub(db)
    account = add_account(db, "douyin", "example")
    rows, cursor = parse_page(response(), "example-open-id")
    assert cursor == 2000
    assert "example-open-id" not in repr(rows)
    run = stage_page(db, account, rows)
    assert not latest_posts(db)
    assert pending_captures(db)[0]["source"] == SOURCE
    assert commit_capture(db, run, account) == 1
    assert commit_capture(db, run, account) == 0
    row, = latest_posts(db)
    assert row["source"] == SOURCE and row["media_format"] == "image"
    assert row["likes"] == 0 and row["favorites"] == 5
    assert row["shares"] is None and row["views"] is None
    assert row["cover_url"] == "https://p5-sign.douyinpic.com/cover.png"
    assert row["url"] == "https://www.iesdouyin.com/share/slides/7/"
    assert row["image_count"] == 1


def test_reimport_backfills_cover_without_replacing_original_metadata(tmp_path):
    from creatorlab.hub import upsert_post

    db = tmp_path / "isolated.db"
    init_hub(db)
    account = add_account(db, "douyin", "example")
    post = upsert_post(db, account, "已校对标题", "7")
    rows, _ = parse_page(response(), "example-open-id")
    commit_capture(db, stage_page(db, account, rows), account)
    row, = latest_posts(db)
    assert row["id"] == post and row["title"] == "已校对标题"
    assert row["cover_url"] is not None and row["url"] is not None


def test_account_binding_cannot_be_reused_for_another_local_account(tmp_path):
    db = tmp_path / "isolated.db"
    init_hub(db)
    first = add_account(db, "douyin", "one")
    second = add_account(db, "douyin", "two")
    rows, _ = parse_page(response(), "example-open-id")
    commit_capture(db, stage_page(db, first, rows), first)
    run = stage_page(db, second, rows)
    with pytest.raises(ValueError, match="绑定另一个"):
        commit_capture(db, run, second)
    assert [row["account_id"] for row in latest_posts(db)] == [first]


def test_rejects_mismatched_author_and_nonadvancing_cursor():
    with pytest.raises(CliError, match="OWNER_MISMATCH"):
        parse_page(response(owner="unrelated-author"), "example-open-id")
    with pytest.raises(CliError, match="INVALID_CURSOR"):
        parse_page(response(), "example-open-id", previous_cursor=2000)

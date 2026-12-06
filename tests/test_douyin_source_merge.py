import csv
import io
import json
from datetime import datetime, timezone

import pytest

from creatorlab.battlecard import history_profiles
from creatorlab.douyin_capture import commit_capture, create_capture, finish_capture, stage_rows
from creatorlab.douyin_official_import import stage_page
from creatorlab.hub import add_account, init_hub, latest_posts, upsert_post
from creatorlab.measurements import window_rows
from creatorlab.reporting import metric_evidence, metric_value, safe_csv


@pytest.fixture
def library(tmp_path):
    db=tmp_path/'isolated.db'
    init_hub(db)
    return db,add_account(db,'douyin','test-owner')


def observe(db, account, vid, source, at, **metrics):
    return upsert_post(db,account,'合成作品',vid,published_at='2025-01-01T00:00:00+00:00',
                       observed_at=at,metrics=metrics,source=source)


def test_latest_value_can_decrease_without_using_cli_counts_for_web_ratio(library):
    db,account=library
    old='2025-01-02T00:00:00+00:00'
    later='2025-01-02T01:00:00+00:00'
    observe(db,account,'123','douyin_creator_center',old,views=2000,likes=80,completion_rate=.52)
    observe(db,account,'123','douyin_official_cli',later,likes=40,shares=0)
    row,=latest_posts(db)
    assert row['likes']==40 and row['shares']==0
    assert row['views']==2000 and row['completion_rate']==.52
    assert row['field_source']['views']=='douyin_creator_center'
    assert row['field_observed_at']['views']==old
    assert row['field_source']['likes']=='douyin_official_cli'
    assert metric_value(row,'like_ratio')==.04
    assert metric_value(row,'share_ratio') is None
    assert '80 / 播放 2000' in metric_evidence(row,'like_ratio')['note']
    window,_=window_rows(db,[row],'24小时',datetime(2025,1,3,tzinfo=timezone.utc))
    assert metric_value(window[0],'like_ratio')==.04
    assert metric_value(window[0],'share_ratio') is None
    exported=next(csv.DictReader(io.StringIO(safe_csv([row]).decode('utf-8-sig'))))
    assert int(exported['shares'])==0
    assert json.loads(exported['ratio_observations'])['likes']['numerator']==80


def test_capture_preserves_web_video_type_and_reports_cli_gap(library):
    db,account=library
    run=create_capture(db,account)
    stage_rows(db,run,[dict(title='视频',video_id='111',media_format='video',views=3000)])
    finish_capture(db,run)
    commit_capture(db,run,account)
    run=stage_page(db,account,[dict(title='CLI 更新',video_id='111',source='douyin_official_cli',
                                   owner_key='official:example',media_format='image',likes=12)])
    commit_capture(db,run,account)
    row,=latest_posts(db)
    assert row['media_format']=='video' and row['views']==3000 and row['likes']==12
    assert row['field_missing']['completion_rate']['source']=='douyin_creator_center'
    assert row['field_missing']['completion_rate']['checked_at']


def test_image_depth_retains_matching_web_denominator_and_history_card(library):
    from creatorlab.image_reading import save
    from creatorlab.work_formats import save_format
    db,account=library
    at='2025-01-02T00:00:00+00:00'
    for vid in range(100,104):
        post=observe(db,account,str(vid),'douyin_creator_center',at,
                     views=2500,likes=15,comments=6,shares=4,favorites=9)
        save_format(db,post,'image')
        save(db,post,{'image_count':5,'avg_image_views':3},at,source='douyin_creator_center')
    save(db,post,{'image_count':10},'2025-01-02T01:00:00+00:00',source='douyin_official_cli')
    rows=latest_posts(db)
    row=next(row for row in rows if row['id']==post)
    assert row['image_count']==10 and metric_value(row,'image_depth')==.6
    assert row['image_field_source']['image_count']=='douyin_official_cli'
    card=history_profiles(rows,efficiency=True)[post]
    assert card['ready']
    axes={field['metric']:field for field in card['scores']}
    assert 'completion_rate' not in axes
    assert axes['image_depth']['value']==.6

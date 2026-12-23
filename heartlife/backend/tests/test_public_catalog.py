"""Production gets editorial material only. No fixtures or automatic publication."""
import json

import pytest
from sqlalchemy import func, select, text

from app.db.models import Article, ArticleRevision, Challenge, Comment, Post, PostTag, User
from app.community.schemas import COMMUNITY_CATEGORIES


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_public_library_publishes_only_editorial_content(db_session):
    from app.public_catalog import publish
    db = db_session
    assert count(db, Article) == 0
    assert publish(db) == dict(articles=57, posts=25, challenges=6)
    db.commit()
    publisher = db.scalars(select(User)).one()
    assert publisher.status == "disabled" and publisher.roles == "member"
    assert all(not x.is_demo for model in (Article, Post, User, Challenge)
               for x in db.scalars(select(model)))
    assert count(db, Comment) == 0
    assert count(db, PostTag) == 25
    assert set(db.scalars(select(Post.category))) == set(COMMUNITY_CATEGORIES)
    assert len(set(db.scalars(select(Post.title)))) == 25
    assert count(db, ArticleRevision) == 57
    assert len(set(db.scalars(select(Article.category)))) == 19
    assert len(set(db.scalars(select(Article.title)))) == 57
    for a in db.scalars(select(Article)):
        assert a.editor_id == publisher.id and a.status == "published"
        assert json.loads(a.sources_json)[0]["url"].startswith("https://")
        assert len(a.body.split("\n\n")) >= 3
    assert db.scalar(text("SELECT count(*) FROM articles_fts WHERE articles_fts MATCH 'e0103'"))
    assert {(c.rule_type, c.target_days) for c in db.scalars(select(Challenge))} == {
        (kind, days) for kind in ("plan_checkin", "read_article", "journal_sleep") for days in (3, 7)
    }


def test_repeat_publish_preserves_edits_moderation_and_opt_out(db_session):
    from app.public_catalog import publish
    db = db_session
    publish(db)
    db.commit()
    post = db.scalar(select(Post))
    post.status = "hidden"
    post.title = "已由管理员更新"
    article = db.scalar(select(Article))
    article.status = "archived"
    challenge = db.scalar(select(Challenge))
    challenge.active = False
    db.commit()
    assert not any(publish(db).values())
    db.commit()
    assert post.status == "hidden" and post.title == "已由管理员更新"
    assert article.status == "archived" and not challenge.active
    assert count(db, ArticleRevision) == 57 and count(db, User) == 1


def test_publish_does_not_take_over_existing_author(db_session):
    from app.public_catalog import publish, ACCOUNT
    db = db_session
    db.add(User(account=ACCOUNT, nickname="Existing", password_hash="no-login"))
    db.commit()
    with pytest.raises(ValueError):
        publish(db)
    db.rollback()
    assert not count(db, Post) and not count(db, Article) and not count(db, Challenge)

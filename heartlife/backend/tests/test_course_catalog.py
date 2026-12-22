from sqlalchemy import func, select
from app.db.database import build_session_factory
from app.db.models import Post, Article, Comment, User, Challenge


def test_local_catalog_is_idempotent_and_separate(test_settings, monkeypatch):
    from app import course_catalog
    from app.course_catalog import populate
    _, sessions = build_session_factory(test_settings.database_url)
    with sessions() as db:
        with monkeypatch.context() as old:
            old.setattr(course_catalog, 'TOPICS', course_catalog.TOPICS[:15])
            populate(db)
        previous = set(db.scalars(select(Article.id)))
        assert len(previous) == 135
        assert db.scalar(select(func.count(Post.id))) == 90
        populate(db)
        populate(db)
        assert previous <= set(db.scalars(select(Article.id)))
        for source in ('mitdb', 'edb', 'ltdb'):
            assert db.scalar(select(func.count(Article.id)).where(
                Article.sources_json.contains(f'/{source}/1.0.0/'))) == 9
        assert set(db.scalars(select(Challenge.rule_type))) == {'journal_sleep', 'read_article', 'plan_checkin'}
        assert db.scalar(select(func.count(Challenge.id))) == 3
        assert db.scalar(select(func.count(Article.id))) == 171
        assert db.scalar(select(func.count(Post.id))) == 114
        assert db.scalar(select(func.count(Comment.id))) == 114
        assert all(u.account.startswith('@library-') and u.roles == 'member' for u in db.scalars(select(User)))
        assert len(set(db.scalars(select(Article.title)))) == 171

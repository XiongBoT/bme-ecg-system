from sqlalchemy import func, select
from app.db.database import build_session_factory
from app.db.models import Post, Article, Comment, User, Challenge


def test_local_catalog_is_idempotent_and_separate(test_settings):
    from app.course_catalog import populate
    _, sessions = build_session_factory(test_settings.database_url)
    with sessions() as db:
        populate(db)
        populate(db)
        assert set(db.scalars(select(Challenge.rule_type))) == {'journal_sleep', 'read_article', 'plan_checkin'}
        assert db.scalar(select(func.count(Challenge.id))) == 3
        assert db.scalar(select(func.count(Article.id))) == 135
        assert db.scalar(select(func.count(Post.id))) == 90
        assert db.scalar(select(func.count(Comment.id))) == 90
        assert all(u.account.startswith('@library-') and u.roles == 'member' for u in db.scalars(select(User)))
        assert len(set(db.scalars(select(Article.title)))) == 135

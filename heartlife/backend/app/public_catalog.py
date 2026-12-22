"""Explicit publication for an existing HeartLife database, never run at startup."""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid5, NAMESPACE_URL

from sqlalchemy import select

from app.core.security import generate_token, hash_password
from app.course_catalog import REFERENCES, TOPICS
from app.db.database import build_session_factory
from app.db.models import Article, ArticleRevision, Challenge, Post, PostTag, User
from app.seed import sync_article_fts

ACCOUNT = "@heartlife-library"
BYLINE = "心电健康助手 · 编辑部"

# Only public reading material is shared with the local edition. Never copy its
# synthetic profiles, discussions, replies, personal records or login settings.
# Permanent keys must not be derived from editable headlines.
THREADS = {
    "设备使用经验": [
        ("setup", "第一次测量，你会把手机放在哪儿？", "手里拿着手机时，伸手点屏幕容易打乱姿势。试试先把手机立在桌面，调整好视角，再开始模拟测量。哪种摆法让你更方便看到倒计时？"),
        ("network", "断网时，你靠什么判断记录已经保存？", "手机单机的报告和云端同步是两件事。可以先回最近记录确认报告，再看顶部是否还有待传条目。你最希望哪一步有提醒？"),
        ("pair", "扫码联测前，准备好这两件事", "先让手机和电脑连到同一个可信网络，再核对屏幕上的设备信息。连接码和指纹请留在自己屏幕上。你用电脑联测时最常卡在哪一步？"),
        ("return", "换手机前，先在另一端看一眼", "在电脑上登录自己的云端账号，核对最近一条记录的时间和时长。手机单机里还没上传的内容要另外处理。你会把哪些步骤放进换机清单？"),
        ("wave", "看波形时，你喜欢横屏还是竖屏？", "挑一条公开回放，分别试试竖屏读摘要和横屏看波形。观察相同几秒在两种布局里显示的细节，分享你觉得顺手的操作。"),
    ],
    "日常健康": [
        ("diary", "只用一句话，怎么记住今天？", "可以试试「做了什么、什么时候、当时的感受」。日记留给自己，讨论区只聊记录方法。你会从哪一个关键词写起？"),
        ("week", "周报里，你会先看哪一项？", "先看记录覆盖了几天，再看平均睡眠或累计活动。漏记的日子不用填零。哪个信息能帮你安排下一周？"),
        ("privacy", "怎样和家人分享，又能留点私人空间？", "有时只需要分享一件完成的小事。试着列一列愿意说的和想留给自己的内容。这里不必贴日记、姓名或报告截图。"),
        ("meal", "看食品包装，你先找哪个数字？", "同类食品有的按每份标注，有的按每百克标注。先找计量单位，再比同一项。你遇到过哪些难读的标签？"),
        ("rest", "忙碌的一天，怎样给自己留个停顿？", "等水烧开、离开书桌或者走到窗边，都可以成为短暂休息的提示。什么场景最适合你？"),
    ],
    "睡眠与休息": [
        ("bed", "上床和入睡，你会分开记吗？", "晚上读书的半小时算不算睡眠？试着把上床时间与估计入睡时间分开写。你觉得怎样记既省事又清楚？"),
        ("nap", "午睡记在哪里，晚上才不会算重？", "可以在个人备注里单独写下午休息的起止时间，月底回看时沿用同一种口径。你有什么好记的方式？"),
        ("morning", "睡眠日记，早晨填还是晚上填？", "试试早晨先记昨晚睡了多久，晚上再补活动。一天只保存一份日记，重新打开可以继续改。你更喜欢一次写完吗？"),
        ("routine", "给睡前半小时安排一个固定动作", "收好明天要用的物品、读两页书、把手机放远一点。只选一件自己愿意做的小事。哪件事最容易坚持？"),
        ("weekend", "工作日和周末的作息怎么比较？", "选两天，把入睡和起床的时间放在一起看。除了时长，还可以记下有没有午睡。哪种记录更能帮你回忆当天的节奏？"),
    ],
    "心脏健康科普交流": [
        ("hundred", "公开记录 100，数字指的是什么？", "在公开回放里选 100 号记录，再去报告里找平均心率。一个是记录编号，一个是按时间计算的数值。你在报告里还发现过哪些容易混淆的数字？"),
        ("quality", "一分钟测量，为什么有效时长会少一些？", "试试相同时长的普通模拟和干扰信号，分别展开「查看波形与信号质量」。看一看总时长和通过质量检查的时长有何不同。"),
        ("leads", "同一段时间，不同导联怎么看？", "从百科搜索 e0103，找出它和 e0104 各自的导联。比较波形前，你会先核对时间刻度、导联，还是采样率？"),
        ("short", "五分钟回放能说清整天的变化吗？", "长程库的原记录和页面播放的片段长度不同。找一条回放，看看来源说明里写的范围。你会怎样给这段节选起标题？"),
        ("interval", "平均心率一样，节奏也一定一样吗？", "打开公开回放，选几个相邻的心搏，沿着时间轴看看它们的间距。这里讨论读图方法，请勿上传个人心电图寻求诊断。"),
    ],
    "运动与习惯": [
        ("walk", "把散步接在哪件日常小事后面？", "饭后收好碗筷、下课走出教室、到家放好背包，都能成为一个提醒。选一个适合自己的时刻，试着把它写进计划名。"),
        ("tiny", "第一次建计划，怎样让目标更容易完成？", "把「多活动」改成一件能判断做没做的小事，比如午休后离开座位走一走。你会怎么写自己的计划？"),
        ("rain", "下雨了，户外计划怎么调整？", "如果天气不合适，换成室内能安全完成的小事，或者暂停一天。分享一下你给计划留的备用选项。"),
        ("restart", "中断几天后，怎样重新开始？", "不用补齐空白日期。打开计划，看看目标是否仍适合现在的日程。你会改个时间，还是先把目标缩小一点？"),
        ("commute", "零散的步行时间，怎样记得更清楚？", "上下班分两段走路，可以先分别记下分钟数，晚上再合计。你更习惯随手记，还是每天固定时间回顾？"),
    ],
}

CHALLENGES = (
    ("journal_sleep", 3, "三天看清睡眠节奏", "早起后在日记填一次昨晚的睡眠时长。", "晨间记录员"),
    ("read_article", 3, "三天读懂心电报告", "从心率、信号质量、公开回放中各挑一个想弄懂的词，到百科打开文章阅读。", "读图新手"),
    ("plan_checkin", 3, "三天试一个小习惯", "给自己建一个容易完成的计划，完成后在计划页打卡。", "习惯起步"),
    ("journal_sleep", 7, "七天回顾作息", "每天保存睡眠时长，周末到私人周报看看有记录的天数。", "作息观察员"),
    ("read_article", 7, "一周百科共读", "每天打开一篇百科文章，试着用自己的话复述其中一个要点。", "好奇读者"),
    ("plan_checkin", 7, "一周行动日历", "按自己的安排完成任意计划并打卡，周末再看看最适合自己的时段。", "行动记录员"),
)


def identity(key):
    return uuid5(NAMESPACE_URL, "urn:heartlife:editorial:" + key).hex


def publish(db):
    """Insert once in the caller's transaction. Preserve edits, hides and withdrawals."""
    now = datetime.now(timezone.utc)
    today = now.astimezone(timezone(timedelta(hours=8))).date()
    additions = dict(articles=0, posts=0, challenges=0)
    editor = db.scalar(select(User).where(User.account == ACCOUNT))
    if editor is None:
        editor = User(id=identity("editor"), account=ACCOUNT, nickname=BYLINE,
                      bio="公开科普与讨论话题。请不要在评论中公开个人健康资料。",
                      password_hash=hash_password(generate_token(32)), status="disabled", roles="member")
        db.add(editor)
        db.flush()
    if editor.id != identity("editor") or editor.status != "disabled" or editor.roles != "member":
        raise ValueError("Reserved publication identity conflicts with an existing account")
    for i, (category, ref, contents) in enumerate(TOPICS):
        org, url = REFERENCES[ref]
        lines = [line.split("|") for line in contents.splitlines()]
        sources = json.dumps([dict(title=org, url=url, accessed_at="2026-12-22")], ensure_ascii=False)
        review = json.dumps(dict(reviewer=BYLINE, review_type="参考阅读", reviewed_at="2026-12-22",
                                 note="附原始资料，未作临床审核。"), ensure_ascii=False)
        for part in range(0, len(lines), 3):
            slug = "guide-" + identity(category + str(part))
            if db.scalar(select(Article.id).where(Article.slug == slug)):
                continue
            group = lines[part:part + 3]
            title, summary, _ = group[0]
            body = "\n\n".join(f"{heading}\n{intro}{action}" for heading, intro, action in group)
            stamp = now - timedelta(seconds=part * len(TOPICS) + i)
            item = Article(slug=slug, editor_id=editor.id, title=title, summary=summary,
                           body=body, category=category, author_byline=BYLINE, status="published",
                           scope_note="供日常学习参考，不能用于诊断。", revision=1,
                           sources_json=sources, review_record_json=review,
                           published_at=stamp, created_at=stamp, updated_at=stamp)
            db.add(item)
            db.flush()
            db.add(ArticleRevision(article_id=item.id, editor_id=editor.id, title=title, body=body,
                                   revision=1, sources_json=sources, review_record_json=review))
            sync_article_fts(db, item)
            additions["articles"] += 1
    for index, (category, topics) in enumerate(THREADS.items()):
        for n, (key, title, body) in enumerate(topics):
            pid = identity("topic-" + key)
            if db.get(Post, pid):
                continue
            stamp = now - timedelta(seconds=n * len(THREADS) + index)
            db.add(Post(id=pid, author_id=editor.id, title=title, body=body, category=category,
                        status="visible", created_at=stamp, updated_at=stamp))
            db.flush()
            db.add(PostTag(post_id=pid, tag=category))
            additions["posts"] += 1
    for rule, days, title, action, badge in CHALLENGES:
        slug = f"library-{rule}-{days}"
        if db.scalar(select(Challenge.id).where(Challenge.slug == slug)):
            continue
        db.add(Challenge(slug=slug, title=title, rule_type=rule, target_days=days,
                         description=action + f"从加入当天起，累计 {days} 天，每天最多计一次，无需连续。",
                         badge_title=badge, start_date=today - timedelta(days=1),
                         end_date=today + timedelta(days=1825), active=True))
        additions["challenges"] += 1
    db.flush()
    return additions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--publish", action="store_true", help="Commit after a verified backup")
    args = parser.parse_args()
    path = args.database.resolve(strict=True)
    if not path.is_file():
        parser.error("expected an existing migrated database")
    engine, sessions = build_session_factory("sqlite:///" + path.as_posix())
    try:
        with sessions() as db:
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            counts = publish(db)
            if args.publish:
                db.commit()
            else:
                db.rollback()
            print(json.dumps(dict(committed=args.publish, added=counts)))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()

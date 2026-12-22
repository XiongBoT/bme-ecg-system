"""Offline maintenance for the single-owner Windows classroom installation only.

Run with both services stopped. A matching operation is necessary but does NOT
authorize a merge. Review the preview and obtain the owner's explicit instruction
before applying its digest. Not imported by either service or shipped in the app.
"""
import argparse
from contextlib import closing
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import time


def canonical(owner):
    return sha256(('workbench-profile:' + owner).encode()).hexdigest()[:32]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def open_db(path, write):
    require(path.is_file() and not path.is_symlink(), '缺少本机课程数据库')
    db = sqlite3.connect(path.as_uri() + ('?mode=rw' if write else '?mode=ro'), uri=True, timeout=3)
    db.execute('PRAGMA foreign_keys=ON')
    db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    return db


def check(db):
    require(db.execute('PRAGMA integrity_check').fetchall() == [('ok',)], '数据库完整性检查失败')
    require(not db.execute('PRAGMA foreign_key_check').fetchone(), '存在不完整的引用')


def backup(path, folder):
    # Read through a separate SQLite reader to include committed WAL pages.
    dest = folder / path.name
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as src, closing(sqlite3.connect(dest)) as copy:
        src.backup(copy)
        check(copy)


def owner_manifest(db):
    rows = db.execute('SELECT id,username,active FROM users').fetchall()
    require(len(rows) == 1 and rows[0][2], '仅适用于单个启用的本机工作台账号')
    owner, username, _ = rows[0]
    grants = db.execute("""SELECT subject_id,operation_id,measurement_allowed,expires_at,login_allowed
        FROM heartlife_grants WHERE owner_id=? AND audience='heartlife'""", (owner,)).fetchall()
    require(len(grants) <= 1, '工作台关系不唯一')
    return owner, username, grants[0] if grants else None


def counts(db, ids):
    args = tuple(ids)
    q = '(' + ','.join('?' for _ in args) + ')'
    result = {}
    for table, col in [('plans','owner_id'),('journals','user_id'),('notifications','recipient_id')]:
        result[table] = db.execute(f'SELECT count(*) FROM {table} WHERE {col} IN {q}', args).fetchone()[0]
    result['checkins'] = db.execute('SELECT count(*) FROM checkins WHERE plan_id IN '
        f'(SELECT id FROM plans WHERE owner_id IN {q})', args).fetchone()[0]
    return result


def validate_life(db, owner, target, grant):
    profiles = {r[0]:r[1:] for r in db.execute(
        'SELECT id,account,status,roles,timezone FROM users WHERE is_demo=0')}
    require(target in profiles and profiles[target][:3] == ('@workbench-'+target,'active','member'),
            '当前工作台档案不匹配')
    if not grant:
        require(len(profiles)==1 and not db.execute('SELECT 1 FROM ecg_links').fetchone(),
                '没有可核对的对应关系')
        return None
    old, operation, allowed, expiry, login = grant
    require(not login and expiry > time.time() and len(operation)==32, '不适用的旧档案状态')
    require(set(profiles)=={old,target} and old!=target and not profiles[old][0].startswith('@')
            and profiles[old][1:]==profiles[target][1:], '旧档案不唯一、状态或时区不匹配')
    link = db.execute("""SELECT user_id,ecg_user_id,operation_id,measurement_allowed
        FROM ecg_links WHERE state='active' AND expires_at>?""", (time.time(),)).fetchall()
    require(link==[(old,owner,operation,allowed)], '两端操作或归属不一致')
    require(not db.execute('SELECT 1 FROM family_grants WHERE granter_id IN (?,?) OR viewer_id IN (?,?)',
                           (old,target,old,target)).fetchone(), '需单独处理家庭共享边界')
    require(not db.execute('SELECT 1 FROM journals WHERE user_id IN (?,?) GROUP BY local_date HAVING count(*)>1',
                           (old,target)).fetchone(), '同一天有两份日记，停止以保留双方内容')
    require(not db.execute('SELECT 1 FROM plans WHERE owner_id IN (?,?) GROUP BY title HAVING count(distinct owner_id)>1',
                           (old,target)).fetchone(), '两份档案计划重名')
    # No implicit cascade of a previously unknown relationship or shared item.
    expected = {('journals','user_id'),('plans','owner_id'),('notifications','recipient_id'),
                ('sessions','user_id'),('ecg_links','user_id')}
    for table, in db.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        safe_table = table.replace('"','""')
        for fk in db.execute(f'PRAGMA foreign_key_list("{safe_table}")'):
            if fk[2] != 'users' or (table,fk[3]) in expected:
                continue
            col = fk[3].replace('"','""')
            require(not db.execute(f'SELECT 1 FROM "{safe_table}" WHERE "{col}"=? LIMIT 1',(old,)).fetchone(),
                    '旧档案存在本工具范围外的关系，未作修改')
    return old


def move_life(db, old, target, default_name):
    # Preserve plan IDs, versions, reminders and check-in foreign keys.
    nickname, bio = db.execute('SELECT nickname,bio FROM users WHERE id=?',(old,)).fetchone()
    db.execute("""UPDATE users SET nickname=CASE WHEN nickname=? THEN ? ELSE nickname END,
        bio=CASE WHEN bio='' THEN ? ELSE bio END WHERE id=?""",(default_name,nickname,bio,target))
    db.execute('UPDATE journals SET user_id=? WHERE user_id=?',(target,old))
    db.execute('UPDATE plans SET owner_id=? WHERE owner_id=?',(target,old))
    db.execute('UPDATE notifications SET recipient_id=? WHERE recipient_id=?',(target,old))
    db.execute('DELETE FROM sessions WHERE user_id IN (?,?)',(old,target))
    db.execute('DELETE FROM ecg_links WHERE user_id=?',(old,))
    require(db.execute('DELETE FROM users WHERE id=?',(old,)).rowcount==1,'旧档案已变化')


def convert(root, approval=None, *, rehearse=False):
    root = root.resolve()
    cloud_path = root/'ECG-Workbench-1226/cloud.sqlite'
    life_path = root/'HeartLife-1226/heartlife.db'
    apply = approval is not None
    require(not (apply and rehearse), '不能同时预演与写入')
    with closing(open_db(cloud_path, apply)) as cloud, closing(open_db(life_path, apply)) as life:
        if rehearse:
            # Rehearse in RAM only. No personal data enters the repository.
            with closing(sqlite3.connect(':memory:')) as a, closing(sqlite3.connect(':memory:')) as b:
                cloud.backup(a)
                life.backup(b)
                for db in (a,b):
                    db.execute('PRAGMA foreign_keys=ON')
                    db.execute('BEGIN')
                return migrate(a,b,None,None,True)
        return migrate(cloud,life,root,approval,False)


def migrate(cloud,life,root,approval,rehearse):
    check(cloud)
    check(life)
    owner, username, grant = owner_manifest(cloud)
    target = canonical(owner)
    old = validate_life(life,owner,target,grant)
    n = cloud.execute('SELECT count(*) FROM sessions WHERE owner_id=?',(owner,)).fetchone()[0]
    if not old:
        return dict(status='already-unified',ecg=n,**counts(life,[target]))
    before = counts(life,[old,target])
    expected = sha256(json.dumps([owner,grant,target,before,n],sort_keys=True).encode()).hexdigest()
    if not rehearse:
        if not approval:
            return dict(status='preview',approval=expected,ecg=n,**before)
        require(approval==expected,'预览已变化，未执行')
        folder = root/'ECG-Profile-Backups'/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        folder.mkdir(parents=True,exist_ok=False)
        for db in (cloud,life):
            backup(Path(db.execute('PRAGMA database_list').fetchone()[2]),folder)
    move_life(life,old,target,username)
    # Only retire the old third-party grant. Native measurement uses the
    # unchanged workbench owner and device membership.
    cloud.execute('DELETE FROM heartlife_codes WHERE owner_id=?',(owner,))
    result = cloud.execute('DELETE FROM heartlife_grants WHERE owner_id=? AND subject_id=? AND operation_id=?',
                           (owner,old,grant[1]))
    require(result.rowcount==1, '旧权限已变化')
    check(cloud)
    check(life)
    require(counts(life,[target])==before, '档案数量不一致')
    require(cloud.execute('SELECT count(*) FROM sessions WHERE owner_id=?',(owner,)).fetchone()[0]==n,
            '心电记录数量不一致')
    require(validate_life(life,owner,target,owner_manifest(cloud)[2]) is None, '档案核对失败')
    if rehearse:
        return dict(status='rehearsed',ecg=n,**before)
    # Two independent services, no ATTACH. Keep the verified pair of snapshots
    # for recovery even after success. Finish data movement before retiring access.
    life.commit()
    try:
        cloud.commit()
    except Exception:
        cloud.rollback()
        with closing(sqlite3.connect((folder/'heartlife.db').as_uri()+'?mode=ro',uri=True)) as copy:
            copy.backup(life)
        raise
    return dict(status='merged',backup=str(folder.relative_to(root)),ecg=n,**before)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',metavar='PREVIEW_SHA256')
    parser.add_argument('--rehearse',action='store_true')
    args=parser.parse_args()
    print(json.dumps(convert(Path.home()/'AppData/Local', args.apply, rehearse=args.rehearse), ensure_ascii=False))

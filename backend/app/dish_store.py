"""Ownership, sessions and transactional dish lifecycle over the local queue."""
from contextlib import closing
import hashlib
import secrets
import time
from uuid import uuid4

from backend.app.store import Store


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def insert_owner(db, name):
    owner_id, token = str(uuid4()), secrets.token_urlsafe(32)
    db.execute('INSERT INTO owners(id,name,token_hash) VALUES (?,?,?)',
               (owner_id, name, digest(token)))
    return {'id': owner_id, 'name': name, 'token': token}


class DishStore(Store):
    def __init__(self, root):
        super().__init__(root)
        with closing(self.connect()) as db, db:
            # BEGIN IMMEDIATE also serializes two API/worker startup migrations.
            db.execute('BEGIN IMMEDIATE')
            columns = {r['name'] for r in db.execute('PRAGMA table_info(jobs)')}
            for name in ('owner_id', 'dish_id'):
                if name not in columns:
                    db.execute(f'ALTER TABLE jobs ADD COLUMN {name} TEXT')
            if 'plate_diameter_cm' not in columns:
                db.execute('ALTER TABLE jobs ADD COLUMN plate_diameter_cm REAL')
            if 'generation_level' not in columns:
                db.execute("ALTER TABLE jobs ADD COLUMN generation_level TEXT NOT NULL DEFAULT 'triposr'")
            db.execute('''CREATE TABLE IF NOT EXISTS owners (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, token_hash TEXT UNIQUE NOT NULL,
                active INTEGER NOT NULL DEFAULT 1)''')
            db.execute('''CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY, owner_id TEXT NOT NULL, expires_at REAL NOT NULL)''')
            db.execute('''CREATE TABLE IF NOT EXISTS dishes (
                id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, name TEXT NOT NULL,
                description TEXT NOT NULL, job_id TEXT, asset_status TEXT NOT NULL DEFAULT 'draft')''')

    def create_owner(self, name):
        if not isinstance(name, str) or not name.strip() or len(name) > 100:
            raise ValueError('owner name must contain 1–100 characters')
        with closing(self.connect()) as db, db:
            return insert_owner(db, name.strip())

    def local_preview_owner_id(self):
        name = 'Local preview owner'
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            rows = db.execute('SELECT id FROM owners WHERE name=? AND active=1', (name,)).fetchall()
            if len(rows) > 1:
                raise ValueError('use a dedicated preview data directory with one local preview owner')
            return rows[0]['id'] if rows else insert_owner(db, name)['id']

    def owner_for_token(self, token):
        if not token or len(token) > 256:
            return None
        with closing(self.connect()) as db:
            row = db.execute('SELECT id,name FROM owners WHERE active=1 AND token_hash=?', (digest(token),)).fetchone()
        return dict(row) if row else None

    def create_session(self, owner_id):
        token = secrets.token_urlsafe(32)
        with closing(self.connect()) as db, db:
            db.execute('DELETE FROM sessions WHERE expires_at<=?', (time.time(),))
            db.execute('INSERT INTO sessions VALUES (?,?,?)', (digest(token), owner_id, time.time()+28800))
        return token

    def owner_for_session(self, token):
        if not token or len(token) > 256:
            return None
        with closing(self.connect()) as db:
            row = db.execute('''SELECT o.id,o.name FROM owners o JOIN sessions s ON o.id=s.owner_id
                WHERE o.active=1 AND s.token_hash=? AND s.expires_at>?''', (digest(token), time.time())).fetchone()
        return dict(row) if row else None

    def logout(self, token):
        with closing(self.connect()) as db, db:
            db.execute('DELETE FROM sessions WHERE token_hash=?', (digest(token),))

    def revoke_owner(self, owner_id):
        with closing(self.connect()) as db, db:
            return db.execute('UPDATE owners SET active=0 WHERE id=?', (owner_id,)).rowcount == 1

    def create_dish(self, owner_id, name, description):
        dish_id = str(uuid4())
        with closing(self.connect()) as db, db:
            db.execute('INSERT INTO dishes(id,owner_id,name,description) VALUES (?,?,?,?)',
                       (dish_id, owner_id, name, description))
        return self.dish(dish_id, owner_id)

    def dish(self, dish_id, owner_id):
        with closing(self.connect()) as db:
            row = db.execute('SELECT * FROM dishes WHERE id=? AND owner_id=?', (dish_id, owner_id)).fetchone()
        return dict(row) if row else None

    def list_dishes(self, owner_id):
        with closing(self.connect()) as db:
            return [dict(r) for r in db.execute('SELECT * FROM dishes WHERE owner_id=? ORDER BY rowid DESC', (owner_id,))]

    def list_jobs(self, owner_id):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                '''SELECT j.id, j.status, j.provider, j.created_at, j.generation_level, d.name,
                          CASE WHEN d.job_id=j.id THEN d.id END AS review_dish_id,
                          CASE WHEN d.job_id=j.id AND d.asset_status='published' THEN d.id END AS published_dish_id
                   FROM jobs j LEFT JOIN dishes d ON d.id=j.dish_id AND d.owner_id=j.owner_id
                   WHERE j.owner_id=? ORDER BY j.rowid DESC''', (owner_id,),
            )]

    def create(self, job_id, owner_id=None, dish_id=None, *, plate_diameter_cm=None, generation_level='triposr'):
        if owner_id is None:
            raise ValueError('new jobs require an owner')
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if dish_id:
                dish = db.execute('SELECT * FROM dishes WHERE id=? AND owner_id=?', (dish_id, owner_id)).fetchone()
                if not dish:
                    raise LookupError('dish not found')
                existing = db.execute('SELECT status FROM jobs WHERE id=?', (dish['job_id'],)).fetchone()
                if existing and existing['status'] in ('queued', 'running'):
                    raise ValueError('dish already has an active job')
            db.execute('INSERT INTO jobs(id,status,owner_id,dish_id,plate_diameter_cm,generation_level) VALUES (?,?,?,?,?,?)',
                       (job_id, 'queued', owner_id, dish_id, plate_diameter_cm, generation_level))
            if dish_id:
                db.execute("UPDATE dishes SET job_id=?,asset_status='processing' WHERE id=?", (job_id, dish_id))

    def finish(self, job_id, status, error=None, provider='mock'):
        if status not in ('succeeded', 'failed'):
            raise ValueError('invalid final job status')
        with closing(self.connect()) as db, db:
            changed = db.execute("UPDATE jobs SET status=?,error=?,provider=? WHERE id=? AND status='running'",
                                 (status, error, provider, job_id)).rowcount
            if changed != 1:
                raise ValueError('job was not running')
            db.execute('UPDATE dishes SET asset_status=? WHERE job_id=?',
                       ('review' if status == 'succeeded' else 'failed', job_id))

    def retry(self, job_id):
        with closing(self.connect()) as db, db:
            changed = db.execute("UPDATE jobs SET status='queued',error=NULL WHERE id=? AND status='failed' AND attempts<3", (job_id,)).rowcount
            if changed:
                db.execute("UPDATE dishes SET asset_status='processing' WHERE job_id=?", (job_id,))
            return changed == 1

    def transition(self, dish_id, owner_id, action):
        rules = {'approve': (('review',), 'approved'),
                 'reject': (('review', 'approved', 'published'), 'rejected'),
                 'publish': (('approved',), 'published'),
                 'unpublish': (('published',), 'approved'),
                 'reopen': (('rejected',), 'review')}
        allowed, target = rules[action]
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            dish = db.execute('SELECT * FROM dishes WHERE id=? AND owner_id=?', (dish_id, owner_id)).fetchone()
            if not dish:
                raise LookupError('dish not found')
            job = db.execute('SELECT status FROM jobs WHERE id=?', (dish['job_id'],)).fetchone()
            artifact = self.root / str(dish['job_id']) / 'model.glb'
            if dish['asset_status'] not in allowed or not job or job['status'] != 'succeeded' or not artifact.is_file():
                raise ValueError('transition requires an available successful model and a valid review state')
            db.execute('UPDATE dishes SET asset_status=? WHERE id=?', (target, dish_id))
        return self.dish(dish_id, owner_id)

    def public_dish(self, dish_id):
        with closing(self.connect()) as db:
            row = db.execute('''SELECT d.id,d.name,d.description,d.job_id,j.provider FROM dishes d
                JOIN jobs j ON j.id=d.job_id JOIN owners o ON o.id=d.owner_id
                WHERE d.id=? AND d.asset_status='published' AND j.status='succeeded' AND o.active=1''', (dish_id,)).fetchone()
        return dict(row) if row else None

    def public_menu(self, owner_id):
        with closing(self.connect()) as db:
            rows = db.execute("""
                SELECT o.name AS menu_name, p.id, p.name, p.description, p.job_id
                FROM owners o
                LEFT JOIN (
                    SELECT d.owner_id, d.id, d.name, d.description, d.job_id
                    FROM dishes d JOIN jobs j ON j.id=d.job_id
                    WHERE d.asset_status='published' AND j.status='succeeded'
                ) p ON p.owner_id=o.id
                WHERE o.id=? AND o.active=1
                ORDER BY p.name COLLATE NOCASE, p.id
                """, (owner_id,)).fetchall()
        if not rows:
            return None
        dishes = [
            {key: row[key] for key in ('id', 'name', 'description')}
            for row in rows
            if row['id'] and (self.root / row['job_id'] / 'model.glb').is_file()
        ]
        return {'name': rows[0]['menu_name'], 'dishes': dishes}

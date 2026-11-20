"""Small durable SQLite queue for a local development API and separate worker."""
from contextlib import closing
from pathlib import Path
import sqlite3


class Store:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.database = self.root / 'jobs.sqlite3'
        with closing(self.connect()) as db, db:
            db.execute('''CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                error TEXT, provider TEXT NOT NULL DEFAULT 'mock', created_at TEXT DEFAULT CURRENT_TIMESTAMP)''')

    def connect(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def create(self, job_id):
        with closing(self.connect()) as db, db:
            db.execute('INSERT INTO jobs(id,status) VALUES (?,?)', (job_id, 'queued'))

    def get(self, job_id):
        with closing(self.connect()) as db:
            row = db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
        return dict(row) if row else None

    def claim(self):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("SELECT id FROM jobs WHERE status='queued' ORDER BY created_at,id LIMIT 1").fetchone()
            if not row:
                return None
            db.execute("UPDATE jobs SET status='running',attempts=attempts+1,error=NULL WHERE id=?", (row['id'],))
            return row['id']

    def finish(self, job_id, status, error=None, provider='mock'):
        with closing(self.connect()) as db, db:
            changed = db.execute("UPDATE jobs SET status=?,error=?,provider=? WHERE id=? AND status='running'",
                                 (status, error, provider, job_id)).rowcount
            if changed != 1:
                raise ValueError('job was not running')

    def retry(self, job_id):
        with closing(self.connect()) as db, db:
            return db.execute("UPDATE jobs SET status='queued',error=NULL WHERE id=? AND status='failed' AND attempts<3",
                              (job_id,)).rowcount == 1

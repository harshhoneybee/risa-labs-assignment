"""Workspace storage. PostgreSQL is optional; SQLite remains a local fallback."""
import os,json,sqlite3
from contextlib import closing,contextmanager
def backend():
 return 'postgres' if os.getenv('DATABASE_URL','').strip() else 'sqlite'
@contextmanager
def connection(path):
 if backend()=='postgres':
  import psycopg
  # Never expose a DSN or server exception to the browser.
  try:
   with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=8) as c:
    yield c
  except Exception as e:
   raise RuntimeError('Workspace database unavailable; retry or check server configuration') from e
 else:
  with closing(sqlite3.connect(path,timeout=10)) as c,c:
   yield c
def load(path,wid):
 with connection(path) as c:
  c.execute('CREATE TABLE IF NOT EXISTS workspaces (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
  r=c.execute('SELECT payload FROM workspaces WHERE id='+('%s' if backend()=='postgres' else '?'),(wid,)).fetchone()
  return json.loads(r[0]) if r else None
def save(path,wid,state):
 with connection(path) as c:
  c.execute('CREATE TABLE IF NOT EXISTS workspaces (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
  p='%s' if backend()=='postgres' else '?'
  c.execute('INSERT INTO workspaces (id,payload) VALUES ('+p+','+p+') ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(wid,json.dumps(state,allow_nan=False)))
def probe(path):
 try:
  with connection(path) as c:c.execute('SELECT 1').fetchone()
  return True
 except Exception:return False

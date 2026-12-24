"""Users, chats and messages in a local SQLite file (app.db)."""
import hashlib, hmac, json, os, re, sqlite3

DB = "app.db"


def run(sql, args=()):
    con = sqlite3.connect(DB, timeout=30)
    try:
        con.execute("PRAGMA foreign_keys = ON")
        with con:
            return con.execute(sql, args).fetchall()
    finally:
        con.close()


# The "username" column now holds the email for new accounts.
run("""CREATE TABLE IF NOT EXISTS users(
       username TEXT PRIMARY KEY, salt BLOB, pw BLOB)""")
if "name" not in [c[1] for c in run("PRAGMA table_info(users)")]:   # upgrade old databases
    run("ALTER TABLE users ADD COLUMN name TEXT")

run("""CREATE TABLE IF NOT EXISTS chats(
       id TEXT PRIMARY KEY, username TEXT, pdf TEXT,
       created TEXT DEFAULT CURRENT_TIMESTAMP)""")
run("""CREATE TABLE IF NOT EXISTS messages(
       id INTEGER PRIMARY KEY, chat_id TEXT REFERENCES chats(id) ON DELETE CASCADE,
       role TEXT, text TEXT, sources TEXT)""")


def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)


def signup(email, password, name=""):
    email = email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(password) < 8:
        return False
    salt = os.urandom(16)
    try:
        run("INSERT INTO users(username, salt, pw, name) VALUES(?,?,?,?)",
            (email, salt, _hash(password, salt), name.strip()))
        return True
    except sqlite3.IntegrityError:      # email already used
        return False


def login(username, password):
    row = run("SELECT salt, pw FROM users WHERE username=?", (username,))
    return bool(row) and hmac.compare_digest(row[0][1], _hash(password, row[0][0]))


def new_chat(chat_id, username, pdf):
    run("INSERT INTO chats(id, username, pdf) VALUES(?,?,?)", (chat_id, username, pdf))


def chats(username):
    return run("SELECT id, pdf FROM chats WHERE username=? ORDER BY created DESC, rowid DESC",
               (username,))


def add_message(chat_id, role, text, sources=None):
    run("INSERT INTO messages(chat_id, role, text, sources) VALUES(?,?,?,?)",
        (chat_id, role, text, json.dumps(sources or [])))


def messages(chat_id):
    rows = run("SELECT role, text, sources FROM messages WHERE chat_id=? ORDER BY id",
               (chat_id,))
    return [(role, text, json.loads(src)) for role, text, src in rows]


def delete_chat(chat_id, username):
    run("DELETE FROM chats WHERE id=? AND username=?", (chat_id, username))


def rename_chat(chat_id, username, name):
    run("UPDATE chats SET pdf=? WHERE id=? AND username=?", (name, chat_id, username))


def get_name(username):
    row = run("SELECT name FROM users WHERE username=?", (username,))
    return (row and row[0][0]) or username.split("@")[0]


def set_name(username, name):
    run("UPDATE users SET name=? WHERE username=?", (name, username))

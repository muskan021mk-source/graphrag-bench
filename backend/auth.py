"""Email codes, password reset and login limits. Kept in memory: a restart clears them."""
import hmac, os, secrets, smtplib, ssl, threading, time
from email.message import EmailMessage

CODE_SECONDS = 600                  # a code works for 10 minutes
CODE_TRIES = 5
RESEND_SECONDS = 60
SENDS_PER_HOUR = 5
LOGIN_TRIES = 5
LOCK_SECONDS = 900

lock = threading.Lock()
codes = {}                          # (purpose, email) -> pending code
sends = {}                          # email -> times a code was requested
failures = {}                       # user -> (wrong passwords, time of the last one)
resets = {}                         # reset token -> (email, expiry)


class Limit(Exception):
    pass


def mail_ready():
    return bool(os.getenv("SMTP_USER") and os.getenv("SMTP_PASSWORD"))


def send(email, code, purpose):
    msg = EmailMessage()
    msg["Subject"] = f"Your GraphRAG code: {code}"
    msg["From"] = os.getenv("SMTP_USER")
    msg["To"] = email
    msg.set_content(f"Your code to {purpose} is {code}. It works for 10 minutes.\n"
                    "If you did not ask for it, ignore this email.")
    host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    port = int(os.getenv("SMTP_PORT", "587"))
    cls = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
    with cls(host, port, timeout=20) as s:
        if port != 465:
            s.starttls(context=ssl.create_default_context())   # encrypt before logging in
        s.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD"))
        s.send_message(msg)


def new_code(purpose, email, data=None):
    now = time.time()
    with lock:
        recent = [t for t in sends.get(email, []) if now - t < 3600]
        if recent and now - recent[-1] < RESEND_SECONDS:
            raise Limit("Wait a minute before asking for another code.")
        if len(recent) >= SENDS_PER_HOUR:
            raise Limit("Too many codes. Try again in an hour.")
        sends[email] = recent + [now]
        code = f"{secrets.randbelow(10**6):06d}"
        codes[(purpose, email)] = {"code": code, "until": now + CODE_SECONDS,
                                   "tries": 0, "data": data}
    return code


def check_code(purpose, email, code):
    """Return the pending entry if the code is right (usable once), else None."""
    with lock:
        item = codes.get((purpose, email))
        if not item or item["until"] < time.time() or item["tries"] >= CODE_TRIES:
            return None
        item["tries"] += 1
        if not hmac.compare_digest(item["code"].encode(), code.strip().encode()):
            return None
        return codes.pop((purpose, email))


def login_attempt(user):
    """Count the attempt before checking it, so parallel guesses cannot slip through."""
    with lock:
        count, last = failures.get(user, (0, 0))
        if time.time() - last > LOCK_SECONDS:
            count = 0
        if count >= LOGIN_TRIES:
            raise Limit("Too many wrong passwords. Wait 15 minutes or use Forgot password.")
        failures[user] = (count + 1, time.time())


def login_ok(user):
    with lock:
        failures.pop(user, None)


def reset_token(email):
    token = secrets.token_urlsafe(32)
    resets[token] = (email, time.time() + CODE_SECONDS)
    return token


def use_reset_token(token):
    item = resets.pop(token, None)
    return item[0] if item and item[1] > time.time() else None
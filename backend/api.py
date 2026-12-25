"""FastAPI backend. Run from the project root:  uvicorn api:app --app-dir backend"""
import secrets, sys, threading, time, uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

import auth as codes
import db
import litellm
import llm
from config import ANSWER_MODEL
from pipeline import add_document, delete_document, answer

LIMIT_MESSAGE = ("Gemini usage limit reached. Wait a minute and try again. "
                 "If it still fails, today's limit may be used up.")
llm.MAX_TRIES = 3                      # report an error instead of waiting forever
llm.CACHE = False                      # never save document data in llm_cache.db
MAX_BYTES = 20 * 1024 * 1024
SESSION_SECONDS = 12 * 3600

app = FastAPI(title="GraphRAG API")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"],
                   allow_methods=["*"], allow_headers=["*"])

sessions = {}                          # token -> (user, expiry). Restarting logs everyone out.
jobs = {}                              # upload id -> progress
upload_lock = threading.Lock()         # one upload at a time (free API limits)
ask_lock = threading.Lock()
cancelled = set()                      # (user, request id) of stopped questions
bearer = HTTPBearer(auto_error=False)     # adds the Authorize button on /docs


class Credentials(BaseModel):
    email: str
    password: str


class Signup(Credentials):
    confirm: str
    name: str = ""


class Password(BaseModel):
    password: str


class DeleteCode(BaseModel):
    code: str


class Email(BaseModel):
    email: str


class Code(Email):
    code: str


class Reset(BaseModel):
    token: str
    password: str
    confirm: str


class NewName(BaseModel):
    name: str


class Question(BaseModel):
    question: str
    request_id: str = ""


def _name(value):
    value = value.strip()
    return value.lower() if "@" in value else value      # old usernames still work


def current_user(auth: HTTPAuthorizationCredentials = Depends(bearer)):
    session = sessions.get(auth.credentials) if auth else None
    if not session or session[1] < time.time():
        raise HTTPException(401, "Please log in.")
    return session[0]


def own_chat(chat_id: str, user: str = Depends(current_user)):
    if chat_id not in dict(db.chats(user)):              # never reveal others' chats
        raise HTTPException(404, "Chat not found.")
    return chat_id


@app.exception_handler(codes.Limit)
def too_many(_, error):
    return JSONResponse({"detail": str(error)}, status_code=429)


def _check_password(password, confirm):
    if not 8 <= len(password) <= 128:
        raise HTTPException(400, "Password must be 8 to 128 characters.")
    if password != confirm:
        raise HTTPException(400, "The two passwords do not match.")


def _need_mail():
    if not codes.mail_ready():
        raise HTTPException(503, "Email is not set up. Add SMTP_USER and SMTP_PASSWORD to .env.")


def _send(email, code, purpose):
    try:
        codes.send(email, code, purpose)
        return True
    except Exception as e:
        print(f"Email failed: {e!r}")
        return False


@app.post("/api/signup")
def signup(body: Signup):
    email = body.email.strip().lower()
    if not db.valid_email(email):
        raise HTTPException(400, "Enter a valid email address.")
    _check_password(body.password, body.confirm)
    if db.exists(email):
        raise HTTPException(400, "This email already has an account. Sign in or use Forgot password.")
    _need_mail()
    pending = (*db.make_password(body.password), body.name.strip()[:50])
    code = codes.new_code("signup", email, pending)
    if not _send(email, code, "create your account"):
        raise HTTPException(502, "Could not send the email. Check the backend terminal.")
    return {"ok": True}


@app.post("/api/signup/verify", status_code=201)
def verify_signup(body: Code):
    email = body.email.strip().lower()
    item = codes.check_code("signup", email, body.code)
    if not item or not db.create_user(email, *item["data"]):
        raise HTTPException(400, "Wrong or expired code.")
    return {"ok": True}


@app.post("/api/forgot")
def forgot(body: Email):
    email = body.email.strip().lower()
    if not db.valid_email(email):
        raise HTTPException(400, "Enter a valid email address.")
    _need_mail()
    code = codes.new_code("reset", email)      # same limits whether or not the account exists
    if db.exists(email):                       # sent in the background: same reply time
        threading.Thread(target=_send, args=(email, code, "reset your password"), daemon=True).start()
    return {"ok": True}


@app.post("/api/forgot/verify")
def verify_forgot(body: Code):
    email = body.email.strip().lower()
    if not codes.check_code("reset", email, body.code) or not db.exists(email):
        raise HTTPException(400, "Wrong or expired code.")
    return {"token": codes.reset_token(email)}


@app.post("/api/forgot/reset")
def reset_password(body: Reset):
    _check_password(body.password, body.confirm)
    email = codes.use_reset_token(body.token)
    if not email:
        raise HTTPException(400, "This reset has expired. Ask for a new code.")
    db.set_password(email, body.password)
    for token, (user, _) in list(sessions.items()):     # log out everywhere
        if user == email:
            sessions.pop(token, None)
    codes.login_ok(email)
    return {"ok": True}


@app.post("/api/login")
def login(body: Credentials):
    user = _name(body.email)
    codes.login_attempt(user)
    if not db.login(user, body.password):
        time.sleep(1)
        raise HTTPException(401, "Wrong email or password.")
    codes.login_ok(user)
    token = secrets.token_urlsafe(32)
    sessions[token] = (user, time.time() + SESSION_SECONDS)
    return {"token": token, "user": user, "name": db.get_name(user)}


@app.patch("/api/me")
def update_me(body: NewName, user: str = Depends(current_user)):
    name = body.name.strip()
    if not name or len(name) > 50:
        raise HTTPException(400, "Name must be 1 to 50 characters.")
    db.set_name(user, name)
    return {"name": name}


@app.post("/api/me/delete/code")
def delete_code(body: Password, user: str = Depends(current_user)):
    codes.login_attempt(user)                    # same limit as sign-in
    if not db.login(user, body.password):
        raise HTTPException(400, "Wrong password.")
    codes.login_ok(user)
    if not db.valid_email(user):
        raise HTTPException(400, "This account has no email address for a code.")
    _need_mail()
    code = codes.new_code("delete", user)
    if not _send(user, code, "delete your account"):
        raise HTTPException(502, "Could not send the email. Check the backend terminal.")
    return {"ok": True}


@app.post("/api/me/delete")
def delete_account(body: DeleteCode, user: str = Depends(current_user)):
    if any(j["user"] == user and j["status"] in ("waiting", "processing") for j in jobs.values()):
        raise HTTPException(409, "A document is still being read. Try again when it finishes.")
    if not codes.check_code("delete", user, body.code):
        raise HTTPException(400, "Wrong or expired code.")
    with ask_lock:                               # no answer is being written meanwhile
        for chat_id, _ in db.chats(user):
            delete_document(chat_id)
        db.delete_user(user)
    for token, (name, _) in list(sessions.items()):
        if name == user:
            sessions.pop(token, None)
    return {"ok": True}


@app.post("/api/logout")
def logout(auth: HTTPAuthorizationCredentials = Depends(bearer)):
    if auth:
        sessions.pop(auth.credentials, None)
    return {"ok": True}


@app.get("/api/chats")
def list_chats(user: str = Depends(current_user)):
    return [{"id": cid, "name": name} for cid, name in db.chats(user)]


def _process(job_id, data, name, user):
    job = jobs[job_id]

    def log(message):
        job["message"] = message

    with upload_lock:
        job["status"] = "processing"
        try:
            add_document(data, name, job_id, log=log)
            try:
                db.new_chat(job_id, user, name)
            except Exception:
                delete_document(job_id)                  # no orphaned data
                raise
            job["status"] = "done"
        except litellm.RateLimitError as e:
            print(f"Upload hit the Gemini limit: {e!r}")
            job.update(status="failed", message=LIMIT_MESSAGE)
        except Exception as e:
            job.update(status="failed", message=str(e))


@app.post("/api/chats", status_code=202)
def upload(file: UploadFile = File(...), user: str = Depends(current_user)):
    name = Path(file.filename or "").name
    if Path(name).suffix.lower() not in {".pdf", ".txt", ".md"}:
        raise HTTPException(400, "Upload a PDF, TXT or MD file.")
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File is larger than 20 MB.")
    job_id = uuid.uuid4().hex[:12]                       # becomes the chat id
    jobs[job_id] = {"user": user, "status": "waiting", "message": "Waiting to start..."}
    threading.Thread(target=_process, args=(job_id, data, name, user), daemon=True).start()
    return {"id": job_id}


@app.get("/api/uploads/{job_id}")
def upload_status(job_id: str, user: str = Depends(current_user)):
    job = jobs.get(job_id)
    if not job or job["user"] != user:
        raise HTTPException(404, "Upload not found.")
    return {"status": job["status"], "message": job["message"]}


@app.get("/api/chats/{chat_id}/messages")
def get_messages(chat_id: str = Depends(own_chat)):
    return [{"role": r, "text": t, "sources": s} for r, t, s in db.messages(chat_id)]


@app.post("/api/cancel/{request_id}")
def cancel(request_id: str, user: str = Depends(current_user)):
    cancelled.add((user, request_id))
    return {"ok": True}


def _standalone(chat_id, question):
    """Rewrite a follow-up so it makes sense without the earlier messages."""
    history = db.messages(chat_id)[-4:]
    if not history:
        return question
    talk = "\n".join(f"{role}: {text[:600]}" for role, text, _ in history)
    prompt = ("Rewrite the last question so it is clear on its own, using the conversation "
              "only to replace words such as 'it', 'they' or 'that'. If it is already clear, "
              "repeat it unchanged. Reply with the question only.\n\n"
              f"Conversation:\n{talk}\n\nLast question: {question}")
    try:
        return llm.ask(ANSWER_MODEL, prompt, max_tokens=256)["text"].strip() or question
    except litellm.RateLimitError:
        raise                                    # do not spend more requests
    except Exception as e:
        print(f"Follow-up rewrite failed: {e!r}")
        return question


@app.post("/api/chats/{chat_id}/ask")
def ask(body: Question, chat_id: str = Depends(own_chat), user: str = Depends(current_user)):
    question = body.question.strip()
    if not question or len(question) > 1000:
        raise HTTPException(400, "Ask a question of up to 1000 characters.")
    stop_key = (user, body.request_id)
    try:
        with ask_lock:
            if stop_key in cancelled:                    # stopped while waiting
                raise HTTPException(409, "Stopped.")
            text, chunks = answer(chat_id, _standalone(chat_id, question), "graph")
    except HTTPException:
        raise
    except litellm.RateLimitError as e:
        print(f"Answer hit the Gemini limit: {e!r}")
        raise HTTPException(429, LIMIT_MESSAGE)
    except Exception as e:
        print(f"Answer failed: {e!r}")
        raise HTTPException(502, "Could not answer. Check the backend terminal and try again.")
    if stop_key in cancelled:                            # stopped: do not save
        raise HTTPException(409, "Stopped.")
    sources = [{**c, "mode": "graph"} for c in chunks]
    db.add_message(chat_id, "user", question)
    db.add_message(chat_id, "assistant", text, sources)
    return {"graph": {"text": text, "sources": sources}}


@app.patch("/api/chats/{chat_id}")
def rename_chat(body: NewName, chat_id: str = Depends(own_chat), user: str = Depends(current_user)):
    name = body.name.strip()
    if not name or len(name) > 100:
        raise HTTPException(400, "Name must be 1 to 100 characters.")
    db.rename_chat(chat_id, user, name)
    return {"ok": True}


@app.delete("/api/chats/{chat_id}")
def remove_chat(chat_id: str = Depends(own_chat), user: str = Depends(current_user)):
    delete_document(chat_id)
    db.delete_chat(chat_id, user)
    return {"ok": True}

"""FastAPI backend. Run from the project root:  uvicorn api:app --app-dir backend"""
import secrets, sys, threading, time, uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import db
import llm
from pipeline import add_document, delete_document, answer

llm.MAX_TRIES = 3                      # report an error instead of waiting forever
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
    name: str = ""                     # used only at signup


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


@app.post("/api/signup", status_code=201)
def signup(body: Credentials):
    if not db.signup(body.email, body.password, body.name[:50]):
        raise HTTPException(400, "Invalid email, email already used, or password under 8 characters.")
    return {"ok": True}


@app.post("/api/login")
def login(body: Credentials):
    user = _name(body.email)
    if not db.login(user, body.password):
        time.sleep(1)                                    # slows password guessing
        raise HTTPException(401, "Wrong email or password.")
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
            text, chunks = answer(chat_id, question, "graph")
    except HTTPException:
        raise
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

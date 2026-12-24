# GraphRAG Bench

Ask questions about your own PDF, TXT or MD files using vector search plus entity graph links.
FastAPI backend (`backend/`), React frontend (`frontend/`), pipeline and benchmarks (`src/`, `eval/`).

## Setup (from the project root)

1. Start Qdrant (port 6333) and Neo4j (port 7687). With Docker, for example:
   `docker run -d -p 6333:6333 qdrant/qdrant` and
   `docker run -d -p 7687:7687 -e NEO4J_AUTH=neo4j/yourpassword neo4j:5`
2. `python -m venv .venv`, then `.venv\Scripts\activate`
3. `pip install -r requirements.txt` and `python -m spacy download en_core_web_sm`
4. Copy `.env.example` to `.env` and fill it in. For Gmail, `SMTP_PASSWORD` is an App Password
   (needs 2-Step Verification), not your normal password.

## Run

- Backend: `uvicorn api:app --app-dir backend`
- Frontend, in a second terminal: `cd frontend`, `npm install`, `npm run dev`
- Open http://localhost:5173

## Accounts

Signup and password reset use a 6-digit email code (10 minutes, 5 tries). Five wrong passwords
lock sign-in for 15 minutes. Pending codes, locks and sessions are kept in memory.

## Limits

- Each question reads at most 9 passages, so summaries of long documents are partial.
- Scanned PDF pages are not searchable.
- Questions and retrieved passages are sent to the Gemini API.
- Chats and source passages are stored locally in `app.db`; document text is stored in Qdrant.

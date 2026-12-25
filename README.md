<div align="center">

# GraphRAG Bench

**When does a knowledge graph actually improve retrieval? I built both, and measured it.**

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?logo=react&logoColor=61DAFB)
![Neo4j](https://img.shields.io/badge/Neo4j-4581C3?logo=neo4j&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-DC244C?logo=qdrant&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-8E75B2?logo=googlegemini&logoColor=white)

[Findings](#key-findings) · [Architecture](#architecture) · [Results](#results) · [Run it](#setup)

</div>

---

## The problem

Vector search finds text that *looks like* the question. Multi-hop questions often need a second paragraph that doesn't look like it at all, and is only connected through a shared person, place or thing.

This project tests whether **linking paragraphs through named entities** recovers that missing evidence, and ships the idea as a full-stack document Q&A app.

## Key findings

| | Finding | Evidence |
|---|---|---|
| ✅ | The graph found more complete evidence on 2WikiMultihopQA | **63.3% vs 53.3%**, 150 questions, p < 0.001 |
| ➖ | It made no meaningful difference on HotpotQA | 94.8% vs 94.0%, 250 questions, p = 0.63 |
| ⚠️ | Better retrieval did not clearly give better answers | 56.0% vs 53.3% exact match, p = 0.34 |

**Takeaway:** a graph can help when vector search misses linked evidence, but retrieval gains have to be checked against answer quality, not assumed to carry over.

## Architecture

```mermaid
flowchart LR
    subgraph Index["Indexing"]
        D[PDF / TXT / MD] --> C[Chunks]
        C --> E[Gemini embeddings] --> Q[(Qdrant)]
        C --> S[spaCy entities] --> N[(Neo4j)]
    end
    subgraph Ask["Answering"]
        U[Question] --> V[Vector search]
        V --> G[Graph expansion]
        G --> L[Gemini answer with sources]
    end
    Q --> V
    N --> G
```

### Design decisions

| Decision | Why |
|---|---|
| spaCy for entities, not an LLM | Builds the graph locally, with no model API calls |
| Ignore entities linked to more than 30 paragraphs | Very common names would connect unrelated text |
| Rank graph neighbours by similarity to the question | A shared name alone does not make a paragraph relevant |
| Compare at equal paragraph count | Stops the graph winning just by reading more |
| 180-word chunks with 30 words of overlap | Keeps sentences near a boundary in context |
| Rewrite follow-up questions | "What did he do there?" can't be searched as written |

## Results

"Found" means **every paragraph needed to answer the question was retrieved**. In each comparison, both methods received the same number of paragraphs for each question.

### Retrieval

| Dataset | Questions | Vector + graph | Vector only |
|---|---|---|---|
| 2WikiMultihopQA | 150 | **63.3%** (95) | 53.3% (80) |
| HotpotQA (distractor) | 250 | 94.8% (237) | 94.0% (235) |

- **2WikiMultihopQA:** only the graph method succeeded on 16 questions, only vector search on 1 (exact sign test, p < 0.001).
- **HotpotQA:** no meaningful difference (3 against 1, p = 0.63).

| 2WikiMultihopQA question type | Questions | Vector + graph | Vector only |
|---|---|---|---|
| Compositional | 57 | 68.4% | 52.6% |
| Bridge comparison | 43 | 20.9% | 7.0% |
| Comparison | 31 | 100% | 100% |
| Inference | 19 | 84.2% | 84.2% |

### Reading the results

- The gain came from **compositional** and **bridge comparison** questions.
- **Comparison** questions were already at 100% for both methods, so there was nothing to gain. A likely reason is that these questions name both things being compared.

### Answers (same 150 2WikiMultihopQA questions)

| Metric | Vector + graph | Vector only |
|---|---|---|
| Exact match | 56.0% | 53.3% |
| F1 | 59.9% | 55.8% |
| Contains the answer | 62.7% | 58.0% |

On exact match, only the graph method was right on 7 questions and only vector search on 3 (p = 0.34), which could easily be chance.

A smaller HotpotQA answer test (100 questions) with 8 paragraphs also showed no difference in exact match (53% each).

### What the numbers do not show

- They do not show that a graph is better in general. The gain appeared on one of the two datasets.
- In the benchmark, paragraph titles are added to the graph as entities. The web app has no such titles, so **these results do not describe the app's accuracy**.
- Each dataset was tested as one sample with one random seed.

Paragraph picks per question:

| | Vector picks | Added through the graph |
|---|---|---|
| Benchmark | 3 | up to 3 |
| Web app | 5 | up to 4 |

## The application

**Document Q&A**
- One PDF, TXT or MD file (up to 20 MB) per chat, with upload progress that survives a refresh
- Answers list the passages read, their page ranges, and which were added by the graph
- Follow-up questions; answers keep running when you switch chats
- Clear message when the Gemini usage limit is reached

**Accounts and security**
- Email one-time codes for signup, password reset and account deletion
- Codes expire in 10 minutes, allow 5 tries and have resend limits
- Passwords stored as salted PBKDF2-SHA256 hashes (200,000 iterations)
- 15-minute lockout after 5 wrong passwords; a password reset ends old sessions
- Each user can open only their own chats

## Setup

You need Python, Node.js, Docker and a Gemini API key. The project was built on Windows with Python 3.13.

```bash
git clone https://github.com/muskan021mk-source/graphrag-bench.git
cd graphrag-bench
```

Copy `.env.example` to `.env` and fill it in:

| Name | Value |
|---|---|
| `GEMINI_API_KEY` | Your Gemini API key |
| `NEO4J_PASSWORD` | A password you choose (at least 8 characters) |
| `SMTP_USER` | Gmail address that sends the codes |
| `SMTP_PASSWORD` | A Gmail [App Password](https://myaccount.google.com/apppasswords), without spaces |

Start the databases and install the backend:

```powershell
docker compose up -d
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

On Linux or macOS, activate with `source .venv/bin/activate` and remove the `pywin32` line from `requirements.txt` first.

## Run

Backend, from the project root:

```bash
uvicorn api:app --app-dir backend
```

Frontend, in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

## Reproduce the benchmark

Run from the project root with the databases started.

```bash
python eval/wiki_test.py       # 2WikiMultihopQA retrieval
python eval/wiki_answers.py    # 2WikiMultihopQA answers (run after wiki_test.py)
python eval/big_test.py        # HotpotQA retrieval
```

These download public datasets and call the Gemini API, so usage limits apply. `wiki_test.py` and `big_test.py` rebuild their own collections and **overwrite their files in `results/`**. `wiki_answers.py` skips questions already saved in `results/wiki_answers.json`, so move that file first for a fresh run.

## Project layout

| Folder | Contents |
|---|---|
| `backend/` | API, accounts and email codes |
| `frontend/` | React app |
| `src/` | Retrieval pipeline, graph building, model calls |
| `eval/` | Benchmark scripts |
| `results/` | Saved benchmark output |
| `data/` | HotpotQA sample used in the 100-question tests |

## Limitations

- Each question reads at most 9 passages, so summaries and long lists can be incomplete.
- Scanned PDF pages are not searchable.
- Answers, including calculations, can be wrong. Check the listed passages.
- Uploads are processed one at a time, and so are answers.
- Login sessions and pending codes are kept in memory, so a backend restart clears them.
- Built to run locally. It has not been hardened for public hosting.
- Document text and questions are sent to the Gemini API. Chats are stored unencrypted in `app.db`.

## Next steps

- Analyse the questions where all evidence was found but the answer was still wrong
- Repeat the benchmark across more samples and seeds
- Add automated tests for the account flows
- Test the app's graph retrieval against vector-only on real documents

## Author

**Muskan**, B.Tech Information Technology, IIIT Una · [GitHub](https://github.com/muskan021mk-source) · [LinkedIn](https://linkedin.com/in/muskan-59a72b326)
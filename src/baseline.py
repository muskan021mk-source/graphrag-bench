import json
from qdrant_client import QdrantClient
from config import QDRANT_URL, ANSWER_MODEL
from llm import ask, embed

client = QdrantClient(url=QDRANT_URL, timeout=60, check_compatibility=False)

def retrieve(question, k=5):
    vec = embed([question])[0]
    hits = client.query_points("chunks", query=vec, limit=k).points
    return [{"title": h.payload["title"], "text": h.payload["text"]} for h in hits]

def answer(question, k=5):
    chunks = retrieve(question, k)
    context = "\n\n".join(f'[{c["title"]}] {c["text"]}' for c in chunks)
    prompt = (
        "Answer the question using only the context below. "
        "Reply with a short answer only (a few words, no explanation). "
        "If the context is not enough, reply: unknown.\n\n"
        f"Context:\n{context}\n\nQuestion: {question}\nAnswer:"
    )
    out = ask(ANSWER_MODEL, prompt)
    return out["text"].strip(), chunks, out["model"]

if __name__ == "__main__":
    questions = json.load(open("data/questions.json"))
    for q in questions[:3]:
        pred, chunks, model = answer(q["question"])
        print("Q:", q["question"])
        print("Correct:", q["answer"], "| Predicted:", pred)
        print("Needed:", q["supporting"])
        print("Retrieved:", [c["title"] for c in chunks])
        print("Model:", model, "\n")
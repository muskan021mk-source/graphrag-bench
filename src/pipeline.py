import hashlib, io, re
import spacy
from pypdf import PdfReader
from neo4j import GraphDatabase
from qdrant_client import QdrantClient
from qdrant_client.models import (VectorParams, Distance, PointStruct,
                                  Filter, FieldCondition, MatchAny)
from config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, QDRANT_URL, ANSWER_MODEL
from llm import embed, ask
from baseline import build_prompt

# Same settings as the 2Wiki test (all types except dates and numbers, degree up to 30),
# plus one extra filter, ok(), that removes fragments from messy PDFs.
SKIP = {"DATE", "TIME", "CARDINAL", "ORDINAL", "PERCENT", "QUANTITY", "MONEY"}
MIN_DEG, MAX_DEG = 1, 30

nlp = spacy.load("en_core_web_sm")
client = QdrantClient(url=QDRANT_URL, timeout=120, check_compatibility=False)
driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))


def key(s):
    return " ".join(str(s).lower().split())


def ok(name):
    """Keep only things that look like real names, not table fragments."""
    words = name.split()
    return (len(name) >= 4
            and len(words) <= 4
            and re.fullmatch(r"[A-Za-z0-9 .'&\-]+", name) is not None
            and name[0].isupper())


def read_text(data: bytes, name: str) -> str:
    if name.lower().endswith(".pdf"):
        return "\n\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages)
    return data.decode("utf-8", errors="ignore")


def chunk_text(text, size=180, overlap=30):
    text = re.sub(r"[ \t]+", " ", text)
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if len(p.split()) >= 5]
    chunks, cur = [], []
    for p in paras:
        cur += p.split()
        while len(cur) >= size:
            chunks.append(" ".join(cur[:size]))
            cur = cur[size - overlap:]
    if len(cur) >= 20:
        chunks.append(" ".join(cur))
    return chunks


def add_document(data: bytes, name: str, log=print):
    doc_id = hashlib.sha1(data).hexdigest()[:10]
    coll = f"doc_{doc_id}"
    if client.collection_exists(coll):
        log("Document already indexed.")
        return doc_id
    chunks = chunk_text(read_text(data, name))
    if not chunks:
        raise ValueError("No readable text found (a scanned PDF needs OCR).")
    log(f"Split into {len(chunks)} chunks. Embedding (this is the slow step)...")
    vectors = embed([f"{name}: {c}" for c in chunks])
    client.create_collection(coll, vectors_config=VectorParams(
        size=len(vectors[0]), distance=Distance.COSINE))
    client.upsert(coll, points=[
        PointStruct(id=i, vector=v, payload={"cid": i, "text": chunks[i]})
        for i, v in enumerate(vectors)])
    log("Vector index ready. Building the graph...")

    rows = []
    for i, doc in enumerate(nlp.pipe(chunks, batch_size=32)):
        ents = {key(e.text) for e in doc.ents if e.label_ not in SKIP and ok(e.text)}
        rows.append({"id": f"{doc_id}:{i}", "ents": [f"{doc_id}:{k}" for k in ents]})
    with driver.session() as s:
        for i in range(0, len(rows), 50):
            s.run("""UNWIND $rows AS r
                     MERGE (c:DocChunk {id: r.id})
                     WITH c, r UNWIND r.ents AS k
                     MERGE (e:DocEntity {key: k})
                     MERGE (c)-[:MENTIONS]->(e)""", rows=rows[i:i + 50])
    log("Graph ready.")
    return doc_id


def _search(coll, vec, limit, only=None):
    flt = Filter(must=[FieldCondition(key="cid", match=MatchAny(any=only))]) if only else None
    return client.query_points(coll, query=vec, limit=limit, query_filter=flt,
                               with_payload=True).points


def retrieve(doc_id, question, mode="graph", k=3, extra=3):
    coll = f"doc_{doc_id}"
    vec = embed([question])[0]
    base = _search(coll, vec, k)
    out = [{"cid": h.payload["cid"], "text": h.payload["text"], "via": "vector"} for h in base]
    if mode == "graph":
        ids = [f"{doc_id}:{c['cid']}" for c in out]
        with driver.session() as s:
            cand = [int(r["id"].split(":")[1]) for r in s.run("""
                MATCH (c:DocChunk)-[:MENTIONS]->(e:DocEntity)<-[:MENTIONS]-(n:DocChunk)
                WHERE c.id IN $ids AND NOT n.id IN $ids
                WITH e, n, COUNT { (e)<-[:MENTIONS]-() } AS deg
                WHERE deg >= $mind AND deg <= $maxd
                RETURN DISTINCT n.id AS id""", ids=ids, mind=MIN_DEG, maxd=MAX_DEG)]
        if cand:
            out += [{"cid": h.payload["cid"], "text": h.payload["text"], "via": "graph link"}
                    for h in _search(coll, vec, extra, only=cand)]
    else:   # vector mode gets the same number of chunks, so the comparison is fair
        out = [{"cid": h.payload["cid"], "text": h.payload["text"], "via": "vector"}
               for h in _search(coll, vec, k + extra)]
    return out


def answer(doc_id, question, mode="graph"):
    chunks = retrieve(doc_id, question, mode)
    prompt_chunks = [{"title": f"Section {c['cid'] + 1}", "text": c["text"]} for c in chunks]
    out = ask(ANSWER_MODEL, build_prompt(question, prompt_chunks), max_tokens=1024)
    return out["text"].strip(), chunks


def graph_edges(doc_id, cids):
    """Chunk-entity links among the retrieved chunks (shared entities only)."""
    ids = [f"{doc_id}:{c}" for c in cids]
    with driver.session() as s:
        res = s.run("""MATCH (c:DocChunk)-[:MENTIONS]->(e:DocEntity)
                       WHERE c.id IN $ids
                       WITH c, e, COUNT { (e)<-[:MENTIONS]-() } AS deg
                       WHERE deg >= 2 AND deg <= $maxd
                       RETURN c.id AS cid, e.key AS ekey""", ids=ids, maxd=MAX_DEG)
        return [(int(r["cid"].split(":")[1]), r["ekey"].split(":", 1)[1]) for r in res] 
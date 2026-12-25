import io, re, unicodedata
import spacy
from pypdf import PdfReader
from neo4j import GraphDatabase
from qdrant_client import QdrantClient
from qdrant_client.models import (VectorParams, Distance, PointStruct,
                                  Filter, FieldCondition, MatchAny)
from config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, QDRANT_URL, ANSWER_MODEL
from llm import embed, ask

# Graph rules like the 2Wiki test (no dates or numbers, degree up to 30), but the app
# has no title links, uses 180-word chunks and filters names with ok().
SKIP = {"DATE", "TIME", "CARDINAL", "ORDINAL", "PERCENT", "QUANTITY", "MONEY"}
MAX_DEG = 30

nlp = spacy.load("en_core_web_sm")
client = QdrantClient(url=QDRANT_URL, timeout=120, check_compatibility=False)
driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

# Unique constraints also create indexes, so uploads stay fast as data grows.
with driver.session() as s:
    for label, prop in (("DocChunk", "id"), ("DocEntity", "key")):
        s.run(f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{label}) "
              f"REQUIRE n.{prop} IS UNIQUE").consume()


def key(s):
    return " ".join(str(s).lower().split())


def clean(name):
    """Normalise a name so 'The Beatles' and 'Beatles' become one node."""
    name = unicodedata.normalize("NFC", name).replace("’", "'").strip()
    name = re.sub(r"^(the|a|an)\s+", "", name, flags=re.I)
    return re.sub(r"'s$", "", name)


def ok(name):
    """Keep only things that look like real names, not table fragments."""
    long_enough = len(name) >= 4 or (len(name) >= 2 and name.isupper())
    return (long_enough and len(name.split()) <= 4
            and re.fullmatch(r"(?:[^\W_]|[ .'&\-])+", name) is not None
            and name[0].isupper())


# Matches course headers such as "Course Code ITMC205 / Course Title Operating Systems".
# Files without them are simply labelled by page number.
HEADER = re.compile(r"Course\s+Code\s+([A-Z]{4}\w{3})\s+Course\s+Title\s+([^\n]+)")


def read_pages(data, name):
    if name.lower().endswith(".pdf"):
        return [p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages]
    return [data.decode("utf-8-sig", errors="ignore")]


def make_chunks(pages, size=180, overlap=30):
    """Return (label, text) pairs. A chunk never crosses into the next course."""
    sections = [("", [])]                    # (course, [(word, page number)])
    for number, text in enumerate(pages, 1):
        pos = 0
        for m in HEADER.finditer(text):
            sections[-1][1].extend((w, number) for w in text[pos:m.start()].split())
            sections.append((f"{m[1]} {m[2].strip()}", []))
            pos = m.start()
        sections[-1][1].extend((w, number) for w in text[pos:].split())

    chunks = []
    for course, words in sections:
        for start in range(0, len(words), size - overlap):
            part = words[start:start + size]
            first, last = part[0][1], part[-1][1]
            label = (f"page {first}" if first == last else f"pages {first}-{last}") + (f", course {course}" if course else "")
            chunks.append((label, " ".join(w for w, _ in part)))
            if start + size >= len(words):
                break
    return chunks


def add_document(data, name, doc_id, log=print):
    """Index one file under its own doc_id (one per chat)."""
    pages = read_pages(data, name)
    if sum(len(p.split()) for p in pages) < 20:
        raise ValueError("Not enough readable text (under 20 words, or a scanned PDF).")
    empty = [n for n, p in enumerate(pages, 1) if not p.strip()]
    if empty:
        log(f"Warning: no text found on pages {empty}. Scanned pages are not searchable.")
    pairs = make_chunks(pages)
    bodies = [body for _, body in pairs]                   # used for the graph
    chunks = [f"({label}) {body}" for label, body in pairs]  # searched and shown
    log(f"Split into {len(chunks)} chunks. Embedding (this is the slow step)...")
    vectors = []
    for i in range(0, len(chunks), 20):
        vectors += embed([f"{name}: {c}" for c in chunks[i:i + 20]])
    coll = f"doc_{doc_id}"
    try:
        client.create_collection(coll, vectors_config=VectorParams(
            size=len(vectors[0]), distance=Distance.COSINE))
        for i in range(0, len(chunks), 50):
            client.upsert(coll, points=[
                PointStruct(id=j, vector=vectors[j], payload={"cid": j, "text": chunks[j]})
                for j in range(i, min(i + 50, len(chunks)))])
        log("Vector index ready. Building the graph...")
        rows = []
        for i, doc in enumerate(nlp.pipe(bodies, batch_size=32)):
            names = [clean(e.text) for e in doc.ents if e.label_ not in SKIP]
            ents = {key(n) for n in names if ok(n)}
            rows.append({"id": f"{doc_id}:{i}", "ents": [f"{doc_id}:{k}" for k in ents]})
        with driver.session() as s:
            for i in range(0, len(rows), 50):
                s.run("""UNWIND $rows AS r
                         MERGE (c:DocChunk {id: r.id})
                         WITH c, r UNWIND r.ents AS k
                         MERGE (e:DocEntity {key: k})
                         MERGE (c)-[:MENTIONS]->(e)""", rows=rows[i:i + 50]).consume()
    except BaseException:          # never leave a half-built document behind
        delete_document(doc_id)
        raise
    log("Graph ready.")


def delete_document(doc_id):
    coll = f"doc_{doc_id}"
    if client.collection_exists(coll):
        client.delete_collection(coll)
    with driver.session() as s:
        s.run("""MATCH (n) WHERE (n:DocChunk AND n.id STARTS WITH $p)
                             OR (n:DocEntity AND n.key STARTS WITH $p)
                 DETACH DELETE n""", p=f"{doc_id}:").consume()


def _search(coll, vec, limit, only=None):
    flt = Filter(must=[FieldCondition(key="cid", match=MatchAny(any=only))]) if only else None
    return client.query_points(coll, query=vec, limit=limit, query_filter=flt,
                               with_payload=True).points


def _pack(hits, via):
    return [{"cid": h.payload["cid"], "text": h.payload["text"], "via": via} for h in hits]


def retrieve(doc_id, question, mode="graph", k=5, extra=4):
    coll = f"doc_{doc_id}"
    vec = embed([question])[0]
    out = _pack(_search(coll, vec, k), "vector")
    ids = [f"{doc_id}:{c['cid']}" for c in out]
    with driver.session() as s:
        cand = [int(r["id"].split(":")[1]) for r in s.run("""
            MATCH (c:DocChunk)-[:MENTIONS]->(e:DocEntity)<-[:MENTIONS]-(n:DocChunk)
            WHERE c.id IN $ids AND NOT n.id IN $ids
            WITH e, n, COUNT { (e)<-[:MENTIONS]-() } AS deg
            WHERE deg <= $maxd
            RETURN DISTINCT n.id AS id""", ids=ids, maxd=MAX_DEG)]
    if cand:
        out += _pack(_search(coll, vec, extra, only=cand), "graph link")
    if mode == "vector":           # same number of chunks as graph mode
        out = _pack(_search(coll, vec, len(out)), "vector")
    return out


def app_prompt(question, chunks):
    context = "\n\n".join(f"[{c['title']}] {c['text']}" for c in chunks)
    return ("Answer the question using only the context below.\n"
            "Rules:\n"
            "1. Never use outside knowledge and never guess.\n"
            "2. Check that each fact belongs to the exact course, person or item asked "
            "about. The label in brackets shows the page and sometimes the course.\n"
            "3. Include every part the question asks for and every item of a list.\n"
            "4. If any part is not in the context, say which part you could not find "
            "in the retrieved text.\n"
            "5. Do not give a total, maximum or 'most' unless all the needed figures "
            "are in the context.\n"
            "6. When the context has the figures needed, do the calculation and "
            "state the final result.\n\n"
            f"Context:\n{context}\n\nQuestion: {question}\nAnswer:")


def answer(doc_id, question, mode="graph"):
    chunks = retrieve(doc_id, question, mode)
    prompt_chunks = [{"title": f"Passage {c['cid'] + 1}", "text": c["text"]} for c in chunks]
    out = ask(ANSWER_MODEL, app_prompt(question, prompt_chunks), max_tokens=1024)
    return out["text"].strip(), chunks
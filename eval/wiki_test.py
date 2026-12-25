"""Current graph vs vector search on 2WikiMultihopQA. HotpotQA data is not touched."""
import json, random, sys
sys.path.insert(0, "src")

import spacy
from datasets import load_dataset
from neo4j import GraphDatabase
from qdrant_client import QdrantClient
from qdrant_client.models import (VectorParams, Distance, PointStruct,
                                  Filter, FieldCondition, MatchAny)
from config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, QDRANT_URL, SEED
from llm import embed

N = 150
COLLECTION = "chunks_2wiki"
SKIP = {"DATE", "TIME", "CARDINAL", "ORDINAL", "PERCENT", "QUANTITY", "MONEY"}

# 1. Data (same layout as HotpotQA)
ds = load_dataset("framolfese/2WikiMultihopQA", split="validation")
random.seed(SEED)
questions, corpus = [], {}
for i in random.sample(range(len(ds)), N):
    row = ds[i]
    for title, sents in zip(row["context"]["title"], row["context"]["sentences"]):
        corpus[title] = " ".join(sents)
    questions.append({"id": row["id"], "type": row["type"], "question": row["question"],
                      "supporting": sorted(set(row["supporting_facts"]["title"]))})
titles = list(corpus)
print(len(questions), "questions,", len(titles), "paragraphs")

# 2. Embeddings into a new Qdrant collection
texts = [f"{t}: {corpus[t]}" for t in titles]
vectors = []
for i in range(0, len(texts), 20):
    vectors += embed(texts[i:i + 20])
    print(f"embedded {len(vectors)}/{len(texts)}")

client = QdrantClient(url=QDRANT_URL, timeout=120, check_compatibility=False)
if client.collection_exists(COLLECTION):
    client.delete_collection(COLLECTION)
client.create_collection(COLLECTION, vectors_config=VectorParams(
    size=len(vectors[0]), distance=Distance.COSINE))
for i in range(0, len(titles), 50):
    client.upsert(COLLECTION, points=[
        PointStruct(id=j, vector=vectors[j], payload={"title": titles[j]})
        for j in range(i, min(i + 50, len(titles)))])

# 3. Graph, with its own labels (WikiChunk, WikiEntity)
def key(s):
    return " ".join(str(s).lower().split())

nlp = spacy.load("en_core_web_sm")
rows = []
for t, doc in zip(titles, nlp.pipe([f"{t}. {corpus[t]}" for t in titles], batch_size=64)):
    ents = {key(e.text) for e in doc.ents if e.label_ not in SKIP}
    ents.add(key(t))
    rows.append({"title": t, "ents": list(ents)})

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
with driver.session() as s:
    s.run("MATCH (n) WHERE n:WikiChunk OR n:WikiEntity DETACH DELETE n")
    s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (e:WikiEntity) REQUIRE e.key IS UNIQUE")
    s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (c:WikiChunk) REQUIRE c.title IS UNIQUE")
    for i in range(0, len(rows), 50):
        s.run("""UNWIND $rows AS r
                 MERGE (c:WikiChunk {title: r.title})
                 WITH c, r UNWIND r.ents AS k
                 MERGE (e:WikiEntity {key: k})
                 MERGE (c)-[:MENTIONS]->(e)""", rows=rows[i:i + 50])
print("graph built")


def neighbours(found):
    q = """
    MATCH (c:WikiChunk)-[:MENTIONS]->(e:WikiEntity)<-[:MENTIONS]-(n:WikiChunk)
    WHERE c.title IN $titles AND NOT n.title IN $titles
    WITH e, n, COUNT { (e)<-[:MENTIONS]-() } AS deg
    WHERE deg <= 30
    RETURN DISTINCT n.title AS title
    """
    with driver.session() as s:
        return [r["title"] for r in s.run(q, titles=found)]


def search(vec, limit, only=None):
    flt = None
    if only:
        flt = Filter(must=[FieldCondition(key="title", match=MatchAny(any=only))])
    hits = client.query_points(COLLECTION, query=vec, limit=limit,
                               query_filter=flt, with_payload=True).points
    return [h.payload["title"] for h in hits]


# 4. Test: graph (3 + up to 3 linked) against vector with the same number
results = []
for n, row in enumerate(questions, 1):
    vec = embed([row["question"]])[0]
    base = search(vec, 3)
    cand = neighbours(base)
    g = base + (search(vec, 3, only=cand) if cand else [])
    v = search(vec, len(g))
    gold = set(row["supporting"])
    results.append({"id": row["id"], "type": row["type"],
                    "graph": gold <= set(g), "vector": gold <= set(v)})
    if n % 25 == 0:
        print(f"tested {n}/{N}")
driver.close()


def report(name, part):
    print(f"\n{name}: {len(part)} questions")
    print("Graph found all paragraphs: ", sum(r["graph"] for r in part))
    print("Vector found all paragraphs:", sum(r["vector"] for r in part))
    print("Only graph succeeded: ", sum(r["graph"] and not r["vector"] for r in part))
    print("Only vector succeeded:", sum(r["vector"] and not r["graph"] for r in part))


report("ALL", results)
for t in sorted({r["type"] for r in results}):
    report(t, [r for r in results if r["type"] == t])
json.dump(results, open("results/wiki_test.json", "w"), indent=1)
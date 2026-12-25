"""Answer accuracy on the same 150 2WikiMultihopQA questions: graph vs vector.
Run wiki_test.py's data through the answer model. Reads Qdrant and Neo4j, changes neither.
Saves after every question, so it can be stopped and run again."""
import json, math, os, random, sys
sys.path.insert(0, "src")
sys.path.insert(0, "eval")

from datasets import load_dataset
from neo4j import GraphDatabase
from qdrant_client import QdrantClient
from config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, QDRANT_URL, SEED, ANSWER_MODEL
from llm import ask, embed
from baseline import build_prompt
from run_eval import normalize, f1_score, contains

N, COLLECTION, OUT = 150, "chunks_2wiki", "results/wiki_answers.json"

# Same sample as wiki_test.py
ds = load_dataset("framolfese/2WikiMultihopQA", split="validation")
random.seed(SEED)
questions, corpus = [], {}
for i in random.sample(range(len(ds)), N):
    row = ds[i]
    for title, sents in zip(row["context"]["title"], row["context"]["sentences"]):
        corpus[title] = " ".join(sents)
    questions.append({"id": row["id"], "type": row["type"], "question": row["question"],
                      "answer": row["answer"],
                      "supporting": sorted(set(row["supporting_facts"]["title"]))})

client = QdrantClient(url=QDRANT_URL, timeout=120, check_compatibility=False)
driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
with driver.session() as s:
    nodes = s.run("MATCH (c:WikiChunk) RETURN count(c) AS n").single()["n"]
if not client.collection_exists(COLLECTION) or client.count(COLLECTION).count != len(corpus) or nodes != len(corpus):
    raise SystemExit("The wiki collection or graph is missing or incomplete. Stop here and ask before rebuilding.")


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


done = {}
if os.path.exists(OUT):
    done = {r["id"]: r for r in json.load(open(OUT, encoding="utf-8"))}

for n, row in enumerate(questions, 1):
    if row["id"] in done:
        continue
    vec = embed([row["question"]])[0]
    ranked = [h.payload["title"] for h in client.query_points(
        COLLECTION, query=vec, limit=len(corpus), with_payload=True).points]
    base = ranked[:3]
    linked = set(neighbours(base))
    graph = base + [t for t in ranked if t in linked and t not in base][:3]
    vector = ranked[:len(graph)]
    result = {"id": row["id"], "type": row["type"], "question": row["question"], "gold": row["answer"]}
    for name, titles in (("graph", graph), ("vector", vector)):
        titles = sorted(titles, key=ranked.index)      # same order rule for both
        chunks = [{"title": t, "text": corpus[t]} for t in titles]
        out = ask(ANSWER_MODEL, build_prompt(row["question"], chunks))
        pred = out["text"].strip()
        result[name] = {"pred": pred, "model": out["model"], "retrieved": titles,
                        "found": set(row["supporting"]) <= set(titles),
                        "em": int(normalize(pred) == normalize(row["answer"])),
                        "f1": f1_score(pred, row["answer"]),
                        "contains": contains(pred, row["answer"])}
    done[row["id"]] = result
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(list(done.values()), f, indent=1)
    print(f"{n}/{N}  graph={result['graph']['em']}  vector={result['vector']['em']}")
driver.close()


def report(name, rows):
    print(f"\n{name}: {len(rows)} questions")
    for m in ("found", "em", "f1", "contains"):
        g, v = (sum(r[x][m] for r in rows) / len(rows) for x in ("graph", "vector"))
        print(f"  {m:9} graph {g:.1%}   vector {v:.1%}")
    b = sum(r["graph"]["em"] > r["vector"]["em"] for r in rows)
    c = sum(r["vector"]["em"] > r["graph"]["em"] for r in rows)
    p = min(1, 2 * sum(math.comb(b + c, i) for i in range(min(b, c) + 1)) / 2 ** (b + c)) if b + c else 1
    print(f"  only graph exact: {b}   only vector exact: {c}   p = {p:.3g}")


rows = list(done.values())
report("ALL", rows)
for kind in sorted({r["type"] for r in rows}):
    report(kind, [r for r in rows if r["type"] == kind])
import json
import spacy
from neo4j import GraphDatabase
from config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD

SKIP = {"DATE", "TIME", "CARDINAL", "ORDINAL", "PERCENT", "QUANTITY", "MONEY"}
nlp = spacy.load("en_core_web_sm")

def key(s):
    return " ".join(str(s).lower().split())

corpus = json.load(open("data/corpus.json"))
texts = [f'{c["id"]}. {c["text"]}' for c in corpus]

rows = []
for c, doc in zip(corpus, nlp.pipe(texts, batch_size=64)):
    ents = {key(e.text): e.text for e in doc.ents if e.label_ not in SKIP}
    ents[key(c["id"])] = c["id"]          # the chunk's own title is an entity
    rows.append({"title": c["id"], "text": c["text"],
                 "ents": [{"k": k, "n": n} for k, n in ents.items()]})

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
with driver.session() as s:
    s.run("MATCH (n) DETACH DELETE n")
    s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (e:Entity) REQUIRE e.key IS UNIQUE")
    s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (c:Chunk) REQUIRE c.title IS UNIQUE")
    for i in range(0, len(rows), 50):
        s.run("""UNWIND $rows AS r
                 MERGE (c:Chunk {title: r.title}) SET c.text = r.text
                 WITH c, r UNWIND r.ents AS e
                 MERGE (x:Entity {key: e.k}) ON CREATE SET x.name = e.n
                 MERGE (c)-[:MENTIONS]->(x)""", rows=rows[i:i + 50])
    print("chunks:", s.run("MATCH (c:Chunk) RETURN count(c) AS n").single()["n"])
    print("entities:", s.run("MATCH (e:Entity) RETURN count(e) AS n").single()["n"])
driver.close()
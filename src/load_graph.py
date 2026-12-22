import json
from neo4j import GraphDatabase
from config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD

corpus = {c["id"]: c["text"] for c in json.load(open("data/corpus.json"))}
ext = json.load(open("data/extractions.json"))
driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

def key(s):
    return " ".join(str(s).lower().split())

with driver.session() as s:
    s.run("MATCH (n) DETACH DELETE n")
    s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (e:Entity) REQUIRE e.key IS UNIQUE")
    s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (c:Chunk) REQUIRE c.title IS UNIQUE")
    for title, g in ext.items():
        s.run("MERGE (c:Chunk {title:$t}) SET c.text=$x", t=title, x=corpus[title])
        names = {e["name"] for e in g["entities"] if e.get("name")} | {title}
        for name in names:
            s.run("""MERGE (e:Entity {key:$k}) SET e.name=$n
                     WITH e MATCH (c:Chunk {title:$t}) MERGE (c)-[:MENTIONS]->(e)""",
                  k=key(name), n=name, t=title)
        for r in g["relations"]:
            if r.get("source") and r.get("target") and r.get("relation"):
                s.run("""MERGE (a:Entity {key:$a}) ON CREATE SET a.name=$an
                         MERGE (b:Entity {key:$b}) ON CREATE SET b.name=$bn
                         MERGE (a)-[x:RELATED {type:$r, chunk:$t}]->(b)""",
                      a=key(r["source"]), an=r["source"], b=key(r["target"]),
                      bn=r["target"], r=r["relation"], t=title)
    print("entities:", s.run("MATCH (e:Entity) RETURN count(e) AS n").single()["n"])
    print("relations:", s.run("MATCH ()-[r:RELATED]->() RETURN count(r) AS n").single()["n"])
driver.close()
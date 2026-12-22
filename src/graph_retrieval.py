from neo4j import GraphDatabase
from qdrant_client import QdrantClient
from config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, QDRANT_URL
from llm import embed

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
client = QdrantClient(url=QDRANT_URL, timeout=60, check_compatibility=False)


def neighbours(titles, max_entity_degree=30):
    """Chunks that share an entity with the given chunks (skip very common entities)."""
    q = """
    MATCH (c:Chunk)-[:MENTIONS]->(e:Entity)<-[:MENTIONS]-(n:Chunk)
    WHERE c.title IN $titles AND NOT n.title IN $titles
    WITH e, n, COUNT { (e)<-[:MENTIONS]-() } AS deg
    WHERE deg <= $maxdeg
    RETURN DISTINCT n.title AS title
    """
    with driver.session() as s:
        return [r["title"] for r in s.run(q, titles=titles, maxdeg=max_entity_degree)]


def graph_retrieve(question, k=5, extra=3):
    vec = embed([question])[0]
    hits = client.query_points("chunks", query=vec, limit=k, with_payload=True).points
    base = [{"title": h.payload["title"], "text": h.payload["text"]} for h in hits]
    cand = set(neighbours([c["title"] for c in base]))
    if not cand:
        return base
    res = client.query_points("chunks", query=vec, limit=len(cand) + k + 50,
                              with_payload=True).points
    ranked = [h for h in res if h.payload["title"] in cand][:extra]
    return base + [{"title": h.payload["title"], "text": h.payload["text"]} for h in ranked]
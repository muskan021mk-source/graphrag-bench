import sys, json
sys.path.insert(0, "src")

from graph_retrieval import graph_retrieve, client
from llm import embed

with open("data/questions.json", encoding="utf-8") as f:
    rows = json.load(f)

g_full = v_full = g_only = v_only = 0

for n, row in enumerate(rows, 1):
    q = row["question"]
    gold = set(row["supporting"])

    # graph: 3 normal chunks + up to 3 linked chunks
    g = graph_retrieve(q, k=3, extra=3)

    # vector: same number of chunks as the graph
    v = client.query_points("chunks", query=embed([q])[0],
                            limit=len(g), with_payload=True).points

    g_ok = gold <= {c["title"] for c in g}
    v_ok = gold <= {h.payload["title"] for h in v}

    g_full += g_ok
    v_full += v_ok
    g_only += g_ok and not v_ok
    v_only += v_ok and not g_ok
    print(f"{n}/{len(rows)}  graph={int(g_ok)}  vector={int(v_ok)}  chunks={len(g)}")

print()
print("Questions:", len(rows))
print("Graph found both paragraphs: ", g_full)
print("Vector found both paragraphs:", v_full)
print("Only graph succeeded: ", g_only)
print("Only vector succeeded:", v_only)
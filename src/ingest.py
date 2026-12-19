import json
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct
from config import QDRANT_URL
from llm import embed

corpus = json.load(open("data/corpus.json"))
texts = [f'{c["id"]}: {c["text"]}' for c in corpus]
vectors = embed(texts)            # all from llm_cache.db, no API calls

client = QdrantClient(url=QDRANT_URL, timeout=120, check_compatibility=False)
if client.collection_exists("chunks"):
    client.delete_collection("chunks")
client.create_collection(
    "chunks",
    vectors_config=VectorParams(size=len(vectors[0]), distance=Distance.COSINE),
)

BATCH = 50
for i in range(0, len(corpus), BATCH):
    points = [
        PointStruct(id=j, vector=vectors[j],
                    payload={"title": corpus[j]["id"], "text": corpus[j]["text"]})
        for j in range(i, min(i + BATCH, len(corpus)))
    ]
    client.upsert("chunks", points=points)
    print(f"Uploaded {min(i + BATCH, len(corpus))}/{len(corpus)}")

print("Loaded", client.count("chunks").count, "chunks")
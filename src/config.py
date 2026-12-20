import os
from dotenv import load_dotenv

load_dotenv()

ANSWER_MODEL = "gemini/gemini-3.1-flash-lite"       # answers, used by all 3 systems
EXTRACT_MODEL = "gemini/gemini-3.1-flash-lite"  # entity extraction (Phase 2)
EMBED_MODEL = "gemini/gemini-embedding-001"     # check the current name in litellm docs
N_QUESTIONS = 100                               # start small, scale up later
SEED = 42
QDRANT_URL = "http://localhost:6333"
NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")
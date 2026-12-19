import os
from dotenv import load_dotenv

load_dotenv()

ANSWER_MODEL = "gemini/gemini-3.5-flash"        # answers, used by all 3 systems
EXTRACT_MODEL = "gemini/gemini-3.1-flash-lite"  # entity extraction (Phase 2)
EMBED_MODEL = "gemini/text-embedding-004"       # check the current name in litellm docs
N_QUESTIONS = 100                               # start small, scale up later
SEED = 42
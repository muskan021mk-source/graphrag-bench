import json, os, re, sys
from config import EXTRACT_MODEL
from llm import ask

PROMPT = """Extract a knowledge graph from the text.
Return ONLY JSON in this form, with no explanation:
{{"entities": [{{"name": "...", "type": "..."}}],
  "relations": [{{"source": "...", "relation": "...", "target": "..."}}]}}
Rules: use full names exactly as written, keep relations short (like "professor at",
"founded in", "born in"), and include dates, places and numbers as entities.
The title of the text is the main entity.

Title: {title}
Text: {text}
"""

def parse(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        d = json.loads(text)
        return {"entities": d.get("entities", []), "relations": d.get("relations", [])}
    except Exception:
        return None

if __name__ == "__main__":
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    corpus = json.load(open("data/corpus.json"))[:limit]
    path = "data/extractions.json"
    done = json.load(open(path)) if os.path.exists(path) else {}

    for n, c in enumerate(corpus, 1):
        if c["id"] in done:
            continue
        out = ask(EXTRACT_MODEL, PROMPT.format(title=c["id"], text=c["text"]), max_tokens=2048)
        g = parse(out["text"])
        if g is None:
            print("parse failed:", c["id"])
            continue
        done[c["id"]] = g
        if n % 10 == 0:
            json.dump(done, open(path, "w"), indent=1)
            print(f"{n}/{len(corpus)} extracted")
    json.dump(done, open(path, "w"), indent=1)
    print("Saved", len(done), "chunks")
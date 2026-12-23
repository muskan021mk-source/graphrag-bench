import litellm, hashlib, json, sqlite3, time
from config import EMBED_MODEL

db = sqlite3.connect("llm_cache.db", check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS c (k TEXT PRIMARY KEY, v TEXT)")

RETRY_ERRORS = (
    litellm.RateLimitError,
    litellm.ServiceUnavailableError,
    litellm.Timeout,
    litellm.APIConnectionError,
)


def _key(*parts):
    return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()


def ask(model, prompt, max_tokens=1024):
    k = _key("chat", model, max_tokens, "low", prompt)
    row = db.execute("SELECT v FROM c WHERE k=?", (k,)).fetchone()
    if row:
        return json.loads(row[0])

    while True:
        try:
            r = litellm.completion(
                model=model,
                temperature=0,
                max_tokens=max_tokens,
                reasoning_effort="low",
                timeout=60,
                messages=[{"role": "user", "content": prompt}],
            )
            break
        except RETRY_ERRORS as e:
            print(f"{type(e).__name__}, waiting 30 seconds...")
            time.sleep(30)

    out = {"text": r.choices[0].message.content or "", "model": r.model}
    db.execute("INSERT OR REPLACE INTO c VALUES (?,?)", (k, json.dumps(out)))
    db.commit()
    return out


def embed(texts):
    vecs, missing = {}, []
    for t in texts:
        row = db.execute(
            "SELECT v FROM c WHERE k=?", (_key("emb", EMBED_MODEL, t),)
        ).fetchone()
        if row:
            vecs[t] = json.loads(row[0])
        else:
            missing.append(t)

    batch_size = 20
    for i in range(0, len(missing), batch_size):
        batch = missing[i:i + batch_size]
        while True:
            try:
                r = litellm.embedding(model=EMBED_MODEL, input=batch, timeout=60)
                break
            except RETRY_ERRORS as e:
                print(f"{type(e).__name__}, waiting 30 seconds...")
                time.sleep(30)

        for t, d in zip(batch, r.data):
            vecs[t] = d["embedding"]
            db.execute(
                "INSERT OR REPLACE INTO c VALUES (?,?)",
                (_key("emb", EMBED_MODEL, t), json.dumps(d["embedding"])),
            )
        db.commit()
        print(f"Embedded {min(i + batch_size, len(missing))}/{len(missing)}")
        if len(missing) > 1:
            time.sleep(15)

    return [vecs[t] for t in texts]
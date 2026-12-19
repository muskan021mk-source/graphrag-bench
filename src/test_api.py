import litellm
from config import ANSWER_MODEL, EMBED_MODEL

print("ANSWER_MODEL from config:", ANSWER_MODEL)

r = litellm.completion(model=ANSWER_MODEL, max_tokens=500, timeout=60,
                       messages=[{"role": "user", "content": "Say hello in one short sentence."}])
print("text:", repr(r.choices[0].message.content))
print("model:", r.model)
print("finish_reason:", r.choices[0].finish_reason)
print("usage:", r.usage)

e = litellm.embedding(model=EMBED_MODEL, input=["test"])
print("embedding size:", len(e.data[0]["embedding"]))
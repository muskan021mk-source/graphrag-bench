import json, random
from datasets import load_dataset
from config import N_QUESTIONS, SEED

ds = load_dataset("hotpotqa/hotpot_qa", "distractor", split="validation")
random.seed(SEED)
idx = random.sample(range(len(ds)), N_QUESTIONS)

questions, corpus = [], {}
for i in idx:
    row = ds[i]
    for title, sents in zip(row["context"]["title"], row["context"]["sentences"]):
        corpus[title] = " ".join(sents)          # one paragraph = one chunk
    questions.append({
        "id": row["id"],
        "question": row["question"],
        "answer": row["answer"],
        "type": row["type"],                     # bridge or comparison
        "supporting": sorted(set(row["supporting_facts"]["title"])),
    })

json.dump(questions, open("data/questions.json", "w"), indent=1)
json.dump([{"id": t, "text": x} for t, x in corpus.items()],
          open("data/corpus.json", "w"), indent=1)
print(len(questions), "questions,", len(corpus), "paragraphs")
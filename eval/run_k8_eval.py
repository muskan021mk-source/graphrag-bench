import json, sys, time
sys.path.insert(0, "src")
sys.path.insert(0, "eval")
from config import ANSWER_MODEL
from llm import ask
from baseline import build_prompt, retrieve
from run_eval import normalize, f1_score, contains, summary

questions = json.load(open("data/questions.json"))
results = []
for n, q in enumerate(questions, 1):
    t = time.time()
    chunks = retrieve(q["question"], k=8)
    out = ask(ANSWER_MODEL, build_prompt(q["question"], chunks))
    pred = out["text"].strip()
    titles = [c["title"] for c in chunks]
    results.append({
        "id": q["id"], "type": q["type"], "gold": q["answer"], "pred": pred,
        "em": int(normalize(pred) == normalize(q["answer"])),
        "f1": f1_score(pred, q["answer"]),
        "contains": contains(pred, q["answer"]),
        "recall": int(all(s in titles for s in q["supporting"])),
        "latency": round(time.time() - t, 2),
    })
    print(f"{n}/100  EM={results[-1]['em']}  recall={results[-1]['recall']}")

json.dump(results, open("results/baseline_k8.json", "w"), indent=1)
summary(results, "ALL")
summary([r for r in results if r["type"] == "bridge"], "BRIDGE")
summary([r for r in results if r["type"] == "comparison"], "COMPARISON")
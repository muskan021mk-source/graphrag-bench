import json, re, string, sys, time
from collections import Counter
sys.path.insert(0, "src")
from baseline import answer

def normalize(s):
    s = s.lower()
    s = "".join(ch for ch in s if ch not in set(string.punctuation))
    s = re.sub(r"\b(a|an|the)\b", " ", s)
    return " ".join(s.split())

def f1_score(pred, gold):
    p, g = normalize(pred).split(), normalize(gold).split()
    same = sum((Counter(p) & Counter(g)).values())
    if same == 0:
        return 0.0
    precision, recall = same / len(p), same / len(g)
    return 2 * precision * recall / (precision + recall)

def contains(pred, gold):
    p, g = normalize(pred), normalize(gold)
    return int(bool(p) and bool(g) and (p in g or g in p))

def summary(rows, name):
    if not rows:
        return
    k = len(rows)
    print(f"{name} (n={k}): EM={sum(r['em'] for r in rows)/k:.3f}  "
          f"F1={sum(r['f1'] for r in rows)/k:.3f}  "
          f"contains={sum(r['contains'] for r in rows)/k:.3f}  "
          f"recall@5={sum(r['recall'] for r in rows)/k:.3f}  "
          f"latency={sum(r['latency'] for r in rows)/k:.2f}s")

if __name__ == "__main__":
    questions = json.load(open("data/questions.json"))
    results = []
    for n, q in enumerate(questions, 1):
        t = time.time()
        pred, chunks, model = answer(q["question"])
        latency = time.time() - t
        titles = [c["title"] for c in chunks]
        results.append({
            "id": q["id"], "type": q["type"], "question": q["question"],
            "gold": q["answer"], "pred": pred, "model": model,
            "em": int(normalize(pred) == normalize(q["answer"])),
            "f1": f1_score(pred, q["answer"]),
            "contains": contains(pred, q["answer"]),
            "recall": int(all(s in titles for s in q["supporting"])),
            "retrieved": titles, "supporting": q["supporting"],
            "latency": round(latency, 2),
        })
        print(f"{n}/100  EM={results[-1]['em']}  contains={results[-1]['contains']}  recall={results[-1]['recall']}")

    json.dump(results, open("results/baseline.json", "w"), indent=1)
    print()
    summary(results, "ALL")
    summary([r for r in results if r["type"] == "bridge"], "BRIDGE")
    summary([r for r in results if r["type"] == "comparison"], "COMPARISON")
import json
r = json.load(open("results/baseline.json"))
wrong = [x for x in r if x["em"] == 0]
miss = [x for x in wrong if x["recall"] == 0]
unk = [x for x in wrong if x["recall"] == 1 and "unknown" in x["pred"].lower()]
fmt = [x for x in wrong if x["recall"] == 1 and x["f1"] >= 0.5 and x not in unk]
other = [x for x in wrong if x["recall"] == 1 and x not in unk and x not in fmt]
print("wrong:", len(wrong))
print("  retrieval miss:", len(miss))
print("  said unknown (chunks present):", len(unk))
print("  partial/wording (F1>=0.5):", len(fmt))
print("  other wrong answer:", len(other))
print()
for x in wrong[:25]:
    print(f"[{x['type']}] recall={x['recall']} F1={x['f1']:.2f}")
    print("  Q:", x["question"])
    print("  gold:", x["gold"], "| pred:", x["pred"], "\n")
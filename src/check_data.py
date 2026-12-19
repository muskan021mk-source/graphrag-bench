import json

q = json.load(open("data/questions.json"))
print(q[0])
print(sum(x["type"] == "bridge" for x in q), "bridge,",
      sum(x["type"] == "comparison" for x in q), "comparison")
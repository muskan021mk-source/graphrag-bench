import os, requests
from dotenv import load_dotenv
load_dotenv()

r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                 params={"key": os.getenv("GEMINI_API_KEY"), "pageSize": 200})
for m in r.json().get("models", []):
    if "embedContent" in m["supportedGenerationMethods"]:
        print("EMBED:", m["name"])
    elif "generateContent" in m["supportedGenerationMethods"]:
        print("CHAT: ", m["name"])
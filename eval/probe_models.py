"""List the Gemini models this key can see and send each flash-class model one tiny request.

Prints which models answer, so you can pick one with free quota:
    GEMINI_API_KEY=... python eval/probe_models.py
Listing models and refused requests cost nothing on a key without billing.
"""
import os
import re
import time

from google import genai

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
names = []
for m in client.models.list():
    actions = getattr(m, "supported_actions", None) or []
    if "generateContent" in actions:
        names.append(m.name.removeprefix("models/"))
print("Models with generateContent:", ", ".join(sorted(names)))

candidates = [n for n in names if re.search(r"flash|gemma", n) and not re.search(r"image|tts|audio|live|exp", n)]
working = []
for name in sorted(candidates):
    try:
        r = client.models.generate_content(model=name, contents="Reply with the single word OK.")
        print(f"OK   {name}: {(r.text or '').strip()[:20]!r}")
        working.append(name)
    except Exception as exc:
        print(f"FAIL {name}: {str(exc)[:160]}")
    time.sleep(4)
print("WORKING:", ", ".join(working) or "none")

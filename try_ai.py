"""Ask your adviser one question, with the real AI if your .env has a key.

Type:  python try_ai.py "Do you have Areca Palm?"
"""

import sys

import ai
from answer import reply
from plants import load_plants

question = " ".join(sys.argv[1:]) or "Do you have Areca Palm?"
result = reply(question, load_plants())
print(result["answer"])
print(f"(written by: {result['model']}{'. The AI is resting' if result['resting'] else ''})")
if not ai.providers():
    print("No key found in .env, so the adviser used its own sentence. That advice is just as right.")

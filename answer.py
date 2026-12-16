"""How the adviser replies, in four steps: understand the customer, find the plants, decide what to do, then word it.

Code does the first three, so every suggestion can be checked. The AI (or the adviser's own sentences) only does the last.
"""

import json
import re
from pathlib import Path

import ai
from search import POSSIBLE_LINE, URGENT_REPLY, find, foreign_script, safety_net, urgency

HERE = Path(__file__).parent
GREETINGS = ("hi", "hello", "hey", "good morning", "good evening", "namaste", "vanakkam")


def profile():
    """Your adviser's name and greeting, from adviser.json."""
    return json.loads((HERE / "adviser.json").read_text(encoding="utf-8"))


def is_greeting(question):
    q = " ".join(question.lower().replace("?", " ").replace("!", " ").split())
    return q in GREETINGS or "who are you" in q


FOREIGN_REPLY = ("Sorry, I read English letters for now, so please write your question in English letters (Tamil or Hindi words in English "
                 "letters are fine). " + POSSIBLE_LINE)


def is_urgent(question, plants=()):
    """Somebody has put a plant in their mouth, or is ill after one: that is for a vet or a doctor, never for a shop chat."""
    return urgency(question, plants) == "certain"


def money(rupees):
    """1250 becomes '₹1,250', the way people read prices. No price in the records is never ₹0."""
    return f"₹{rupees:,}" if rupees > 0 else "price not recorded"


def facts_of(codes, plants):
    """The facts about the plants chosen: the only things a reply may say."""
    by_code = {p["code"]: p for p in plants}
    return [{**by_code[c], "price": money(by_code[c]["price"])} for c in codes if c in by_code]


def reply(question, plants, session=""):
    """{answer, action, products, model, resting}: what the adviser says, and what it decided. Every reply passes through safety_net,
    the one place that adds the standing safety line and keeps an emergency in mind for the rest of the chat."""
    return safety_net(question, _reply(question, plants, session), plants, session)


def _reply(question, plants, session=""):
    if is_greeting(question):
        return {"answer": profile()["greeting"], "action": "greet", "products": [], "model": "none", "resting": False}
    level = urgency(question, plants)
    if level == "certain":
        return {"answer": URGENT_REPLY, "action": "urgent", "products": [], "model": "none", "resting": False}
    if foreign_script(question):
        return {"answer": FOREIGN_REPLY, "action": "refuse", "products": [], "model": "none", "resting": False}
    found = find(question, plants, session)
    facts = facts_of(found["codes"], plants)
    rejected = [{**f, "why": found["rejected"][f["code"]]} for f in facts_of(found["rejected"], plants)]
    text, model, resting = ai.write(question, found["action"], facts, found["cond"], rejected)
    return {"answer": text, "action": found["action"], "products": found["codes"][:10], "model": model, "resting": resting}

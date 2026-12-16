"""How the adviser words its reply.

Code has already decided which plants fit and why others do not. The AI only makes the sentence sound natural. With no
key, or when the AI is busy, the adviser uses its own sentences, and the advice is just as right.
"""

import datetime
import re
import time

import httpx

import config

_resting_until = {}               # provider -> the time it may be tried again after it failed
_today = {"day": "", "calls": 0}  # real AI calls today, so a stranger cannot use up your free key

LIGHT = {"sun": "direct sun", "bright": "bright shade", "low": "low light"}
WATER = {"low": "about once a week", "medium": "two or three times a week", "high": "every day"}
SAFE = {"yes": "our records mark it safe for pets", "no": "NOT safe for pets or children, keep it out of reach", "unknown": "our records do not say, so do not assume it is safe",
        "guess": "not checked until you tell me the name is right"}
# Said beside a plant that is not marked safe, in every reply that names it, whether or not a pet or a child was mentioned.
TAG = {"no": "NOT safe for pets or children", "unknown": "safety not recorded, so treat it as unsafe",
       "guess": "safety not checked until the name is confirmed"}
WHY = {"out of stock": "is out of stock right now", "out of season": "is not in season in that month",
       "wrong light": "does not suit that light", "light unknown": "has no light advice in our records",
       "needs more water": "needs more water than that", "water unknown": "has no watering advice in our records",
       "not safe": "is not safe for pets or children", "safety unknown": "is not marked safe for pets or children (our records do not say)",
       "wrong size": "is the wrong size for that space", "size unknown": "has no size in our records",
       "over budget": "costs more than your budget", "price unknown": "has no price in our records, so it cannot be compared with your budget",
       "staff disagree": "has light advice that our staff do not agree on, so I cannot say", "below minimum price": "costs less than the lowest price you asked for", "not that kind": "is not that kind of plant", "not for indoors": "does not live well indoors"}
ASK_LIGHT = ("Tell me about the spot: does it get direct sun, bright shade or very little light? "
             "And how often can you water? Then I will suggest plants that fit.")


def told(cond):
    """The conditions the adviser used, said back to the customer, so a wrong guess is easy to see."""
    parts = [LIGHT[s] for s in cond.get("light", [])]
    if cond.get("water"):
        parts.append(f"watering {WATER[cond['water']]} at most")
    if cond.get("safe"):
        parts.append("marked safe for pets in our records")
    if cond.get("sizes"):
        parts.append(" or ".join(cond["sizes"]) + " size")
    high, low = cond.get("budget"), cond.get("floor")
    if high is not None and low is not None:
        parts.append(f"₹{low:,} to ₹{high:,}")
    elif high is not None:
        parts.append(f"up to ₹{high:,}")
    elif low is not None:
        parts.append(f"from ₹{low:,}")
    if cond.get("kind"):
        parts.append(cond["kind"])
    if cond.get("indoor"):
        parts.append("living indoors")
    return f"Matching what you said ({'; '.join(parts)}): " if parts else ""


def line(f):
    """Everything the records say about one plant, in one sentence each."""
    light = " or ".join(LIGHT[s] for s in f["light"]) or ("our staff do not agree on it, so please ask at the counter"
                                                           if "light" in f.get("disputed", ()) else "our records do not say")
    water = WATER.get(f["water"], "our records do not say")
    stock = f"In stock: {f['stock']}." if f["stock"] else "Out of stock right now."
    return f"{f['name']} ({f['code']}), {f['price']}. Light: {light}. Water: {water}. Safety: {SAFE[f['safe']]}. {stock}"


def _names(facts):
    names = [f"{f['name']} ({f['price']}{'' if f['safe'] == 'yes' else '; ' + TAG.get(f['safe'], TAG['unknown'])})" for f in facts[:3]]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


CHILD = " Our sources cover pets, not children: keep any plant out of a small child's reach."


def child_words(facts, cond):
    """Said after any reply that calls a plant safe, when a child was heard."""
    return CHILD if cond.get("child") and any(f["safe"] == "yes" for f in facts[:3]) else ""


def notes(cond):
    """What the adviser noticed about the question itself, said first: a guessed name, or a plant we may not stock."""
    said = ""
    if cond.get("did_you_mean"):
        said += f"Did you mean {' or '.join(cond['did_you_mean'])}? "
    if cond.get("unknown_names"):
        said += f"We have no record of {', '.join(cond['unknown_names'])} in our list. "
    return said


def why_text(rejected):
    """'Money Plant does not suit that light.' for every plant that was turned down."""
    return " ".join(f"{r['name']} ({r['code']}) {' and '.join(WHY.get(w, w) for w in r['why'])}." for r in rejected[:3] if r["why"])


def fake_reply(action, facts, cond=None, rejected=()):
    """The adviser's own sentence for each decision. Always right, never fancy."""
    cond = cond or {}
    turned_down = why_text(list(rejected))
    if action == "refuse" and cond.get("unknown_names"):
        return (f"We have no record of {', '.join(cond['unknown_names'])} in our list, so I cannot say we stock it, or whether it is safe for pets "
                "or children. Please ask at the counter. If any person or animal has eaten a plant or got its sap in their eyes, call a doctor or vet now.")
    if action == "answer":
        return f"{told(cond)}{line(facts[0])} {turned_down}".strip() + child_words(facts, cond)
    if action == "warn":
        names = cond.get("warn", [])
        shown = ", ".join(names[:10]) + (f" and {len(names) - 10} more" if len(names) > 10 else "")
        return (f"These are the plants our records mark as NOT safe for pets or children: {shown}. "
                "A plant whose safety our records do not say should be treated the same way. "
                "Tell me about your home and I will suggest only the plants our records say are safe.")
    if action == "ask" and cond.get("price_clash"):
        return (f"Do you want plants up to ₹{cond['budget']:,}, or plants from ₹{cond['floor']:,}? "
                "I can search one price range at a time: tell me which one.")
    if action == "refuse" and cond.get("accessory"):
        return ("Sorry, I only advise on plants. Our records do not cover soil, manure, seeds, pots or stands: "
                "please ask at the counter.")
    if action == "ask" and not facts:
        return ASK_LIGHT
    if action == "ask":
        more = f" ({len(facts)} fit: tell me more to narrow them down.)" if len(facts) > 3 else " Which would you like to hear about?"
        warning = f" Careful: {turned_down}" if turned_down else ""
        return f"{told(cond)}{_names(facts)}.{more}{warning}" + child_words(facts, cond)
    if action == "instead":
        return f"{turned_down} These are in stock and fit: {_names(facts)}." + child_words(facts, cond)
    if turned_down:
        return f"Sorry. {turned_down} Nothing else in stock fits all of that."
    return (f"Sorry, {config.COMPANY} has nothing in its records that fits that. "
            "I can help you choose a plant for your light, watering, space and pets.")


def build_request(messages, model, key, base_url):
    """The request to send to the AI: where, who you are, and what to write."""
    return {
        "url": base_url + "/chat/completions",
        "headers": {"Authorization": "Bearer " + key},
        "json": {
            "model": model,
            "messages": messages,
            "max_tokens": 400,
            "temperature": 0.2,
        },
    }


def read_reply(data):
    """The AI's sentence, taken out of the answer it sends back."""
    content = data["choices"][0]["message"]["content"]
    return (content or "").strip()

def instructions(action, facts):
    todo = {"answer": "Tell the customer about this plant: its price, light and water.",
            "ask": "Name each plant with its price and ask which one they would like."}[action]
    return (f"You are the plant adviser at {config.COMPANY}, a retail plant nursery. Write one short, friendly reply. {todo} "
            "Use ONLY these facts, and copy every name, code and price exactly. Never add a plant, a care tip or a price that "
            "is not in the facts. Never say anything is safe, and never promise a plant will live. "
            f"Facts: {[line(f) for f in facts[:3]]}")


def keeps_facts(text, facts):
    """Code checks the AI: every plant is named, and it claims nothing about safety or survival (code says that itself)."""
    t = text.lower()
    claims = re.search(r"\b(safe|friendly|non[- ]?toxic|guarantee[ds]?|promise[ds]?)\b", t)
    return all(f["name"].lower() in t for f in facts[:3]) and not claims


def safety_words(facts, cond):
    """What code adds after the AI's sentence, so a warning is never left to the AI."""
    unsafe = [f"{f['name']} ({TAG.get(f['safe'], TAG['unknown'])})" for f in facts[:3] if f["safe"] != "yes"]
    if unsafe:
        return f" Careful: {'; '.join(unsafe)}."
    return " Our records mark these as safe for pets." if cond.get("safe") else ""


def providers():
    """The AIs you have a key for, in the order to try them."""
    found = [("groq", config.GROQ_URL, config.GROQ_KEY, config.GROQ_MODEL), ("gemini", config.GEMINI_URL, config.GEMINI_KEY, config.GEMINI_MODEL)]
    return [p for p in found if p[2]] if config.AI_MODE != "fake" else []


def _budget_left():
    day = datetime.date.today().isoformat()
    if _today["day"] != day:
        _today.update(day=day, calls=0)
    return _today["calls"] < config.DAILY_AI_CALLS


def real_reply(question, action, facts, check=None):
    """(the AI's sentence, the model) or (None, '') if no AI could write a good one right now. check: one more test of the AI's own
    sentence, like care.grounded: it sees the AI's words alone, before the adviser adds its safety sentence."""
    messages = [{"role": "system", "content": instructions(action, facts)}, {"role": "user", "content": question}]
    for name, url, key, model in providers():
        req = build_request(messages, model, key, url)
        if not req or time.time() < _resting_until.get(name, 0) or not _budget_left():
            continue
        _today["calls"] += 1
        try:
            if "gpt-oss" in model:
                req["json"]["reasoning_effort"] = "low"  # think briefly, so the words fit in the reply
            r = httpx.post(req["url"], headers=req["headers"], json=req["json"], timeout=10)
            r.raise_for_status()
            text = read_reply(r.json())
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            _resting_until[name] = time.time() + 60      # rest for a minute, then try again
            continue
        if text and keeps_facts(text, facts) and (check is None or check(text)):
            return text, model
    return None, ""


def tool_call(question, tools):
    """The filter the AI asks for, as {"light": [...], "water": ..., "safe": ...}, or None. Only used when the adviser's own patterns heard
    nothing in a long message. tools is your tools.py: it describes the filter and reads the AI's request, and its other rules keep the AI
    from ever making a search looser."""
    messages = [{"role": "system", "content": f"You help choose plants at {config.COMPANY}. If the customer says anything about light, "
                                              "watering, a pet or a child, call filter_plants with what you understood. Otherwise do not call it."},
                {"role": "user", "content": question}]
    for name, url, key, model in providers():
        req = build_request(messages, model, key, url)
        if not req or time.time() < _resting_until.get(name, 0) or not _budget_left():
            continue
        _today["calls"] += 1
        try:
            req["json"]["tools"] = [tools.filter_tool()]
            r = httpx.post(req["url"], headers=req["headers"], json=req["json"], timeout=10)
            r.raise_for_status()
            call = tools.read_tool_call(r.json())
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            _resting_until[name] = time.time() + 60
            continue
        if call and call.get("name") == "filter_plants" and isinstance(call.get("args"), dict):
            return call["args"]
    return None


def write(question, action, facts, cond=None, rejected=(), check=None):
    """(the reply, which model wrote it, whether the AI helper is resting). The AI words only plain advice: every
    'no', and every reason for it, is in the adviser's own words, so it can never be softened. check tests the AI's own sentence."""
    cond = cond or {}
    if cond.get("did_you_mean"):                         # a guessed name: the reply never calls a guessed plant safe
        facts = [{**f, "safe": "guess"} if f["safe"] == "yes" else f for f in facts]
    template = fake_reply(action, facts, cond, rejected)
    first = "" if action == "refuse" and cond.get("unknown_names") else notes(cond)
    if not providers() or action not in ("answer", "ask") or not facts or rejected:
        return first + template, "fake", False
    text, model = real_reply(question, action, facts, check)
    return (first + text + safety_words(facts, cond) + child_words(facts, cond), model, False) if text else (first + template, "fake", True)


def status():
    return {"mode": "fake" if not providers() else "real", "groq": bool(config.GROQ_KEY), "gemini": bool(config.GEMINI_KEY),
            "resting": any(t > time.time() for t in _resting_until.values())}

# Your plant adviser

**Practice data for a student project. Not veterinary or medical advice.**

A person or an animal that has eaten a plant, or got its sap in their eyes, needs a doctor or a vet at once. The chat page says so
at all times, and the adviser ends every refusal, every question back to the customer and every reply that names a plant not
marked safe with one safety line. You do not write that line: `safety_net` in `search.py` adds it to every reply.

A chat adviser for **Thulir Gardens**, a retail plant nursery. Buyers pick plants by how they look, take them home to
the wrong light or water, and the plants die. Your adviser asks about the space and suggests only plants that are in
stock and can live there. It never suggests a plant that breaks something the customer said.

## Start here

1. Press **Ctrl+Shift+B** in VS Code. Madhu starts in the terminal.
2. Click the link Madhu prints. Madhu opens beside your code.
3. Do what Madhu says, one small step at a time. Save with **Ctrl+S**, and Madhu checks your work.

If Ctrl+Shift+B does nothing, open a terminal and type `python madhu.py`.

Each task starts in the portal. Madhu helps you here, in your code.

## Run it on your laptop

```
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload --port 8001
```

Then open http://127.0.0.1:8001

## The files

| File | What it does |
|---|---|
| `main.py` | The web app: the chat page, `/api/ask` and `/healthz` |
| `answer.py` | How a reply is made: understand, find, decide, then word it |
| `plants.py` | Reads the nursery's plant list and cleans it |
| `search.py` | Finds the plant a customer means and the plants that fit |
| `ai.py` | Words the reply, with a real AI or the adviser's own sentences |
| `config.py` | Every setting, read from `.env` on your laptop or Render's Environment page |
| `adviser.json` | Your adviser's name and greeting |
| `data/plants_raw.csv` | The list you start with: 38 plants, typed by the staff |

**The rule that never bends:** code decides which plants are suggested. The AI only makes it sound natural. A plant that
breaks a condition the customer stated is never suggested, and "safe for pets" is said only when the records say so.

Where the "safe" marks come from, and what they cover, is in `data/SAFETY-SOURCES.md`. A plant is called safe only when
the shop's records say so, and a plant whose safety is not recorded is treated as not safe. Keep any plant out of a small
child's reach.

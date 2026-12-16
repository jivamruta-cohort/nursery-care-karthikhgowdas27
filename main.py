"""The plant adviser's web app. Open / for the chat page. Other programs ask POST /api/ask.

Run it on your laptop:  python -m uvicorn main:app --reload --port 8001   then open http://127.0.0.1:8001
On Render the start command is:  uvicorn main:app --host 0.0.0.0 --port $PORT
"""

import os
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import ai
from answer import profile, reply
from plants import load_plants
from search import STANDING

HERE = Path(__file__).parent
PER_MINUTE = 10                    # questions one visitor may ask in a minute: your app is public
app = FastAPI(title="Plant adviser")
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
PLANTS = load_plants()
_asked = {}                        # visitor -> times of their recent questions


class Question(BaseModel):
    question: str
    session: str = ""


def _too_fast(visitor):
    now = time.time()
    recent = [t for t in _asked.get(visitor, []) if now - t < 60]
    _asked[visitor] = recent + [now]
    return len(recent) >= PER_MINUTE


@app.get("/")
def chat_page():
    return FileResponse(HERE / "static" / "index.html")


@app.post("/api/ask")
def ask(q: Question, request: Request):
    visitor = request.client.host if request.client else "?"
    if _too_fast(visitor):
        return JSONResponse({"answer": "You are asking very fast. Please wait a minute. " + STANDING, "action": "wait", "products": []}, status_code=429)
    return reply(q.question[:500], PLANTS, q.session[:80])


@app.get("/healthz")
def health():
    """Is the app up, and which version? The portal and Madhu check this. It never shows a key."""
    return {"ok": True, "app": "nursery-care", "name": profile()["name"], "plants": len(PLANTS),
            "version": os.environ.get("RENDER_GIT_COMMIT", "local"), "repo": os.environ.get("RENDER_GIT_REPO_SLUG", ""),
            "ai": ai.status()}

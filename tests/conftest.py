"""Tests always use the adviser's own sentences, never a real AI: the same answer every time, and no free calls used up."""

import os

os.environ["APP_LLM"] = "fake"     # "fake" means no real AI

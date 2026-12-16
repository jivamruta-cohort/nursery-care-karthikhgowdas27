"""The app starts, and every page answers. These pass from day one: each task brings its own official tests."""

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_the_chat_page_opens():
    assert client.get("/").status_code == 200


def test_health_says_this_is_the_plant_adviser():
    data = client.get("/healthz").json()
    assert data["ok"] is True and data["app"] == "nursery-care"


def test_every_reply_says_what_it_decided():
    data = client.post("/api/ask", json={"question": "Do you sell paint?"}).json()
    assert {"answer", "action", "products"} <= set(data)

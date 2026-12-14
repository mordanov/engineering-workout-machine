from fastapi.testclient import TestClient

from app.main import app


LAB_ID = "architecture-signals"
LAB_TITLE = "AI & Software Architecture Signals"
client = TestClient(app)


def test_health_contract():
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "lab": LAB_ID}


def test_demo_contract():
    response = client.get("/api/demo")

    assert response.status_code == 200
    assert response.json() == {
        "id": LAB_ID,
        "title": LAB_TITLE,
        "ready": True,
    }
    assert response.json()["ready"] is True

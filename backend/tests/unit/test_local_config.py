from fastapi.testclient import TestClient

from app.main import app


def test_cors_allows_local_frontend_addresses():
    client = TestClient(app)
    for origin in (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ):
        response = client.options(
            "/api/session/start",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
            },
        )

        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin

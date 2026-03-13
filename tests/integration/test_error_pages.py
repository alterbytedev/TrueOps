"""Integration tests for error handling.

Verifies that the 404 and health check endpoints work correctly.
"""


class TestNotFound:
    def test_unknown_route_returns_404(self, client):
        resp = client.get("/this-route-does-not-exist-at-all")
        assert resp.status_code == 404

    def test_404_page_contains_helpful_content(self, client):
        resp = client.get("/nonexistent-page-xyz")
        assert resp.status_code == 404
        assert b"404" in resp.data or b"Not Found" in resp.data


class TestHealthCheck:
    def test_health_endpoint_is_accessible_without_auth(self, client):
        resp = client.get("/health")
        # Returns 200 (healthy) or 503 (degraded) — never 401/404
        assert resp.status_code in (200, 503)

    def test_health_endpoint_returns_json(self, client):
        resp = client.get("/health")
        data = resp.get_json()
        assert data is not None
        assert "status" in data
        assert "version" in data
        assert "db" in data

    def test_health_status_field_is_valid_value(self, client):
        resp = client.get("/health")
        data = resp.get_json()
        assert data["status"] in ("healthy", "degraded")

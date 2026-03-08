"""Unit tests for lib.rest_client.post_to_jsonplaceholder."""

import pytest
import responses

from lib.rest_client import post_to_jsonplaceholder


@responses.activate
def test_post_to_jsonplaceholder_success():
    responses.add(
        responses.POST,
        "https://jsonplaceholder.typicode.com/posts",
        json={"id": 101, "title": "Test", "body": "Body", "userId": 1},
        status=200,
    )
    result, error = post_to_jsonplaceholder("Test", "Body", user_id=1)
    assert error is None
    assert result is not None
    assert result["id"] == 101
    assert result["title"] == "Test"


@responses.activate
def test_post_to_jsonplaceholder_http_error():
    responses.add(
        responses.POST,
        "https://jsonplaceholder.typicode.com/posts",
        status=500,
    )
    result, error = post_to_jsonplaceholder("Test", "Body")
    assert result is None
    assert error is not None
    assert "500" in error


@responses.activate
def test_post_to_jsonplaceholder_uses_custom_base_url(monkeypatch):
    monkeypatch.setenv("EXAMPLE_API_BASE_URL", "https://custom.api.example")
    responses.add(
        responses.POST,
        "https://custom.api.example/posts",
        json={"id": 1},
        status=200,
    )
    result, error = post_to_jsonplaceholder("T", "B")
    assert error is None
    assert result is not None
    assert len(responses.calls) == 1
    assert "custom.api.example" in responses.calls[0].request.url


@responses.activate
def test_post_to_jsonplaceholder_adds_auth_header_when_api_key_set(monkeypatch):
    monkeypatch.setenv("EXAMPLE_API_SECRET_KEY", "secret123")
    responses.add(
        responses.POST,
        "https://jsonplaceholder.typicode.com/posts",
        json={"id": 1},
        status=200,
    )
    post_to_jsonplaceholder("T", "B")
    assert len(responses.calls) == 1
    assert responses.calls[0].request.headers.get("Authorization") == "Bearer secret123"

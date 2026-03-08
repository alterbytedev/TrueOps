"""Backend API helper for example external API calls.

API calls are made server-side only. For APIs requiring authentication,
set EXAMPLE_API_SECRET_KEY (or similar) in your environment. Never expose
secrets to the client.
"""

import os
from typing import Any

import requests


def post_to_jsonplaceholder(
    title: str, body: str, user_id: int = 1
) -> tuple[dict[str, Any] | None, str | None]:
    """POST to JSONPlaceholder /posts and return response or error.

    Returns:
        (response_json, error_message) — error_message is None on success.
    """
    base_url = os.environ.get(
        "EXAMPLE_API_BASE_URL", "https://jsonplaceholder.typicode.com"
    ).rstrip("/")
    url = f"{base_url}/posts"

    headers: dict[str, str] = {"Content-Type": "application/json; charset=UTF-8"}
    api_key = os.environ.get("EXAMPLE_API_SECRET_KEY")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {"title": title, "body": body, "userId": user_id}

    try:
        response = requests.post(url, json=payload, headers=headers, timeout=10)
        response.raise_for_status()
        return response.json(), None
    except requests.RequestException as exc:
        return None, str(exc)

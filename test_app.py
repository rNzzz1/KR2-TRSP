import unittest
from http.cookies import SimpleCookie
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app


class FastAPITestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def login_and_get_cookie(self) -> str:
        response = self.client.post(
            "/login",
            json={"username": "user123", "password": "password123"},
        )
        self.assertEqual(response.status_code, 200)
        raw_cookie = response.headers.get("set-cookie")
        self.assertIsNotNone(raw_cookie)
        cookie = SimpleCookie()
        cookie.load(raw_cookie)
        return cookie["session_token"].value

    def test_create_user(self) -> None:
        response = self.client.post(
            "/create_user",
            json={
                "name": "Alice",
                "email": "alice@example.com",
                "age": 30,
                "is_subscribed": True,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["email"], "alice@example.com")

    def test_search_products(self) -> None:
        response = self.client.get(
            "/products/search",
            params={"keyword": "phone", "category": "Electronics", "limit": 5},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 2)

    def test_profile_requires_valid_cookie(self) -> None:
        response = self.client.get("/profile")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"message": "Session expired"})

    def test_profile_renews_cookie_after_threshold(self) -> None:
        with patch("app.time.time", return_value=1_800_000_000):
            login_response = self.client.post(
                "/login",
                json={"username": "user123", "password": "password123"},
            )
        cookie = SimpleCookie()
        cookie.load(login_response.headers["set-cookie"])
        signed_cookie = cookie["session_token"].value

        self.client.cookies.set("session_token", signed_cookie)
        with patch("app.time.time", return_value=1_800_000_181):
            response = self.client.get("/profile")

        self.assertEqual(response.status_code, 200)
        self.assertIn("set-cookie", response.headers)

    def test_headers_endpoint(self) -> None:
        response = self.client.get(
            "/headers",
            headers={
                "User-Agent": "Mozilla/5.0",
                "Accept-Language": "en-US,en;q=0.9,es;q=0.8",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["User-Agent"], "Mozilla/5.0")

    def test_info_endpoint_adds_server_time(self) -> None:
        response = self.client.get(
            "/info",
            headers={
                "User-Agent": "Mozilla/5.0",
                "Accept-Language": "en-US,en;q=0.9,es;q=0.8",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("X-Server-Time", response.headers)


if __name__ == "__main__":
    unittest.main()

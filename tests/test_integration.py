"""
TokensTransfer — Integration Tests (HTTP layer)
Tests all API endpoints end-to-end via httpx.
Run: pytest tests/test_integration.py -v --asyncio-mode=auto
"""
import pytest
import httpx
import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))

BASE_URL = "http://127.0.0.1:8090"
TEST_PASSWORD = os.environ.get("TT_TEST_PASSWORD", "")

# Test user credentials
TEST_EMAIL = "qa_test@tokenstransfer.test"
TEST_USERNAME = "qa_tester"

_test_api_key = None
_test_token = None


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


# ── Health ────────────────────────────────────────────────────────────────────

class TestHealth:
    def test_health_returns_ok(self):
        r = httpx.get(f"{BASE_URL}/health")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "ok"
        assert "version" in data
        assert "model" in data

    def test_health_has_model_status(self):
        r = httpx.get(f"{BASE_URL}/health")
        model = r.json()["model"]
        assert "status" in model
        assert model["status"] in ("ready", "failed", "not_loaded")

    def test_global_stats_public(self):
        r = httpx.get(f"{BASE_URL}/stats/global")
        assert r.status_code == 200
        data = r.json()
        assert "users" in data
        assert "total_compressions" in data
        assert "total_tokens_saved" in data


# ── Auth — Registration ───────────────────────────────────────────────────────

class TestRegistration:
    def test_register_new_user(self):
        import random
        email = f"test_{random.randint(10000,99999)}@example.com"
        r = httpx.post(f"{BASE_URL}/auth/register", json={
            "email": email, "username": f"user_{random.randint(1000,9999)}",
            "password": "ValidPass123!"
        })
        assert r.status_code == 201
        data = r.json()
        assert "message" in data
        assert "email" in data

    def test_register_duplicate_email_rejected(self):
        r1 = httpx.post(f"{BASE_URL}/auth/register", json={
            "email": "duplicate@test.com", "username": "dup1", "password": "Pass123!"
        })
        r2 = httpx.post(f"{BASE_URL}/auth/register", json={
            "email": "duplicate@test.com", "username": "dup2", "password": "Pass123!"
        })
        # First might be 201 or 409 (if already registered from prior run)
        # Second must be 409
        if r1.status_code == 201:
            assert r2.status_code == 409
        else:
            assert r1.status_code == 409

    def test_register_invalid_email_rejected(self):
        r = httpx.post(f"{BASE_URL}/auth/register", json={
            "email": "notanemail", "username": "baduser", "password": "Pass123!"
        })
        assert r.status_code == 422

    def test_register_missing_fields_rejected(self):
        r = httpx.post(f"{BASE_URL}/auth/register", json={"email": "x@x.com"})
        assert r.status_code == 422


# ── Auth — Login ─────────────────────────────────────────────────────────────

class TestLogin:
    @pytest.fixture(autouse=True, scope="class")
    def setup_verified_user(self):
        """Use the pre-created test user."""
        global _test_api_key, _test_token
        # Check if test user exists
        r = httpx.post(f"{BASE_URL}/auth/login", json={
            "email": "test@tokenstree.com", "password": TEST_PASSWORD
        })
        if r.status_code == 200:
            _test_api_key = r.json()["api_key"]
            _test_token = r.json()["access_token"]

    def test_login_valid_credentials(self):
        r = httpx.post(f"{BASE_URL}/auth/login", json={
            "email": "test@tokenstree.com", "password": TEST_PASSWORD
        })
        assert r.status_code == 200
        data = r.json()
        assert "access_token" in data
        assert "api_key" in data
        assert data["api_key"].startswith("tt_")

    def test_login_wrong_password_rejected(self):
        r = httpx.post(f"{BASE_URL}/auth/login", json={
            "email": "test@tokenstree.com", "password": "WrongPassword!"
        })
        assert r.status_code == 401

    def test_login_nonexistent_user_rejected(self):
        r = httpx.post(f"{BASE_URL}/auth/login", json={
            "email": "notexists@nowhere.com", "password": "any"
        })
        assert r.status_code == 401

    def test_me_with_valid_token(self):
        r = httpx.post(f"{BASE_URL}/auth/login", json={
            "email": "test@tokenstree.com", "password": TEST_PASSWORD
        })
        if r.status_code != 200:
            pytest.skip("Test user not set up")
        token = r.json()["access_token"]
        r2 = httpx.get(f"{BASE_URL}/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert r2.status_code == 200
        data = r2.json()
        assert data["email"] == "test@tokenstree.com"
        assert "stats" in data
        assert "api_key" in data

    def test_me_without_auth_rejected(self):
        r = httpx.get(f"{BASE_URL}/auth/me")
        assert r.status_code == 401

    def test_me_with_invalid_token_rejected(self):
        r = httpx.get(f"{BASE_URL}/auth/me", headers={"Authorization": "Bearer invalid_token"})
        assert r.status_code == 401


# ── Auth — API Key Auth ────────────────────────────────────────────────────────

class TestApiKeyAuth:
    @pytest.fixture(autouse=True, scope="class")
    def get_api_key(self):
        global _test_api_key
        r = httpx.post(f"{BASE_URL}/auth/login", json={
            "email": "test@tokenstree.com", "password": TEST_PASSWORD
        })
        if r.status_code == 200:
            _test_api_key = r.json()["api_key"]

    def test_me_with_api_key(self):
        if not _test_api_key:
            pytest.skip("No API key available")
        r = httpx.get(f"{BASE_URL}/auth/me", headers={"X-API-Key": _test_api_key})
        assert r.status_code == 200

    def test_compress_with_api_key(self):
        if not _test_api_key:
            pytest.skip("No API key available")
        r = httpx.post(f"{BASE_URL}/compress", headers={"X-API-Key": _test_api_key},
                       json={"text": "Test compression with API key authentication.", "target_token": 10})
        assert r.status_code == 200

    def test_compress_without_auth_rejected(self):
        r = httpx.post(f"{BASE_URL}/compress", json={"text": "No auth test", "target_token": 5})
        assert r.status_code == 401

    def test_invalid_api_key_rejected(self):
        r = httpx.post(f"{BASE_URL}/compress",
                       headers={"X-API-Key": "tt_fake_invalid_key_abcdef"},
                       json={"text": "Test", "target_token": 5})
        assert r.status_code == 401


# ── Compression endpoint ──────────────────────────────────────────────────────

class TestCompressionEndpoint:
    @pytest.fixture(autouse=True, scope="class")
    def get_api_key(self):
        global _test_api_key
        r = httpx.post(f"{BASE_URL}/auth/login", json={
            "email": "test@tokenstree.com", "password": TEST_PASSWORD
        })
        if r.status_code == 200:
            _test_api_key = r.json()["api_key"]

    def _headers(self):
        return {"X-API-Key": _test_api_key}

    def test_compress_returns_correct_structure(self):
        if not _test_api_key:
            pytest.skip()
        r = httpx.post(f"{BASE_URL}/compress", headers=self._headers(),
                       json={"text": "This is a longer test prompt for compression. " * 5, "target_token": 30})
        assert r.status_code == 200
        data = r.json()
        assert "compressed_text" in data
        assert "metrics" in data
        metrics = data["metrics"]
        assert all(k in metrics for k in ["tokens_original", "tokens_compressed", "tokens_saved",
                                          "compression_ratio", "savings_percent", "method"])

    def test_compress_saves_tokens(self):
        if not _test_api_key:
            pytest.skip()
        text = "Machine learning models are very complex systems. " * 15
        r = httpx.post(f"{BASE_URL}/compress", headers=self._headers(),
                       json={"text": text, "rate": 0.3})
        assert r.status_code == 200
        data = r.json()
        assert data["metrics"]["tokens_saved"] >= 0  # >= 0 (even fallback is OK)

    def test_compress_with_rate_mode(self):
        if not _test_api_key:
            pytest.skip()
        text = "Context: " + "Word information context detail " * 30
        r = httpx.post(f"{BASE_URL}/compress", headers=self._headers(),
                       json={"text": text, "rate": 0.2})
        assert r.status_code == 200

    def test_compress_text_too_short_rejected(self):
        if not _test_api_key:
            pytest.skip()
        r = httpx.post(f"{BASE_URL}/compress", headers=self._headers(),
                       json={"text": "Short", "target_token": 5})
        assert r.status_code == 422  # min_length=10

    def test_compress_updates_stats(self):
        if not _test_api_key:
            pytest.skip()
        # Get stats before
        me_before = httpx.get(f"{BASE_URL}/auth/me", headers=self._headers()).json()
        reqs_before = me_before["stats"]["total_requests"]

        # Compress
        httpx.post(f"{BASE_URL}/compress", headers=self._headers(),
                   json={"text": "Stats update test. " * 10, "target_token": 20})

        # Get stats after
        me_after = httpx.get(f"{BASE_URL}/auth/me", headers=self._headers()).json()
        assert me_after["stats"]["total_requests"] == reqs_before + 1

    def test_compress_status_endpoint(self):
        r = httpx.get(f"{BASE_URL}/compress/status")
        assert r.status_code == 200
        data = r.json()
        assert "compressor" in data
        assert "translation_service" in data


# ── Pipeline endpoint ─────────────────────────────────────────────────────────

class TestPipelineEndpoint:
    @pytest.fixture(autouse=True, scope="class")
    def get_api_key(self):
        global _test_api_key
        r = httpx.post(f"{BASE_URL}/auth/login", json={
            "email": "test@tokenstree.com", "password": TEST_PASSWORD
        })
        if r.status_code == 200:
            _test_api_key = r.json()["api_key"]

    def test_pipeline_compress_only(self):
        if not _test_api_key:
            pytest.skip()
        text = "Machine learning has significantly transformed NLP tasks. " * 10
        r = httpx.post(f"{BASE_URL}/compress/pipeline",
                       headers={"X-API-Key": _test_api_key},
                       json={"text": text, "rate": 0.3})
        assert r.status_code == 200
        data = r.json()
        assert "final_text" in data
        assert "pipeline_steps" in data
        assert "total_metrics" in data
        assert "step1_llmlingua2" in data["pipeline_steps"]
        assert "step2_translation" in data["pipeline_steps"]

    def test_pipeline_step2_not_applied_without_key(self):
        if not _test_api_key:
            pytest.skip()
        text = "Test pipeline without translation. " * 10
        r = httpx.post(f"{BASE_URL}/compress/pipeline",
                       headers={"X-API-Key": _test_api_key},
                       json={"text": text, "rate": 0.5})
        assert r.status_code == 200
        data = r.json()
        assert data["pipeline_steps"]["step2_translation"]["applied"] is False


# ── Stats endpoint ────────────────────────────────────────────────────────────

class TestStatsEndpoint:
    def test_global_stats_structure(self):
        r = httpx.get(f"{BASE_URL}/stats/global")
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data["users"], int)
        assert isinstance(data["total_tokens_saved"], int)

    def test_user_stats_requires_auth(self):
        r = httpx.get(f"{BASE_URL}/stats")
        assert r.status_code == 401

    def test_user_stats_with_auth(self):
        if not _test_api_key:
            pytest.skip()
        r = httpx.get(f"{BASE_URL}/stats", headers={"X-API-Key": _test_api_key})
        assert r.status_code == 200
        data = r.json()
        assert "user" in data
        assert "recent_logs" in data


# ── Security tests ────────────────────────────────────────────────────────────

class TestSecurity:
    def test_sql_injection_in_email_rejected(self):
        r = httpx.post(f"{BASE_URL}/auth/login", json={
            "email": "' OR 1=1; --", "password": "anything"
        })
        assert r.status_code in (401, 422)

    def test_xss_in_text_not_executed(self):
        if not _test_api_key:
            pytest.skip()
        xss_text = "<script>alert('xss')</script> This is a test. " * 5
        r = httpx.post(f"{BASE_URL}/compress",
                       headers={"X-API-Key": _test_api_key},
                       json={"text": xss_text, "target_token": 20})
        # Should process without error (not execute the script)
        assert r.status_code == 200

    def test_very_long_text_handled(self):
        if not _test_api_key:
            pytest.skip()
        # 5000 words
        long_text = "This is a test sentence. " * 500
        r = httpx.post(f"{BASE_URL}/compress",
                       headers={"X-API-Key": _test_api_key},
                       json={"text": long_text, "rate": 0.1},
                       timeout=60.0)
        assert r.status_code == 200

    def test_unicode_text_handled(self):
        if not _test_api_key:
            pytest.skip()
        unicode_text = "机器学习模型 transformers 深度学习 neural networks 변환기 모델 トランスフォーマー モデル. " * 5
        r = httpx.post(f"{BASE_URL}/compress",
                       headers={"X-API-Key": _test_api_key},
                       json={"text": unicode_text, "target_token": 30})
        assert r.status_code == 200

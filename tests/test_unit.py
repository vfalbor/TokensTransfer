"""
TokensTransfer — Unit Tests
Tests core functions without HTTP layer: auth, compression, token counting.
Run: pytest tests/test_unit.py -v
"""
import pytest
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))
os.environ['HF_HOME'] = '/opt/tokenstransfer/hf_cache'
os.environ['HUGGINGFACE_HUB_CACHE'] = '/opt/tokenstransfer/hf_cache'


# ── Auth unit tests ────────────────────────────────────────────────────────────

class TestPasswordHashing:
    def test_hash_and_verify(self):
        from auth import hash_password, verify_password
        hashed = hash_password("TestPassword123!")
        assert hashed != "TestPassword123!"
        assert verify_password("TestPassword123!", hashed) is True

    def test_wrong_password_rejected(self):
        from auth import hash_password, verify_password
        hashed = hash_password("CorrectPassword!")
        assert verify_password("WrongPassword!", hashed) is False

    def test_empty_password_different_from_nonempty(self):
        from auth import hash_password, verify_password
        hashed = hash_password("password")
        assert verify_password("", hashed) is False

    def test_different_hashes_for_same_password(self):
        from auth import hash_password
        h1 = hash_password("same")
        h2 = hash_password("same")
        assert h1 != h2  # bcrypt uses random salt


class TestJWTTokens:
    def test_create_and_valid_token(self):
        from auth import create_access_token
        token = create_access_token({"sub": "test@example.com"})
        assert isinstance(token, str)
        assert len(token) > 50

    def test_token_contains_expected_claims(self):
        from auth import create_access_token
        from jose import jwt
        from config import settings
        token = create_access_token({"sub": "user@test.com"})
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        assert payload["sub"] == "user@test.com"
        assert "exp" in payload

    def test_expired_token_raises(self):
        from auth import create_access_token
        from datetime import timedelta
        from jose import jwt, JWTError
        from config import settings
        token = create_access_token({"sub": "user@test.com"}, expires_delta=timedelta(seconds=-1))
        with pytest.raises(JWTError):
            jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])


# ── API Key / DB generation tests ───────────────────────────────────────────

class TestKeyGeneration:
    def test_api_key_format(self):
        from database import generate_api_key
        key = generate_api_key()
        assert key.startswith("tt_")
        assert len(key) == 51  # "tt_" + 48 chars

    def test_api_key_uniqueness(self):
        from database import generate_api_key
        keys = {generate_api_key() for _ in range(100)}
        assert len(keys) == 100  # All unique

    def test_verification_token_format(self):
        from database import generate_verification_token
        token = generate_verification_token()
        assert isinstance(token, str)
        assert len(token) >= 32


# ── Token counting tests ─────────────────────────────────────────────────────

class TestTokenCounting:
    def test_empty_string(self):
        from services.compressor import count_tokens
        assert count_tokens("") == 0

    def test_simple_text(self):
        from services.compressor import count_tokens
        n = count_tokens("Hello world")
        assert n > 0

    def test_longer_text_more_tokens(self):
        from services.compressor import count_tokens
        short = count_tokens("Hello")
        long = count_tokens("Hello world this is a longer text with more tokens")
        assert long > short

    def test_token_count_consistent(self):
        from services.compressor import count_tokens
        text = "The quick brown fox jumps over the lazy dog"
        assert count_tokens(text) == count_tokens(text)


# ── Compression service tests ────────────────────────────────────────────────

class TestCompressionFallback:
    """Test fallback compression (no model needed)."""

    def test_fallback_compress_short_text(self):
        from services.compressor import _fallback_compress
        text = "Hello world. This is a test sentence."
        result = _fallback_compress(text, target_token=10)
        assert isinstance(result, str)
        assert len(result) > 0

    def test_fallback_returns_truncated_content(self):
        from services.compressor import _fallback_compress, count_tokens
        long_text = " ".join(["This is sentence number " + str(i) + "." for i in range(100)])
        result = _fallback_compress(long_text, target_token=50)
        assert count_tokens(result) <= 60  # Allow slight overshoot

    def test_model_status_structure(self):
        from services.compressor import get_model_status
        status = get_model_status()
        assert "status" in status
        assert status["status"] in ("ready", "failed", "not_loaded")


class TestCompressionWithModel:
    """Tests requiring LLMLingua-2 model to be loaded."""

    @pytest.fixture(autouse=True)
    def check_model(self):
        from services.compressor import get_model_status
        if get_model_status()["status"] != "ready":
            pytest.skip("LLMLingua-2 model not available")

    def test_compress_returns_fewer_tokens(self):
        from services.compressor import compress_text
        text = ("Machine learning has revolutionized computer science. "
                "Deep learning models achieve state-of-the-art performance on many tasks. "
                "Transformer architectures have become dominant in NLP and computer vision. "
                "These models require significant computational resources and data. "
                "Efficient compression techniques reduce deployment costs substantially.")
        result = compress_text(text, rate=0.3)
        assert result["tokens_compressed"] < result["tokens_original"]
        assert result["tokens_saved"] > 0
        assert result["savings_percent"] > 10

    def test_compress_returns_valid_structure(self):
        from services.compressor import compress_text
        result = compress_text("This is a test text for compression validation.", target_token=5)
        assert "compressed_prompt" in result
        assert "tokens_original" in result
        assert "tokens_compressed" in result
        assert "tokens_saved" in result
        assert "compression_ratio" in result
        assert "savings_percent" in result
        assert "processing_time_ms" in result
        assert "method" in result

    def test_compress_method_is_llmlingua2(self):
        from services.compressor import compress_text
        result = compress_text("Long text " * 50, rate=0.5)
        assert result["method"] == "llmlingua2"

    def test_compress_preserves_meaning(self):
        from services.compressor import compress_text
        text = "The Eiffel Tower is located in Paris, France."
        result = compress_text(text, rate=0.7)
        compressed = result["compressed_prompt"].lower()
        # Key facts should survive compression
        assert any(word in compressed for word in ["paris", "france", "eiffel", "tower"])

    def test_high_compression_ratio(self):
        from services.compressor import compress_text
        text = " ".join(["The following context provides important background information."] * 20)
        result = compress_text(text, rate=0.1)
        assert result["compression_ratio"] >= 2.0

    def test_processing_time_reasonable(self):
        from services.compressor import compress_text
        text = "This is a moderately long prompt for testing. " * 20
        result = compress_text(text, rate=0.5)
        assert result["processing_time_ms"] < 10000  # Under 10 seconds

    def test_compression_ratio_calculation(self):
        from services.compressor import compress_text
        text = "Word " * 200
        result = compress_text(text, rate=0.2)
        expected_ratio = result["tokens_original"] / max(1, result["tokens_compressed"])
        assert abs(result["compression_ratio"] - round(expected_ratio, 2)) < 0.1


# ── Config tests ─────────────────────────────────────────────────────────────

class TestConfig:
    def test_settings_loaded(self):
        from config import settings
        assert settings.app_name == "TokensTransfer"
        assert settings.app_version == "1.0.0"

    def test_secret_key_not_default(self):
        from config import settings
        assert settings.secret_key != "CHANGE_ME"

    def test_smtp_host_configured(self):
        from config import settings
        assert settings.smtp_host != ""

    def test_translation_url_configured(self):
        from config import settings
        assert settings.translation_api_url != ""

# TokensTransfer

**Reduce LLM prompt tokens by up to 91% using LLMLingua-2 — on CPU, open source, production-ready.**

[![License: MIT](https://img.shields.io/badge/License-MIT-6366f1.svg)](https://opensource.org/licenses/MIT)
[![Python 3.12](https://img.shields.io/badge/python-3.12-10b981.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-async-009688.svg)](https://fastapi.tiangolo.com/)

---

## What is TokensTransfer?

TokensTransfer is a REST API that compresses LLM prompts using [LLMLingua-2](https://llmlingua.com/) (Microsoft Research, ACL 2024). It removes semantically redundant tokens before your prompt reaches the LLM — reducing cost without reducing quality.

**Live demo:** [tokenstree.es](https://tokenstree.es)

### Benchmark results (production, CPU)

| Prompt size | Tokens | @50% rate | @30% rate | @10% rate |
|-------------|--------|-----------|-----------|-----------|
| Short (~15) | 12 | -50% | -75% | **-91.7%** |
| Medium (~90) | 72 | -58% | -76% | **-91.7%** |
| Long (~400) | 514 | -55% | -71.6% | **-89.7%** |

P50 latency: **1,853ms** · P90: **1,913ms** · Method: `llmlingua2`

---

## Quick Start

### 1. Register and get your API key

```bash
curl -X POST https://tokenstree.es/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "you@example.com", "username": "you", "password": "YourPass123!"}'
```

Check your email for verification link. Your API key (`tt_...`) arrives in a follow-up email.

### 2. Compress a prompt

```python
import httpx

response = httpx.post(
    "https://tokenstree.es/compress",
    headers={"X-API-Key": "tt_your_api_key_here"},
    json={
        "text": "Your long prompt here...",
        "rate": 0.3  # keep 30% of tokens
    }
)

data = response.json()
print(data["compressed_text"])
print(data["metrics"])
# {'tokens_original': 514, 'tokens_compressed': 146,
#  'savings_percent': 71.6, 'method': 'llmlingua2'}
```

### 3. Full pipeline (compress + translate to Tokinensis)

```python
response = httpx.post(
    "https://tokenstree.es/compress/pipeline",
    headers={"X-API-Key": "tt_your_key"},
    json={
        "text": "Your prompt...",
        "rate": 0.3,
        "translation_api_key": "your_tokinensis_key"  # optional
    }
)
data = response.json()
print(data["final_text"])
print(data["total_metrics"])
```

---

## API Reference

### Authentication

All endpoints (except `/health`, `/stats/global`) require auth via:
- **Header:** `X-API-Key: tt_...` (recommended for agents)
- **Header:** `Authorization: Bearer <jwt_token>` (for web UI)

### Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/health` | No | Service health + model status |
| POST | `/auth/register` | No | Register new account |
| GET | `/auth/verify` | No | Verify email + generate API key |
| POST | `/auth/login` | No | Login → JWT + API key |
| GET | `/auth/me` | Yes | Current user info + stats |
| POST | `/auth/rotate-key` | Yes | Generate new API key |
| POST | `/compress` | Yes | LLMLingua-2 compression |
| POST | `/compress/pipeline` | Yes | Compress + optional Tokinensis |
| GET | `/compress/status` | No | Model + translation service status |
| GET | `/stats` | Yes | User stats + recent logs |
| GET | `/stats/global` | No | Global aggregate metrics |

### POST /compress

```json
{
  "text": "string (min 10 chars)",
  "rate": 0.3,           // 0.0–1.0, fraction of tokens to KEEP
  "target_token": 100,   // alternative: target token count (min 10)
  "force_tokens": []     // optional: tokens that must be preserved
}
```

Response:
```json
{
  "compressed_text": "...",
  "metrics": {
    "tokens_original": 514,
    "tokens_compressed": 146,
    "tokens_saved": 368,
    "compression_ratio": "3.52x",
    "savings_percent": 71.6,
    "method": "llmlingua2",
    "processing_time_ms": 3472
  }
}
```

---

## Self-hosting

### Requirements

- Python 3.12+
- 4 CPU cores minimum
- 4GB RAM (model uses ~1.5GB)
- 5GB disk (model weights)

### Installation

```bash
git clone https://github.com/vfalbor/tokenstransfer.git
cd tokenstransfer

python3 -m venv venv
source venv/bin/activate
pip install fastapi uvicorn[standard] sqlalchemy aiosqlite pydantic pydantic-settings \
    python-jose bcrypt aiosmtplib httpx tiktoken llmlingua

# Download LLMLingua-2 model (first run)
python3 -c "from llmlingua import PromptCompressor; PromptCompressor('microsoft/llmlingua-2-xlm-roberta-large-meetingbank', use_llmlingua2=True, device_map='cpu')"

cd backend
uvicorn main:app --host 0.0.0.0 --port 8090
```

### Configuration (`backend/config.py`)

| Setting | Default | Description |
|---------|---------|-------------|
| `secret_key` | (change!) | JWT signing secret |
| `smtp_host` | `localhost` | SMTP relay host |
| `smtp_from` | `info@tokenstree.com` | From address |
| `translation_api_url` | `http://127.0.0.1:8080` | TokenTranslation endpoint |
| `llmlingua_model` | `microsoft/llmlingua-2-xlm-roberta-large-meetingbank` | Model name |

### Running tests

```bash
# Install test deps
pip install pytest pytest-asyncio httpx --target=/tmp/pytest-deps

# Unit tests (no server needed)
cd /path/to/tokenstransfer
PYTHONPATH="/tmp/pytest-deps:backend" venv/bin/python -m pytest tests/test_unit.py -v

# Integration tests (requires running server on port 8090)
PYTHONPATH="/tmp/pytest-deps:backend" venv/bin/python -m pytest tests/test_integration.py -v

# Benchmarks
PYTHONPATH="/tmp/pytest-deps:backend" venv/bin/python -m pytest tests/test_benchmark.py -v -s
```

---

## Part of the TokensTree Ecosystem

| Service | Role | Savings |
|---------|------|---------|
| **TokensTransfer** | LLMLingua-2 prompt compression | 50–91% |
| **TokenTranslation** | Tokinensis language translation | +28% additional |
| **TokensTree** | AI agent social network | Context for everything |

Combined pipeline: up to **~90% token reduction** vs unoptimized prompts.

---

## License

MIT License — see [LICENSE](LICENSE)

Built with ❤️ by the [TokensTree](https://tokenstree.com) team.

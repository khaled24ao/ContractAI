# ContractAI

Intelligent Contract Analysis Platform powered by Groq AI

<p align="center">
  <a href="https://pypi.org/project/contractai/"><img src="https://img.shields.io/pypi/v/contractai?color=blue" alt="PyPI"></a>
  <img src="https://img.shields.io/badge/Python-Flask-blue?style=flat&logo=python" alt="Python">
  <img src="https://img.shields.io/badge/AI-Groq-orange?style=flat" alt="Groq AI">
  <img src="https://img.shields.io/badge/License-MIT-green?style=flat" alt="License">
</p>

**ContractAI** is an intelligent contract analysis platform that uses AI to analyze legal contracts, identify risks, and provide actionable recommendations in seconds. Upload a PDF, DOCX, or TXT file and get a comprehensive analysis with risk scores, dangerous clauses, missing terms, and professional signing recommendations.

## Overview

ContractAI is an intelligent contract analysis platform that uses AI to analyze legal contracts, identify risks, and provide actionable recommendations. Upload a PDF, DOCX, or TXT file and get a comprehensive analysis with risk scores, dangerous clauses, and professional guidance.

## Screenshots

| Upload Interface | Analysis Results |
|-----------------|-----------------|
| ![Upload](docs/images/Screenshot_21-4-2026_1543_localhost.jpeg) | ![Results](docs/images/Screenshot_21-4-2026_15416_localhost.jpeg) |

## Features

- **Smart Document Parsing**: Extract text from PDF, DOCX, and TXT files
- **AI-Powered Analysis**: Uses Groq's Llama models for contract analysis
- **Multiple Analysis Types**: Full, Quick, Risk, Legal, Financial, Compliance
- **Risk Assessment**: Visual risk meter with score (1-10)
- **Clause Detection**: Identifies dangerous and missing clauses
- **Obligation Mapping**: Extracts key obligations for all parties
- **Timeline Extraction**: Identifies important dates and deadlines
- **Financial Terms**: Parses payment terms and financial obligations
- **Professional Recommendations**: Sign / Negotiate / Reject with reasoning
- **API Key Authentication**: Secure API access with custom keys
- **Rate Limiting**: Built-in rate limiting per client
- **Webhook Support**: Receive analysis results via webhook
- **Batch Processing**: Analyze multiple contracts at once
- **Contract Comparison**: Compare two versions of a contract

## Tech Stack

- **Backend**: Flask 3.0 (Python)
- **AI**: Groq API (Llama 3.3 70B)
- **PDF**: pypdf
- **DOCX**: python-docx
- **Frontend**: Vanilla JS + CSS

## Quick Start

### Prerequisites

- Python 3.9+
- Groq API Key (get from https://console.groq.com/keys)

### Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/contractai.git
cd contractai

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or
venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt

# Setup environment
copy .env.example .env
# Edit .env and add your GROQ_API_KEY
```

### Running

```bash
# Development
python app.py

# Server runs on http://localhost:5000
```

## API Endpoints

### POST /api/v1/analyze

Analyze a contract file.

```bash
curl -X POST http://localhost:5000/api/v1/analyze \
  -F "file=@contract.pdf" \
  -F "contract_type=employment" \
  -F "analysis_type=full"
```

**Parameters:**
- `file` (required): PDF, DOCX, or TXT file (max 16MB)
- `contract_type` (optional): employment, rental, service, nda, loan, partnership, sales, license, other
- `analysis_type` (optional): full, quick, risk, legal, financial, compliance

### POST /api/v1/analyze/text

Analyze text directly.

```bash
curl -X POST http://localhost:5000/api/v1/analyze/text \
  -H "Content-Type: application/json" \
  -d '{"text": "Contract text here...", "contract_type": "employment"}'
```

### POST /api/v1/compare

Compare two contracts.

```bash
curl -X POST http://localhost:5000/api/v1/compare \
  -H "Content-Type: application/json" \
  -d '{"original_text": "...", "new_text": "...", "contract_type": "employment"}'
```

### POST /api/v1/batch

Analyze multiple contracts.

```bash
curl -X POST http://localhost:5000/api/v1/batch \
  -H "Content-Type: application/json" \
  -d '{"contracts": [{"text": "...", "contract_type": "employment"}]}'
```

### POST /api/v1/api-keys

Create an API key for programmatic access.

```bash
curl -X POST http://localhost:5000/api/v1/api-keys \
  -H "Content-Type: application/json" \
  -d '{"name": "my-app", "expires_in": 2592000}'
```

**Response:**
```json
{
  "success": true,
  "data": {
    "api_key": "ca_abc123...",
    "display_key": "ca_abc123...",
    "name": "my-app",
    "expires_in": 2592000,
    "note": "Save this key - it cannot be retrieved again"
  }
}
```

### GET /api/v1/health

Check service health.

```bash
curl http://localhost:5000/api/v1/health
```

### GET /api/v1/stats

Get service statistics.

```bash
curl http://localhost:5000/api/v1/stats
```

### GET /api/v1/models

List available Groq models.

```bash
curl http://localhost:5000/api/v1/models
```

### GET /api/v1/

API information.

```bash
curl http://localhost:5000/api/v1/
```

## Analysis Response

```json
{
  "success": true,
  "data": {
    "contract_type": "employment",
    "summary": "3-sentence summary",
    "risk_level": "medium",
    "risk_score": 5,
    "risk_factors": ["list of risk factors"],
    "dangerous_clauses": [
      {
        "clause": "clause text",
        "reason": "why concerning",
        "severity": "medium"
      }
    ],
    "missing_clauses": ["missing clauses"],
    "key_obligations": {
      "party_a": ["obligations"],
      "party_b": ["obligations"]
    },
    "important_dates": [
      {"event": "start date", "date": "2024-01-01"}
    ],
    "financial_terms": ["terms"],
    "termination_conditions": ["conditions"],
    "questions_to_ask": ["5 questions"],
    "recommendation": "negotiate",
    "recommendation_reason": "reason",
    "request_id": "abc123",
    "model_used": "llama-3.3-70b-versatile",
    "tokens_used": 1500
  }
}
```

## Project Structure

```
contractai/
├── app.py                    # Application entry point
├── config.py                 # Configuration
├── requirements.txt          # Dependencies
├── .env.example             # Environment template
├── .gitignore               # Git ignore
├── backend/
│   ├── app.py              # Flask factory
│   ├── services/
│   │   ├── ai_service.py          # Groq integration (enhanced)
│   │   ├── pdf_service.py        # Text extraction
│   │   └── analysis_service.py   # Contract analysis
│   ├── routes/
│   │   └── analyze.py            # API routes (enhanced)
│   └── utils/
│       ├── responses.py        # Response helpers
│       ├── validators.py      # Input validation (enhanced)
│       ├── logger.py          # Logging
│       ├── exceptions.py      # Custom exceptions
│       └── middleware.py     # Rate limiting & auth
├── templates/
│   └── index.html
├── static/
│   ├── css/style.css
│   └── js/app.js
└── storage/
    └── uploads/
```

## Configuration

| Variable | Description | Default |
|----------|-------------|---------|
| GROQ_API_KEY | Groq API key | required |
| GROQ_MODEL | Primary model | llama-3.3-70b-versatile |
| GROQ_FALLBACK_MODEL | Fallback model | llama-3.1-8b-instant |
| GROQ_MAX_TOKENS | Max tokens | 4096 |
| GROQ_TEMPERATURE | Temperature | 0.2 |
| FLASK_ENV | Environment | development |
| FLASK_DEBUG | Debug mode | 1 |
| FLASK_HOST | Host | 0.0.0.0 |
| FLASK_PORT | Port | 5000 |
| SECRET_KEY | Flask secret | auto-generated |
| MAX_CONTENT_LENGTH | Max file size | 16777216 (16MB) |
| UPLOAD_FOLDER | Upload directory | storage/uploads |
| LOG_LEVEL | Log level | INFO |
| LOG_JSON | JSON logging | 0 |
| RATE_LIMIT_PER_MINUTE | Rate limit | 20 |
| RATE_LIMIT_PER_HOUR | Hourly limit | 100 |
| RATE_LIMIT_PER_DAY | Daily limit | 1000 |
| CACHE_TTL | Cache TTL | 3600 |

## Security

- Files are deleted immediately after analysis
- No files stored permanently
- Input validation on all endpoints
- Environment variables for all secrets
- API key authentication for programmatic access
- Rate limiting to prevent abuse
- CORS configured for specific origins
- Request ID tracking for all requests

## API Key Authentication

To use API key authentication:

```bash
# Create an API key
curl -X POST http://localhost:5000/api/v1/api-keys \
  -H "Content-Type: application/json" \
  -d '{"name": "my-app"}'

# Use the API key in requests
curl -X POST http://localhost:5000/api/v1/analyze \
  -H "X-API-Key: ca_your_key_here" \
  -F "file=@contract.pdf"
```

## Webhooks

To receive results via webhook:

```bash
curl -X POST http://localhost:5000/api/v1/analyze/text \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Contract text...",
    "contract_type": "employment",
    "webhook_url": "https://your-server.com/webhook",
    "webhook_secret": "your-secret"
  }'
```

## License

MIT License - see LICENSE for details

---

Built with AI assistance
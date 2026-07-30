# Graduated Autonomy Engine (GAE)

Enterprise AI Governance Platform for managing, monitoring, and governing AI model behavior through graduated autonomy levels.

## Tech Stack

- **Python 3.11**
- **FastAPI** — API framework
- **SQLAlchemy** — ORM
- **Alembic** — Database migrations
- **SQLite** — Database
- **Pydantic v2** — Data validation
- **Jinja2** — Template engine
- **Docker** — Containerization

## Project Structure

```
app/
├── main.py                  # FastAPI application entry point
├── api/                     # API layer
│   ├── dependencies.py      # Dependency injection
│   └── routes/              # Route handlers
├── core/                    # Core configuration
│   ├── config.py            # Application settings
│   ├── logging.py           # Logging setup
│   └── security.py          # Security utilities
├── database/                # Database layer
│   ├── base.py              # Declarative base
│   └── session.py           # Session management
├── models/                  # SQLAlchemy models
├── schemas/                 # Pydantic schemas
├── services/                # Business logic
├── repositories/            # Data access layer
├── utils/                   # Utility functions
├── templates/               # Jinja2 templates
└── static/                  # Static files
policies/                    # Policy definitions
logs/                        # Application logs
tests/                       # Test suite
docs/                        # Documentation
migrations/                  # Alembic migrations
```

## Installation

1. Clone the repository:
   ```bash
   git clone <repository-url>
   cd Graduated-Autonomy-Engine
   ```

2. Create a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # Linux/Mac
   venv\Scripts\activate     # Windows
   ```

3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. Copy environment variables:
   ```bash
   cp .env.example .env
   ```

## Run

```bash
uvicorn app.main:app --reload
```

The API will be available at `http://localhost:8000`.

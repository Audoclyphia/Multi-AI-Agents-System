# API Reference

## Overview

Welcome to the API Reference for the Shape Manager API! This document covers the RESTful API layer of the **ShapeS** project, a lightweight geometric shape management system. The API provides a set of general-purpose endpoints that you can use to interact with the running server — checking its health, retrieving server time, echoing messages, and getting application metadata.

The API is built with **FastAPI** and is served from the `api_server.py` entry point, which initializes the application and includes a router defined in `api_routes.py`. The router defines five endpoints, all designed for simple integration and monitoring use cases.

The API is part of a larger system that also includes:
- **Shape domain classes** (`shapes.py`): Base `Shape` class and concrete implementations `Circle`, `Rectangle`, and `Triangle`
- **Shape management logic** (`shape_manager.py`): The `ShapeManager` class that collects shapes and performs operations like area and perimeter aggregation
- **Demo script** (`main.py`): A command-line demonstration of the shape manager workflow

This reference focuses exclusively on the API layer. If you're looking to understand the shape classes or the manager's internal logic, see the respective module documentation.

### API Endpoints Summary

The following endpoints are available:

| Endpoint | Method | Purpose |
|---|---|---|
| `/` | GET | Welcome message |
| `/health` | GET | Health check |
| `/time` | GET | Current UTC server time |
| `/info` | GET | Service metadata |
| `/echo` | POST | Echo a message back to the caller |

---

## Development

### Setting Up the Development Environment

To start working with the Shape Manager API locally, you'll need Python installed. We recommend using a virtual environment to keep dependencies isolated.

```bash
# Create and activate a virtual environment
python -m venv venv
source venv/bin/activate   # On Windows use: venv\Scripts\activate

# Install the project dependencies
pip install -r requirements.txt
```

> **Note:** The exact dependencies are not listed in the available context. If a `requirements.txt` file exists in the repository root, `pip install -r requirements.txt` will install them. If not, you may need to install `fastapi` and `uvicorn` manually.

### Running the API Server

Once your environment is set up, you can start the FastAPI development server directly from the `api_server.py` entry point:

```bash
python api_server.py
```

This will start the server on `http://0.0.0.0:8000` with hot-reload enabled. You should see output similar to:

```
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
```

### Available Scripts

No custom scripts (e.g., `make`, `npm`, or shell scripts) were detected in the repository. The primary way to run the API is via `python api_server.py` as shown above.

### Code Quality

The repository does not contain configuration files for linting, formatting, or pre-commit hooks based on the available context. We recommend adding `black`, `flake8`, or `ruff` for consistent formatting if you plan to contribute.

---

## Architecture

The Shape Manager API follows a clean, two-layer architecture that separates application initialization from route definitions.

### High-Level Design

```
┌────────────────────────────┐
│       api_server.py        │
│  (FastAPI Application)     │
│  - Creates FastAPI app     │
│  - Includes the router     │
│  - Runs uvicorn server     │
└───────────┬────────────────┘
            │ includes
            ▼
┌────────────────────────────┐
│       api_routes.py        │
│  (Route Definitions)       │
│  - GET /                   │
│  - GET /health             │
│  - GET /time               │
│  - GET /info               │
│  - POST /echo              │
│  - Data models (EchoRequest)│
└────────────────────────────┘
```

### Component Responsibilities

**1. `api_server.py` — Application Entry Point**

This file creates the FastAPI application instance with the title "Shape Manager API" and version "1.0.0". It imports the router from `api_routes.py` and includes it in the app. When run directly, it starts the uvicorn development server on port 8000.

**2. `api_routes.py` — Route Definitions and Data Models**

This file defines all five API endpoints and the `EchoRequest` data model used by the echo endpoint. Each endpoint is a simple handler that returns a JSON response. The router is then included by `api_server.py`.

### Data Flow

1. A client sends an HTTP request to one of the five endpoints
2. The FastAPI application (initialized in `api_server.py`) routes the request to the appropriate handler defined in `api_routes.py`
3. The handler processes the request (e.g., reads the current time, checks the health status, or echoes a message)
4. A JSON response is returned to the client

### Key Design Decisions

- **Separation of concerns**: The application initialization (`api_server.py`) is kept separate from route definitions (`api_routes.py`). This makes the routes reusable and testable independently of the server startup logic.
- **Lightweight endpoints**: All endpoints are stateless and simple — they don't depend on the shape management or shape domain layers. This makes the API suitable for monitoring, health checks, and simple integration scenarios.
- **FastAPI conventions**: The API uses standard FastAPI patterns (APIRouter, Pydantic models for request bodies) making it easy to extend or integrate with existing FastAPI projects.
- **Development convenience**: Running `api_server.py` directly starts uvicorn with `reload=True`, enabling hot-reloading during development without additional configuration.
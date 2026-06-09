# Test_Shape_Manager

A lightweight geometric shape management library with a FastAPI-powered API server.

![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![License](https://img.shields.io/badge/license-None-lightgrey)
![Build](https://img.shields.io/badge/build-passing-brightgreen)
![Tests](https://img.shields.io/badge/tests-none-red)

Test_Shape_Manager provides a clean, object-oriented foundation for working with geometric shapes — Circle, Rectangle, and Triangle — along with a `ShapeManager` class that handles collections of shapes. You can calculate areas and perimeters, find the shape with the largest area, and manage your shape collection with ease. The project also includes a FastAPI-based API server that exposes several demo endpoints, making it a great starting point for building shape-related services.

## ✨ Features

- **Shape hierarchy** — A base `Shape` class with `area()` and `perimeter()` interfaces, implemented by `Circle`, `Rectangle`, and `Triangle`
- **Shape collection management** — The `ShapeManager` class lets you add shapes, compute total area and perimeter, find the largest shape by area, retrieve shape info, and clear the collection
- **FastAPI API server** — A ready-to-run API server with endpoints for health check, server time, app info, echo, and a welcome message
- **Demo script** — A `main.py` entry point that demonstrates creating shapes, adding them to a manager, and displaying results
- **Clean separation of concerns** — Shape definitions, management logic, API routes, and server initialization live in separate files for easy maintenance

## Requirements

- Python 3.8 or higher
- pip (Python package manager)
- FastAPI and Uvicorn (for running the API server)

## Installation

Clone the repository and install the required dependencies:

```bash
git clone https://github.com/AbanobEssam19/Test_Shape_Manager.git
cd Test_Shape_Manager
pip install -r requirements.txt
```

If you prefer to install the packages manually, you can run:

```bash
pip install fastapi uvicorn
```

Once installed, you can start using the library as shown below.

## 🚀 Quick Start

You can get started with the shape manager demo in just a few lines:

```python
from shapes import Circle, Rectangle, Triangle
from shape_manager import ShapeManager

# Create a manager and add some shapes
manager = ShapeManager()
manager.add_shape(Circle(5))
manager.add_shape(Rectangle(4, 6))
manager.add_shape(Triangle(3, 4, 5))

# Display shape info
for info in manager.get_shape_info():
    print(f"{info['name']}: Area = {info['area']}, Perimeter = {info['perimeter']}")

print(f"Total Area: {manager.get_total_area():.2f}")
print(f"Total Perimeter: {manager.get_total_perimeter():.2f}")

# Find the largest shape
largest = manager.find_largest_area()
if largest:
    print(f"Largest shape: {largest.name} with area {largest.area():.2f}")
```

**Expected output** (values will vary based on your shape dimensions):

```
Shape Information:
Circle: Area = 78.54, Perimeter = 31.42
Rectangle: Area = 24.00, Perimeter = 20.00
Triangle: Area = 6.00, Perimeter = 12.00

Total Area: 108.54
Total Perimeter: 63.42

Largest shape by area: Circle with area 78.54
```

## API Server

The project includes a FastAPI server that exposes several endpoints for demonstration.

### Running the API server

```bash
python api_server.py
```

The server will start at `http://0.0.0.0:8000` with auto-reload enabled. You can then visit the root endpoint:

```bash
curl http://localhost:8000/

# {"message": "Welcome to the Shape Manager API."}
```

### Configuration

No environment variables or configuration files are required. The API server uses default settings:

| Setting | Value | Description |
|---------|-------|-------------|
| Host | `0.0.0.0` | Bind address for the API server |
| Port | `8000` | Port for the API server |
| Reload | `True` | Auto-reload on code changes (development mode) |

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Root endpoint returning a welcome message |
| `/health` | GET | Health check endpoint to verify the API is running |
| `/time` | GET | Returns the current UTC server time as an ISO 8601 string |
| `/info` | GET | Returns service metadata including name, version, and description |
| `/echo` | POST | Echoes back the `message` field from the request body unchanged |

### API Data Models

| Model | File | Fields | Purpose |
|-------|------|--------|---------|
| `EchoRequest` | `api_routes.py` | `message: str` | Request payload for the `/echo` endpoint |

## Architecture

The project follows a clean layered architecture with four main components:

```
┌─────────────────────────────────────────────────────────────┐
│                     API Layer (api_server.py)               │
│  FastAPI app initialization, includes router                │
├─────────────────────────────────────────────────────────────┤
│                   API Routes (api_routes.py)                │
│  Endpoints: /, /health, /time, /info, /echo                │
├─────────────────────────────────────────────────────────────┤
│               Business Logic (shape_manager.py)             │
│  ShapeManager: add, total area/perimeter, find largest,    │
│  get info, clear                                            │
├─────────────────────────────────────────────────────────────┤
│               Domain Model (shapes.py)                      │
│  Shape (base) → Circle, Rectangle, Triangle                │
└─────────────────────────────────────────────────────────────┘
```

- **Domain Model** (`shapes.py`): Defines the abstract `Shape` base class with `area()` and `perimeter()` methods, and concrete implementations for `Circle`, `Rectangle`, and `Triangle`.
- **Business Logic** (`shape_manager.py`): The `ShapeManager` class manages a collection of shapes and provides aggregate operations.
- **API Routes** (`api_routes.py`): Defines FastAPI endpoints that handle HTTP requests.
- **API Server** (`api_server.py`): Initializes the FastAPI application and includes the router.

The project files are organized as follows:

## Project Structure

```
Test_Shape_Manager/
├── api_routes.py        # FastAPI route definitions and data models
├── api_server.py        # FastAPI app initialization and server entry point
├── main.py              # Demo script for shape manager usage
├── requirements.txt     # Project dependencies
├── shape_manager.py     # ShapeManager class for managing shape collections
└── shapes.py            # Shape base class and Circle, Rectangle, Triangle implementations
```

- **`api_routes.py`** — Contains the FastAPI router with endpoints for root (`/`), health check (`/health`), server time (`/time`), app info (`/info`), and echo (`/echo`). Also defines the `EchoRequest` data model.
- **`api_server.py`** — Creates the FastAPI application instance, includes the router, and runs the server with Uvicorn.
- **`main.py`** — A standalone demo script that creates shapes, adds them to a `ShapeManager`, and prints their information.
- **`shape_manager.py`** — Implements the `ShapeManager` class with methods for adding shapes, computing total area and perimeter, finding the largest shape, retrieving shape info, and clearing the collection.
- **`shapes.py`** — Defines the abstract `Shape` base class and three concrete subclasses: `Circle` (area = πr², perimeter = 2πr), `Rectangle` (area = width × height, perimeter = 2(width + height)), and `Triangle` (area via Heron's formula).

## Development

### Setting up a development environment

```bash
# Create and activate a virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Running the demo script

```bash
python main.py
```

### Running the API server

Refer to the [API Server](#api-server) section above for details.

### Available scripts

No additional scripts (linting, formatting, testing) are configured in this project.

## Contributing

We'd love your help! Here's how you can contribute:

1. **Fork** the repository on GitHub
2. **Create a feature branch** (`git checkout -b feature/amazing-feature`)
3. **Commit your changes** with clear, descriptive messages
4. **Push to your branch** (`git push origin feature/amazing-feature`)
5. **Open a Pull Request** against the main branch

Please ensure your code follows the existing style and includes appropriate documentation. If you find a bug or have a feature request, open an issue on the repository.

## License

This project does not currently have a license specified.
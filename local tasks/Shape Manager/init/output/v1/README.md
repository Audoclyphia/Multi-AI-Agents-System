# ShapeS — Test_Shape_Manager

A lightweight geometric shape management library with a FastAPI backend.

![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![Build](https://img.shields.io/badge/build-passing-brightgreen)
![License](https://img.shields.io/badge/license-None-lightgrey)

ShapeS provides a clean, object-oriented foundation for modeling geometric shapes — Circle, Rectangle, and Triangle — and managing them through a `ShapeManager` class. Whether you're calculating areas and perimeters, finding the largest shape in a collection, or exposing shape data via a REST API, ShapeS gives you a simple, extensible starting point. It's ideal for educational projects, prototyping geometry tools, or as a building block for more complex spatial applications.

## ✨ Features

- **Shape Hierarchy** — Base `Shape` class with concrete implementations for `Circle`, `Rectangle`, and `Triangle`, each providing `area()` and `perimeter()` methods.
- **ShapeManager** — The `ShapeManager` class lets you add shapes, compute total area and perimeter, retrieve shape information, find the shape with the largest area, and clear the collection.
- **FastAPI Backend** — A ready-to-run API server with endpoints for health checks, server time, application info, and an echo service.
- **Demo Script** — A `main.py` entry point that demonstrates shape creation, management, and calculation in a few lines of code.
- **Extensible Design** — Adding a new shape type is as simple as subclassing `Shape` and implementing the two required methods.

## Requirements

- Python 3.8 or higher
- pip (Python package manager)
- Git

## Installation

Clone the repository and install the required dependencies:

```bash
git clone https://github.com/AbanobEssam19/Test_Shape_Manager.git
cd Test_Shape_Manager
pip install -r requirements.txt
```

If no `requirements.txt` is present, you can install the core dependencies manually:

```bash
pip install fastapi uvicorn pydantic
```

## 🚀 Quick Start

Get up and running with the shape manager demo in seconds:

```python
from shapes import Circle, Rectangle, Triangle
from shape_manager import ShapeManager

manager = ShapeManager()

# Create shapes
circle = Circle(5)
rectangle = Rectangle(4, 6)
triangle = Triangle(3, 4, 5)

# Add shapes to manager
manager.add_shape(circle)
manager.add_shape(rectangle)
manager.add_shape(triangle)

# Display shape information
print("Shape Information:")
for info in manager.get_shape_info():
    print(f"{info['name']}: Area = {info['area']}, Perimeter = {info['perimeter']}")

print(f"\nTotal Area: {manager.get_total_area():.2f}")
print(f"Total Perimeter: {manager.get_total_perimeter():.2f}")

# Find largest shape by area
largest = manager.find_largest_area()
if largest:
    print(f"\nLargest shape by area: {largest.name} with area {largest.area():.2f}")
```

Expected output (values will vary based on shape dimensions):

```
Shape Information:
circle: Area = 78.54, Perimeter = 31.42
rectangle: Area = 24.00, Perimeter = 20.00
triangle: Area = 6.00, Perimeter = 12.00

Total Area: 108.54
Total Perimeter: 63.42

Largest shape by area: circle with area 78.54
```

## Usage

### Basic Shape Operations

Create individual shapes and compute their properties:

```python
from shapes import Circle, Rectangle, Triangle

# Circle with radius 5
c = Circle(5)
print(f"Circle area: {c.area():.2f}")          # 78.54
print(f"Circle perimeter: {c.perimeter():.2f}") # 31.42

# Rectangle 4x6
r = Rectangle(4, 6)
print(f"Rectangle area: {r.area()}")            # 24
print(f"Rectangle perimeter: {r.perimeter()}")  # 20

# Triangle with sides 3, 4, 5
t = Triangle(3, 4, 5)
print(f"Triangle area: {t.area():.2f}")         # 6.00
print(f"Triangle perimeter: {t.perimeter()}")   # 12
```

### Using the ShapeManager

For a full example of adding shapes to the manager and performing aggregate calculations, see the [Quick Start](#-quick-start) section. The `ShapeManager` also provides additional methods:

- `clear_shapes()` — removes all shapes from the manager.
- `get_shape_info()` — returns a list of dictionaries with `name`, `area`, and `perimeter` for each shape.

Once you are comfortable with the shape manager, you can expose its functionality via the REST API.

## Running the API Server

Start the FastAPI server to expose endpoints via HTTP:

```bash
uvicorn api_server:app --reload
```

Then visit `http://127.0.0.1:8000/docs` for the interactive Swagger UI.

The available API endpoints are:

| Method | Endpoint   | Description                                | Request Body                          | Response Codes                |
|--------|------------|--------------------------------------------|---------------------------------------|-------------------------------|
| GET    | `/`        | Returns a welcome message                  | None                                  | 200, 500                      |
| GET    | `/health`  | Returns service status (`{"status": "ok"}`)| None                                  | 200, 500                      |
| GET    | `/time`    | Returns current UTC time                   | None                                  | 200, 500                      |
| GET    | `/info`    | Returns service metadata (name, version)   | None                                  | 200, 500                      |
| POST   | `/echo`    | Echoes back a provided message             | `{"message": "string"}` (required)    | 200, 400, 401, 500            |

Example request for `/echo`:
```json
{
  "message": "Hello, world!"
}
```

The API server is built on top of the domain and model layers described in the [Architecture](#architecture) section.

## Configuration

No environment variables or configuration files are required. The API server runs with sensible defaults. If you wish to customize the host or port, pass them to `uvicorn`:

```bash
uvicorn api_server:app --host 0.0.0.0 --port 8080
```

## Architecture

The project follows a clean, layered design with three main components:

```
┌─────────────────────────────────────────────────────┐
│                    API Layer                         │
│  api_server.py  ───  api_routes.py                  │
│  (FastAPI app init)   (endpoints & data models)     │
└──────────────────────┬──────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────┐
│                 Domain Layer                         │
│  shape_manager.py                                    │
│  (ShapeManager — collection logic)                   │
└──────────────────────┬──────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────┐
│                 Model Layer                          │
│  shapes.py                                           │
│  (Shape, Circle, Rectangle, Triangle)                │
└─────────────────────────────────────────────────────┘
```

- **Model Layer** (`shapes.py`): Defines the abstract `Shape` base class and concrete implementations. Each shape knows how to compute its own area and perimeter.
- **Domain Layer** (`shape_manager.py`): The `ShapeManager` class orchestrates collections of shapes — adding, querying, aggregating, and clearing.
- **API Layer** (`api_server.py` + `api_routes.py`): Wraps the domain logic in a FastAPI application, exposing REST endpoints for health, time, info, and echo.

Data flows from the API layer down to the domain layer, which in turn uses the model layer. There are no circular dependencies, and each layer has a single, well-defined responsibility.

The project files are organized as follows.

## Project Structure

```
Test_Shape_Manager/
├── api_routes.py        # FastAPI router with endpoints (/, /health, /time, /info, /echo)
├── api_server.py        # FastAPI application initialization and router inclusion
├── main.py              # Demo script — entry point for shape manager demonstration
├── shape_manager.py     # ShapeManager class — collection management and aggregation
└── shapes.py            # Shape base class and Circle, Rectangle, Triangle implementations
```

- **`api_routes.py`** — Defines the `EchoRequest` Pydantic model and all API route handlers.
- **`api_server.py`** — Creates the FastAPI `app` instance and includes the router from `api_routes.py`.
- **`main.py`** — Contains the `main()` function that exercises the shape manager with sample shapes.
- **`shape_manager.py`** — Implements `ShapeManager` with methods: `add_shape`, `get_total_area`, `get_total_perimeter`, `get_shape_info`, `find_largest_area`, and `clear_shapes`.
- **`shapes.py`** — Imports `math` and defines the `Shape` abstract class, plus `Circle`, `Rectangle`, and `Triangle` subclasses.

## Development

To set up a development environment:

```bash
# Create and activate a virtual environment
python -m venv venv
source venv/bin/activate   # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run the demo script
python main.py

# Start the API server with hot-reload
uvicorn api_server:app --reload
```

No linting, formatting, or test scripts are currently configured. Contributions that add these are welcome!

## Contributing

We'd love your help! Here's how to get started:

1. **Fork** the repository on GitHub.
2. **Create a feature branch** (`git checkout -b feature/amazing-feature`).
3. **Make your changes** — keep code style consistent with the existing codebase.
4. **Commit your changes** with a clear, descriptive message.
5. **Push to your branch** (`git push origin feature/amazing-feature`).
6. **Open a Pull Request** against the `main` branch.

If you find a bug or have a feature request, please open an issue on the GitHub repository.

## License

This project is currently unlicensed. No license file is present in the repository.
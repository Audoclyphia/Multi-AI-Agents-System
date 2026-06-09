# System Architecture

## Overview

Welcome to the **ShapeS** system! This document describes the architecture of the **Test_Shape_Manager** project, a Python-based geometric shape management system that provides both a programmatic API and a web API for working with shapes. The system allows you to create, manage, and query geometric shapes—Circle, Rectangle, and Triangle—while calculating properties like area and perimeter.

The project is organized into five core files, each with a distinct responsibility:

- **`shapes.py`** — Defines the base `Shape` class and its concrete implementations (`Circle`, `Rectangle`, `Triangle`)
- **`shape_manager.py`** — Implements the `ShapeManager` class for managing a collection of shapes
- **`api_routes.py`** — Defines the FastAPI routes and data models for the web API
- **`api_server.py`** — Initializes the FastAPI application and includes the API router
- **`main.py`** — Provides a demo script for executing shape management operations

Whether you're integrating the shape management logic into your own Python application or consuming the API endpoints, you'll find everything you need to get started quickly.

---

## Development

Getting started with development on the ShapeS system is straightforward. Below you'll find the steps to set up your environment and the available commands.

### Setting Up the Development Environment

Since the project uses Python, we recommend creating a virtual environment first:

```bash
# Create and activate a virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

> **Note:** If a `requirements.txt` file is not present, you can install the core dependencies manually: `pip install fastapi uvicorn`.

### Running the Application

The project provides two main entry points:

1. **Run the demo script** — Executes the shape manager demo from the command line:
   ```bash
   python main.py
   ```

2. **Run the API server** — Starts the FastAPI web server:
   ```bash
   python api_server.py
   ```
   This will start the server on `http://0.0.0.0:8000` with hot-reload enabled.

### Available Scripts

| Script | Purpose |
|--------|---------|
| `python main.py` | Runs the shape manager demo with sample shapes |
| `python api_server.py` | Starts the FastAPI API server on port 8000 |

No additional linting, formatting, or pre-commit hooks have been detected in this project.

---

## Architecture

The ShapeS system follows a clean, layered architecture that separates concerns between geometric modeling, shape management, and API serving. Let's walk through the key components and how they interact.

### Component Overview

The system consists of three main layers:

1. **Geometric Model Layer** (`shapes.py`) — Defines the shape class hierarchy
2. **Management Layer** (`shape_manager.py`) — Provides collection management and aggregation operations
3. **API Layer** (`api_routes.py` + `api_server.py`) — Exposes the management functionality via REST endpoints

### Class Hierarchy

The shape hierarchy is built around a base `Shape` class with three concrete implementations:

```mermaid
classDiagram
    direction TB

    namespace shapes {
        class Shape {
            <<Abstract>>
            +name: str
            +__init__(name) void
            +area() float
            +perimeter() float
        }
        class Circle {
            +radius: float
            +__init__(radius) void
            +area() float
            +perimeter() float
        }
        class Rectangle {
            +width: float
            +height: float
            +__init__(width, height) void
            +area() float
            +perimeter() float
        }
        class Triangle {
            +a: float
            +b: float
            +c: float
            +__init__(a, b, c) void
            +area() float
            +perimeter() float
        }
    }

    namespace management {
        class ShapeManager {
            +shapes: list
            +__init__() void
            +add_shape(shape) void
            +get_total_area() float
            +get_total_perimeter() float
            +get_shape_info() list
            +find_largest_area() Shape
            +clear_shapes() void
        }
    }

    %% Corrected inheritance: parent <|-- child
    Shape <|-- Circle
    Shape <|-- Rectangle
    Shape <|-- Triangle

    %% Association: ShapeManager manages Shape objects
    ShapeManager "1" -- "0..*" Shape : manages
```

- **`Shape`** (base class) — Defines the abstract interface with `area()` and `perimeter()` methods
- **`Circle`** — Inherits from `Shape`; calculates area as `πr²` and perimeter as `2πr`
- **`Rectangle`** — Inherits from `Shape`; calculates area as `width × height` and perimeter as `2 × (width + height)`
- **`Triangle`** — Inherits from `Shape`; calculates area using Heron's formula

### Shape Management Flow

The `ShapeManager` class orchestrates operations on a collection of shapes. Here's how shapes flow through the system:

```mermaid
sequenceDiagram
    autonumber
    participant Main as "main.py"
    participant SM as "ShapeManager"
    participant C as "Circle"
    participant R as "Rectangle"
    participant T as "Triangle"
    
    Main->>+SM: __init__()
    SM-->>-Main: manager
    
    Main->>+C: __init__(5)
    C-->>-Main: circle
    Main->>+R: __init__(4, 6)
    R-->>-Main: rectangle
    Main->>+T: __init__(3, 4, 5)
    T-->>-Main: triangle
    
    note over Main,SM: Add shapes to manager
    Main->>+SM: add_shape(circle)
    SM-->>-Main: ok
    Main->>+SM: add_shape(rectangle)
    SM-->>-Main: ok
    Main->>+SM: add_shape(triangle)
    SM-->>-Main: ok
    
    Main->>+SM: get_shape_info()
    loop For each shape
        SM->>+C: area()
        C-->>-SM: area_val
        SM->>+C: perimeter()
        C-->>-SM: perim_val
    end
    SM-->>-Main: [{name, area, perim}]
    
    Main->>+SM: get_total_area()
    loop For each shape
        SM->>+C: area()
        C-->>-SM: area_val
    end
    SM-->>-Main: total_area
    
    Main->>+SM: get_total_perimeter()
    loop For each shape
        SM->>+C: perimeter()
        C-->>-SM: perim_val
    end
    SM-->>-Main: total_perimeter
    
    Main->>+SM: find_largest_area()
    loop For each shape
        SM->>+C: area()
        C-->>-SM: area_val
    end
    SM-->>-Main: largest_shape
```

The `ShapeManager` provides these key operations:

| Operation | Description |
|-----------|-------------|
| `add_shape(shape)` | Adds a shape to the collection |
| `get_total_area()` | Returns the sum of all shapes' areas |
| `get_total_perimeter()` | Returns the sum of all shapes' perimeters |
| `get_shape_info()` | Returns a list of dictionaries with name, area, and perimeter for each shape |
| `find_largest_area()` | Returns the shape with the largest area (or `None` if empty) |
| `clear_shapes()` | Removes all shapes from the collection |

### API Server Request Flow

When the API server is running, requests flow through the FastAPI framework to the appropriate handler:

```mermaid
sequenceDiagram
    %% source: Context #1, #3 - api_server.py creates FastAPI app, imports router
    %% source: Context #2 (Cluster_2) - API routes defined in api_routes.py
    %% source: Context #3 - endpoint details: root, health, server_time, echo, app_info
    %% source: Context #4 - endpoint names and purposes

    actor Client as "HTTP Client"
    participant FastAPI as "FastAPI App"
    participant Router as "API Router"
    participant Endpoints as "Endpoint Handlers"

    Client->>+FastAPI: HTTP Request
    FastAPI->>+Router: route request
    Router->>+Endpoints: dispatch to handler

    alt GET / (root)
        Endpoints-->>Router: {"message": "Shape Manager API"}
    else GET /health (health_check)
        Endpoints-->>Router: {"status": "ok"}
    else GET /server-time (server_time)
        Endpoints-->>Router: {"utc_time": "2025-01-01T00:00:00+00:00"}
    else POST /echo (echo)
        Endpoints-->>Router: {"echoed": request_body}
    else GET /app-info (app_info)
        Endpoints-->>Router: {"title": "Shape Manager API", "version": "1.0.0"}
    end

    Router-->>-FastAPI: JSON Response
    FastAPI-->>-Client: JSON Response
```

The `api_server.py` file creates a FastAPI app instance and includes the router from `api_routes.py`. The API exposes the following endpoints:

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/` | GET | Returns a welcome message |
| `/health` | GET | Returns service health status |
| `/time` | GET | Returns the current UTC time |
| `/info` | GET | Returns service metadata (name, version, description) |
| `/echo` | POST | Echoes back a message sent in the request body |

The `EchoRequest` data model (defined in `api_routes.py`) accepts a `message` field for the echo endpoint.

### System Architecture Overview

Here's a high-level view of how all the components fit together:

```mermaid
architecture-beta
    %% Source: Context #1 (entry points: main.py, api_server.py), #3 (api_server imports router, shapes hierarchy), #6 (class inheritance), #4 (file summaries)
    
    group api_tier[API Tier]
    service api_server(logos:python)[FastAPI Server] in api_tier
    service api_routes(logos:python)[API Routes] in api_tier

    group logic_tier[Business Logic]
    service shape_manager(logos:python)[ShapeManager] in logic_tier

    group shape_tier[Shape Hierarchy]
    service shape(server)[Shape] in shape_tier
    service circle(server)[Circle] in shape_tier
    service rectangle(server)[Rectangle] in shape_tier
    service triangle(server)[Triangle] in shape_tier

    %% api_server imports router from api_routes (Context #3)
    api_server:R --> L:api_routes

    %% shape_manager uses shape base (Context #1, main.py imports shapes and shape_manager)
    shape_manager:B --> T:shape

    %% Inheritance: Circle, Rectangle, Triangle inherit from Shape (Context #6, class relationships)
    circle:B --> T:shape
    rectangle:B --> T:shape
    triangle:B --> T:shape
```

### Design Decisions

- **FastAPI for the API layer** — Chosen for its automatic OpenAPI documentation, async support, and modern Python features
- **Abstract base class pattern** — The `Shape` class uses `NotImplementedError` to enforce that subclasses implement `area()` and `perimeter()`, ensuring a consistent interface
- **Separation of concerns** — Shape definitions, management logic, and API routing are kept in separate files, making the codebase easy to test and extend
- **Demo as a separate entry point** — The `main.py` demo script showcases the shape manager without needing the API server running, which is great for quick experimentation
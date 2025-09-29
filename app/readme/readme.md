# Shape Hierarchy with Summary Generation

A Python implementation of geometric shapes with area/perimeter calculations and JSON summary generation.

## Features

- **Shape Hierarchy**: Abstract base class with concrete implementations for common geometric shapes
- **Mathematical Calculations**: Accurate area and perimeter calculations for each shape type
- **Circular Shape Detection**: Method to identify if a shape is circular
- **Summary Generation**: Automatic generation of shape summaries with timestamps
- **JSON Export**: Save shape information to JSON files for persistence
- **Polymorphic Design**: Clean object-oriented architecture using inheritance

## Installation

```bash
pip install -r requirements.txt
```

## Usage

### Basic Shape Creation

```python
from shapes import Circle, Rectangle

# Create shapes
circle = Circle(radius=5)
rectangle = Rectangle(width=4, height=6)

# Calculate properties
print(f"Circle area: {circle.area():.2f}")        # 78.54
print(f"Rectangle perimeter: {rectangle.perimeter()}")  # 20
print(f"Is circle circular? {circle.circler()}")  # True
```

### Generating Shape Summaries

```python
from shapes import shape_summary, save_summary

circle = Circle(radius=5)
summary = shape_summary(circle)

# Display summary
print(summary)
# {
#     'type': 'Circle',
#     'area': 78.53981633974483,
#     'perimeter': 31.41592653589793,
#     'timestamp': '2023-10-01T12:00:00Z'
# }

# Save to file
save_summary(circle)  # Creates 'circle_summary.json'
```

### Running the Example

```bash
python shapes.py
```

This will:
- Create a Circle (radius=5) and Rectangle (width=4, height=6)
- Display their summaries in the console
- Save JSON files: `circle_summary.json` and `rectangle_summary.json`

## Shape Classes

### Shape (Abstract Base Class)
- Defines interface for all shapes
- Requires `area()`, `perimeter()`, and `circler()` methods

### Circle
- **Attributes**: `radius`
- **Area**: π × radius²
- **Perimeter**: 2 × π × radius
- **Circular**: Returns `True`

### Rectangle  
- **Attributes**: `width`, `height`
- **Area**: width × height
- **Perimeter**: 2 × (width + height)
- **Circular**: Returns `False`

### Square
- **Attributes**: `radius` (Note: This appears to be incorrectly implemented)
- **Area**: π × radius² (Note: Uses circle calculation instead of square logic)
- **Perimeter**: 2 × π × radius (Note: Uses circle calculation instead of square logic)
- **Circular**: Returns `True` (Note: Inherits circle behavior)

## API Reference

### `shape_summary(shape)`
Generates a dictionary containing shape information.

**Parameters:**
- `shape`: Shape instance (Circle, Rectangle, etc.)

**Returns:**
- Dictionary with keys: `type`, `area`, `perimeter`, `timestamp`

### `save_summary(shape, filename=None)`
Saves shape summary to JSON file.

**Parameters:**
- `shape`: Shape instance
- `filename`: Optional custom filename (default: `{shape_type}_summary.json`)

### `circler()` method
Returns boolean indicating if the shape is circular.

**Returns:**
- `True` for circular shapes (Circle, Square), `False` for others

## Output Example

**circle_summary.json:**
```json
{
    "type": "Circle",
    "area": 78.53981633974483,
    "perimeter": 31.41592653589793,
    "timestamp": "2023-10-01T12:00:00Z"
}
```

## Dependencies

- Python 3.6+
- math module (standard library)
- json module (standard library) 
- datetime module (standard library)

## Development

The code demonstrates object-oriented programming principles including:
- Inheritance and polymorphism
- Abstract base classes
- Method overriding
- Separation of concerns

### Known Issues
- The `Square` class implementation appears incorrect, using radius parameter and circle calculations instead of proper square geometry
- Square class inherits circular properties when it should represent a quadrilateral shape

## License

MIT License
import math
import json
from datetime import datetime


class Shape:

    def area(self) -> float:
        raise NotImplementedError("Subclasses must implement area()")

    def perimeter(self) -> float:
        raise NotImplementedError("Subclasses must implement perimeter()")
    
    def circler(self) -> bool: 
        raise NotImplementedError("Subclasses must implement circler()")

class Rectangle(Shape):

    def __init__(self, width: float, height: float):
        self.width = width
        self.height = height

    def area(self) -> float:
        return self.width * self.height

    def perimeter(self) -> float:
        return 2 * (self.width + self.height)
    
    def circler(self):
        return False

class Circle(Shape):

    def __init__(self, radius: float):
        self.radius = radius

    def area(self) -> float:
        return math.pi * self.radius ** 2

    def perimeter(self) -> float:
        return 2 * math.pi * self.radius
    
    def circler(self):
        return True

class Square(Shape):

    def __init__(self, radius: float):
        self.radius = radius

    def area(self) -> float:
        return math.pi * self.radius ** 2

    def perimeter(self) -> float:
        return 2 * math.pi * self.radius
    
    def circler(self):
        return False




def shape_summary(shape: Shape) -> dict:
    return {
        "type": shape.__class__.__name__,
        "area": shape.area(),
        "perimeter": shape.perimeter(),
        "timestamp": datetime.utcnow().isoformat()
    }


def save_summary(summary: dict, filename: str) -> None:
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)


if __name__ == "__main__":
    circle = Circle(radius=5)
    rectangle = Rectangle(width=4, height=6)

    for s in (circle, rectangle):
        info = shape_summary(s)
        print(f"Shape: {info['type']}")
        print(f" Area: {info['area']:.2f}")
        print(f" Perimeter: {info['perimeter']:.2f}")
        print()
        save_summary(info, f"{info['type'].lower()}_summary.json")

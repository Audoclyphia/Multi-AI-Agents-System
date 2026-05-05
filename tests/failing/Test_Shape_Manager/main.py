from shapes import Circle, Rectangle, Triangle
from shape_manager import ShapeManager

def main():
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

if __name__ == "__main__":
    print("trying the shape manager")
    main()
    print("Done!!!")
    print("test")
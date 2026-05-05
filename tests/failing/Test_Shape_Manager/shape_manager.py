from shapes import Circle, Rectangle, Triangle

class ShapeManager:
    def __init__(self):
        self.shapes = []
    
    def add_shape(self, shape):
        self.shapes.append(shape)
    
    def get_total_area(self):
        return sum(shape.area() for shape in self.shapes)
    
    def get_total_perimeter(self):
        return sum(shape.perimeter() for shape in self.shapes)
    
    def get_shape_info(self):
        info = []
        print("I am in get shape info...")
        for shape in self.shapes:
            info.append({
                'name': shape.name,
                'area': round(shape.area(), 2),
            })
        print(info)
        return info
    
    def find_largest_area(self):
        if not self.shapes:
            return None
        return max(self.shapes, key=lambda s: s.area())
    
    def clear_shapes(self):
        self.shapes.clear()
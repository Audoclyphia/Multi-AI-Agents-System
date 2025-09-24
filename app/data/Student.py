from .Person import Person

class Student(Person):
    def __init__(self, name, age, student_id):
        super().__init__(name, age)
        self.student_id = student_id

    def study(self):
        return f"{self.name} is studying hard!"

    def greet(self):
        return f"Hi, I'm {self.name}, a student with ID {self.student_id}."


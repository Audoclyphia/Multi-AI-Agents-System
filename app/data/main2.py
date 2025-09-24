from .Student import Student, Person

person1 = Person("Alice", 30)
print(person1.greet())

student1 = Student("Bob", 20, "S12345")
print(student1.greet())
print(student1.study())
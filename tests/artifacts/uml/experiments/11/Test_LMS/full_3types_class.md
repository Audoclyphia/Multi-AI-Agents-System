<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace model_user_related {
        class User {
            <<Abstract>>
            -id: Long
            -email: String
            -password: String
            -role: Role
        }
        class Admin {
            +Admin()
        }
        class Instructor {
            +Instructor()
        }
        class Student {
            -attendedLessons: List~Lesson~
        }
        class Role {
            <<Enumeration>>
            USER
            ADMIN
            INSTRUCTOR
            STUDENT
        }
    }

    namespace model_course_related {
        class Course {
            -id: Long
            -name: String
            -instructor: Instructor
            -students: List~Student~
            -lessons: List~Lesson~
        }
        class Lesson {
            -id: Long
            -title: String
            -otp: String
            -course: Course
        }
        class FileEntity {
            -id: Long
            -fileName: String
            -filePath: String
            -course: Course
        }
    }

    namespace model_course_related_assignment_related {
        class Assignment {
            -id: Long
            -title: String
            -course: Course
        }
        class AssignmentSubmission {
            -id: Long
            -grade: Double
            -assignment: Assignment
            -student: Student
        }
    }

    namespace model_course_related_quiz_related {
        class Quiz {
            -id: Long
            -title: String
            -course: Course
        }
        class Question {
            -id: Long
            -text: String
            -quiz: Quiz
        }
        class QuizSubmission {
            -id: Long
            -grade: Double
            -quiz: Quiz
            -student: Student
        }
    }

    namespace repository {
        class UserRepo {
            <<Interface>>
            +findByEmail(String): Optional~User~
        }
        class AdminRepo {
            <<Interface>>
        }
        class InstructorRepo {
            <<Interface>>
        }
        class StudentRepo {
            <<Interface>>
        }
        class CourseRepo {
            <<Interface>>
        }
        class AssignmentRepo {
            <<Interface>>
        }
    }

    User <|-- Admin
    User <|-- Instructor
    User <|-- Student

    Course "1" *-- "0..*" Lesson : contains
    Course "1" *-- "0..*" FileEntity : contains
    Course "1" *-- "0..*" Assignment : contains
    Course "1" *-- "0..*" Quiz : contains

    Assignment "1" *-- "0..*" AssignmentSubmission : receives
    Student "1" *-- "0..*" AssignmentSubmission : submits

    Quiz "1" *-- "0..*" Question : contains
    Quiz "1" *-- "0..*" QuizSubmission : receives
    Student "1" *-- "0..*" QuizSubmission : submits

    Student "1" o-- "0..*" Lesson : attends

    UserRepo ..> User
    AdminRepo ..> Admin
    InstructorRepo ..> Instructor
    StudentRepo ..> Student
    CourseRepo ..> Course
    AssignmentRepo ..> Assignment
```

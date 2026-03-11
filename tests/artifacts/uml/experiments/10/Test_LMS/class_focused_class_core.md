<!-- repo=repo://AbanobEssam19/Test_LMS  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace model_user_related {
        class User {
            <<Abstract>>
            -id: Long
            -firstName: String
            -lastName: String
            -email: String
            -password: String
            -role: Role
        }

        class Student {
            -attendedLessons: List~Lesson~
            -assignments: List~AssignmentSubmission~
            -quizzes: List~QuizSubmission~
        }

        class Instructor {
            -courses: List~Course~
        }

        class Admin {
        }
    }

    namespace model_course_related {
        class Course {
            -id: Long
            -name: String
            -instructor: Instructor
            -students: List~Student~
            -lessons: List~Lesson~
            -files: List~FileEntity~
            -assignments: List~Assignment~
            -quizzes: List~Quiz~
            -questions: List~Question~
        }

        class Lesson {
            -id: Long
            -title: String
            -otp: String
            -course: Course
            -attendingStudents: List~Student~
        }

        class FileEntity {
            -id: Long
            -name: String
            -filePath: String
            -course: Course
        }
    }

    namespace model_assignment_related {
        class Assignment {
            -id: Long
            -title: String
            -description: String
            -course: Course
            -submissions: List~AssignmentSubmission~
        }

        class AssignmentSubmission {
            -id: Long
            -student: Student
            -assignment: Assignment
            -grade: Double
            -file: String
        }
    }

    namespace model_quiz_related {
        class Quiz {
            -id: Long
            -course: Course
            -submissions: List~QuizSubmission~
            -questions: List~Question~
        }

        class QuizSubmission {
            -id: Long
            -student: Student
            -quiz: Quiz
            -grade: Double
        }

        class Question {
            -id: Long
            -text: String
            -correctAnswer: String
            -course: Course
            -quiz: Quiz
        }
    }

    namespace model {
        class Notification {
            -id: Long
            -message: String
            -user: User
            -read: boolean
            -timestamp: LocalDateTime
        }

        class Role {
            <<Enumeration>>
            ADMIN
            INSTRUCTOR
            STUDENT
        }
    }

    User <|-- Student
    User <|-- Instructor
    User <|-- Admin

    Course "1" -- "*" Student : enrolled in
    Course "1" -- "*" Lesson : contains
    Course "1" -- "*" FileEntity : has
    Course "1" -- "*" Assignment : has
    Course "1" -- "*" Quiz : has
    Course "1" -- "*" Question : has
    Instructor "1" -- "*" Course : teaches
    Assignment "1" -- "*" AssignmentSubmission : receives
    Student "1" -- "*" AssignmentSubmission : submits
    Quiz "1" -- "*" QuizSubmission : receives
    Student "1" -- "*" QuizSubmission : submits
    Quiz "1" -- "*" Question : contains
    Lesson "1" -- "*" Student : attended by
    Notification "1" -- "*" User : sent to

    Student ~~ Instructor
    Instructor ~~ Admin
```

<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace model_user_related {
        class User {
            <<Abstract>>
            +id: Long
            +firstName: String
            +lastName: String
            +email: String
            +password: String
            +role: Role
        }
        class Student {
            +attendedLessons: List~Lesson~
        }
        class Instructor {
            +courses: List~Course~
        }
        class Admin {
        }
        class Role {
        }
    }

    namespace model_course_related {
        class Course {
            +title: String
            +description: String
            +instructor: Instructor
            +students: List~Student~
            +lessons: List~Lesson~
            +files: List~FileEntity~
        }
        class Lesson {
            +title: String
            +otp: String
        }
        class FileEntity {
            +name: String
            +filePath: String
        }
    }

    namespace model_course_related_assignment_related {
        class Assignment {
            +title: String
            +description: String
            +dueDate: LocalDateTime
            +course: Course
        }
        class AssignmentSubmission {
            +grade: Double
            +filePath: String
        }
    }

    namespace model_course_related_quiz_related {
        class Quiz {
            +title: String
            +course: Course
        }
        class QuizSubmission {
            +grade: Double
        }
        class Question {
            +text: String
            +options: List~String~
            +correctAnswerIndex: int
        }
    }

    namespace controller {
        class CourseController {
            +addCourse()
            +addFileToCourse()
            +enrollStudent()
        }
        class AssignmentController {
            +addAssignment()
            +submitAssignment()
        }
        class AuthenticationController {
            +signup()
            +signin()
        }
        class AdminController {
            +addAdmin()
            +setUserRole()
        }
    }

    %% Inheritance Hierarchy
    Student --|> User
    Instructor --|> User
    Admin --|> User

    %% Core Associations
    Course "1" --> "1" Instructor : taught_by
    Course "1" --> "*" Student : enrolled_by
    Course "1" --> "*" Lesson : contains
    Course "1" --> "*" FileEntity : has
    Course "1" --> "*" Assignment : contains
    Course "1" --> "*" Quiz : contains

    Assignment "1" --> "*" AssignmentSubmission : submitted_for
    AssignmentSubmission "1" --> "1" Student : submitted_by

    Quiz "1" --> "*" Question : contains
    Quiz "1" --> "*" QuizSubmission : submitted_for
    QuizSubmission "1" --> "1" Student : submitted_by
    QuizSubmission "1" --> "1" Quiz : for

    Student "1" --> "*" Lesson : attends

    %% Service Dependencies (simplified)
    CourseController ..> Course : manages
    AssignmentController ..> Assignment : manages
    AuthenticationController ..> User : authenticates
    AdminController ..> User : manages
```

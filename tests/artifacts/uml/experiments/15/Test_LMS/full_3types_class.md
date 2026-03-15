<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
classDiagram
    direction TB
    
    %% Core entity inheritance hierarchy
    namespace model_user_related {
        class User {
            <<Abstract>>
            -id: Long
            -email: String
            -password: String
            -role: Role
        }
        class Admin {
        }
        class Instructor {
        }
        class Student {
        }
        class Role {
            <<Enumeration>>
        }
    }

    namespace model_course_related {
        class Course {
            -id: Long
            -title: String
            -description: String
        }
        class Lesson {
            -id: Long
            -title: String
            -otp: String
        }
        class FileEntity {
        }
    }

    namespace model_course_related_assignment_related {
        class Assignment {
        }
        class AssignmentSubmission {
        }
    }

    namespace model_course_related_quiz_related {
        class Quiz {
        }
        class Question {
        }
        class QuizSubmission {
        }
    }

    namespace controller {
        class CourseController {
        }
        class AdminController {
        }
        class InstructorController {
        }
        class StudentController {
        }
        class AssignmentController {
        }
        class QuizController {
        }
        class QuestionController {
        }
        class LessonController {
        }
        class AuthenticationController {
        }
        class NotificationController {
        }
    }

    namespace model {
        class Notification {
        }
    }

    %% Inheritance relationships
    Admin <|-- User
    Instructor <|-- User
    Student <|-- User

    %% Key associations (model level)
    Course "1" --* "0..*" Lesson : contains
    Course "1" --* "0..*" Assignment : contains
    Course "1" --* "0..*" Quiz : contains
    Course "1" --* "0..*" FileEntity : contains
    Quiz "1" --* "0..*" Question : contains
    Assignment "1" --* "0..*" AssignmentSubmission : has submissions
    Quiz "1" --* "0..*" QuizSubmission : has submissions
    Instructor "1" --* "0..*" Course : teaches
    Student "0..*" --* "0..*" Course : enrolled in
    Notification "1" -- "0..*" User : sent to

    %% Controllers depend on entities
    CourseController ..> Course
    AdminController ..> Admin
    InstructorController ..> Instructor
    StudentController ..> Student
    AssignmentController ..> Assignment
    AssignmentController ..> AssignmentSubmission
    QuizController ..> Quiz
    QuizController ..> QuizSubmission
    QuestionController ..> Question
    LessonController ..> Lesson
    NotificationController ..> Notification
```

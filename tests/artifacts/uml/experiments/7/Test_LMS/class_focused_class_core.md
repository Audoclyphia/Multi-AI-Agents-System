<!-- repo=repo://AbanobEssam19/Test_LMS  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    %% User hierarchy and core relationships
    class User {
        <<Abstract>>
        +getId(): int
        +getEmail(): String
        +getName(): String
        +getRole(): Role
    }

    class Admin {
        <<Entity>>
    }

    class Instructor {
        <<Entity>>
    }

    class Student {
        <<Entity>>
    }

    class Role {
        <<Enumeration>>
        ADMIN
        INSTRUCTOR
        STUDENT
    }

    %% Course and related components
    class Course {
        <<Entity>>
    }

    class Lesson {
        <<Entity>>
    }

    class FileEntity {
        <<Entity>>
    }

    class Assignment {
        <<Entity>>
    }

    class AssignmentSubmission {
        <<Entity>>
    }

    class Quiz {
        <<Entity>>
    }

    class Question {
        <<Entity>>
    }

    class QuizSubmission {
        <<Entity>>
    }

    %% Core DTOs and authentication
    class SignUpRequest {
        +getEmail(): String
        +getName(): String
        +getPassword(): String
    }

    class SignInRequest {
        +getEmail(): String
        +getPassword(): String
    }

    class JwtAuthenticationResponse {
        +getToken(): String
        +getUserId(): int
    }

    class CourseData {
    }

    class UserData {
    }

    class AttendanceData {
    }

    class QuestionData {
    }

    class QuizData {
    }

    class QuizSubmissionData {
    }

    class SubmissionResponse {
    }

    %% Inheritance relationships
    User <|-- Admin
    User <|-- Instructor
    User <|-- Student

    %% Core DTO usage
    User ..> JwtAuthenticationResponse : <<uses>>
    User ..> SignUpRequest : <<uses>>

    %% Course relationships
    Course ..> CourseData : <<uses>>

    %% Assignment hierarchy
    Course --* Assignment : contains
    Assignment --* AssignmentSubmission : has

    %% Quiz hierarchy
    Course --* Quiz : contains
    Quiz --* Question : contains
    Student --* QuizSubmission : submits

    %% Lesson and file relationships
    Course --* Lesson : includes
    Course --* FileEntity : stores
```

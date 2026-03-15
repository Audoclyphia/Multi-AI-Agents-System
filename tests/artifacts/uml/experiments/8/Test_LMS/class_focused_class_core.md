<!-- repo=repo://AbanobEssam19/Test_LMS  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    %% Namespaces for core model classes
    namespace model_user_related {
        class User {
            <<Abstract>>
            +int id
            +String name
            +String email
            +String password
            +Role role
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
    }

    namespace model_course_related {
        class Course {
            <<Entity>>
            +String name
            +String description
        }

        class Lesson {
            <<Entity>>
            +String title
            +String content
        }

        class FileEntity {
            <<Entity>>
            +String filename
            +String filepath
            +long size
        }
    }

    namespace model_course_related_assignment_related {
        class Assignment {
            <<Entity>>
            +String title
            +String description
            +int grade
        }

        class AssignmentSubmission {
            <<Entity>>
            +String submittedFile
            +int grade
        }
    }

    namespace model_course_related_quiz_related {
        class Quiz {
            <<Entity>>
            +String title
            +int totalMarks
        }

        class Question {
            <<Entity>>
            +String text
            +String type
        }

        class QuizSubmission {
            <<Entity>>
            +int score
        }
    }

    namespace model {
        class Notification {
            <<Entity>>
            +String message
            +boolean readStatus
        }
    }

    %% Repository interfaces
    class AdminRepo {
        <<Repository>>
        +Optional~Admin~ findByEmail(String)
    }

    class CourseRepo {
        <<Repository>>
    }

    class AssignmentRepo {
        <<Repository>>
    }

    class QuizRepo {
        <<Repository>>
    }

    class UserRepo {
        <<Repository>>
        +Optional~User~ findById(int)
    }

    class StudentRepo {
        <<Repository>>
    }

    class InstructorRepo {
        <<Repository>>
    }

    %% Service layer interfaces
    class AdminService {
        <<Service>>
        +Admin addAdmin(Admin)
        +Admin getAdmin(Integer)
        +void deleteAdmin(Integer)
        +Admin updateAdmin(Integer, Admin)
        +List~Admin~ getAll()
        +User setUserRole(int, String)
    }

    class CourseService {
        <<Service>>
    }

    class AssignmentService {
        <<Service>>
    }

    class QuizService {
        <<Service>>
    }

    %% Implementation classes
    class AdminServiceImpl {
        <<Service>>
    }

    %% Controller layer
    class AdminController {
        <<Controller>>
        +ResponseEntity setUserRole(int, Map)
        +Admin addAdmin(SignUpRequest)
    }

    class CourseController {
        <<Controller>>
    }

    class AssignmentController {
        <<Controller>>
    }

    class QuizController {
        <<Controller>>
    }

    %% DTOs and Requests
    class SignUpRequest {
        +String name
        +String email
        +String password
    }

    class SignInRequest {
        +String email
        +String password
    }

    class JwtAuthenticationResponse {
        +String token
        +String refreshToken
        +int userId
    }

    class CourseData {
        +String name
        +String description
    }

    %% Inheritance relationships
    User <|-- Admin
    User <|-- Instructor
    User <|-- Student

    %% Composition/Aggregation relationships
    Course "1" --> "0..*" Lesson : contains
    Course "1" --> "0..*" Assignment : has
    Course "1" --> "0..*" Quiz : includes
    Assignment "1" --> "0..*" AssignmentSubmission : receives
    Quiz "1" --> "0..*" Question : composed of
    Quiz "1" --> "0..*" QuizSubmission : collects
    Lesson "1" --> "0..1" FileEntity : has optional file
    User "1" --> "0..*" Notification : receives

    %% Service interface to repository dependencies
    AdminService ..> AdminRepo : uses
    CourseService ..> CourseRepo : uses
    AssignmentService ..> AssignmentRepo : uses
    QuizService ..> QuizRepo : uses

    %% Service implementation relationships
    AdminServiceImpl ..|> AdminService
    AdminServiceImpl ..> UserRepo : delegates
    AdminServiceImpl ..> StudentRepo : creates
    AdminServiceImpl ..> InstructorRepo : creates

    %% Controller to service dependencies
    AdminController ..> AdminService : delegates
    CourseController ..> CourseService : delegates
    AssignmentController ..> AssignmentService : delegates
    QuizController ..> QuizService : delegates

    %% Data flow
    SignUpRequest --> AdminController : provides data
    SignInRequest --> AuthenticationController : provides credentials
    JwtAuthenticationResponse --> Client : returned on login
    CourseData --> CourseController : provides course details
```

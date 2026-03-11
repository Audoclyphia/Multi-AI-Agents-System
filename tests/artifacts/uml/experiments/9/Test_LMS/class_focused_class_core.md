<!-- repo=repo://AbanobEssam19/Test_LMS  variation=class_focused -->

```mermaid
classDiagram
direction TB

%% User-related classes
namespace user_related {
    class User {
        <<Abstract>>
    }
    class Admin {
    }
    class Instructor {
    }
    class Student {
    }
}

%% Course-related model classes
namespace course_related {
    class Course {
    }
    class Lesson {
    }
    class FileEntity {
    }
}

%% Assignment-related model classes
namespace assignment_related {
    class Assignment {
    }
    class AssignmentSubmission {
    }
}

%% Quiz-related model classes
namespace quiz_related {
    class Quiz {
    }
    class Question {
    }
    class QuizSubmission {
    }
}

%% Service interface layer
namespace service {
    class AuthenticationService {
        <<Interface>>
        +signIn(SignInRequest)$ JwtAuthenticationResponse
        +signUp(SignUpRequest)$ JwtAuthenticationResponse
    }
    class AdminService {
        <<Interface>>
        +addAdmin(Admin)$ Admin
        +getAdmin(Integer)$ Admin
        +deleteAdmin(Integer)$ void
        +updateAdmin(Integer,Admin)$ Admin
        +getAll()$ List~Admin~
        +setUserRole(int, String)$ User
    }
    class AssignmentService {
        <<Interface>>
        +addAssignment(int, Assignment)$ Assignment
        +submitAssignment(int, int, MultipartFile)$ SubmissionResponse
        +getSubmissions(int)$ List~SubmissionResponse~
        +gradeSubmission(int, int)$ SubmissionResponse
    }
}

%% Service implementation layer
namespace service_impl {
    class AuthenticationServiceImpl {
    }
    class AdminServiceImpl {
    }
    class AssignmentServiceImpl {
    }
}

%% Inheritance hierarchy
Admin <|-- User
Instructor <|-- User
Student <|-- User

%% Service interface implementations
AuthenticationServiceImpl ..|> AuthenticationService
AdminServiceImpl ..|> AdminService
AssignmentServiceImpl ..|> AssignmentService

%% Associations (model relationships inferred from context)
Course "1" *-- "0..*" Assignment : contains
Course "1" *-- "0..*" Lesson : contains
Course "1" *-- "0..*" FileEntity : contains
Assignment "1" *-- "0..*" AssignmentSubmission : receives
AssignmentSubmission "1" --> "1" Student : submitted by
AssignmentSubmission "1" --> "1" FileEntity : has
Course "1" --> "1" Instructor : taught by

%% Invisible links to enforce row alignment for peer classes
Admin ~~~ Instructor
Instructor ~~~ Student
AuthenticationServiceImpl ~~~ AdminServiceImpl
AdminServiceImpl ~~~ AssignmentServiceImpl
Assignment ~~~ Lesson
Lesson ~~~ FileEntity
Quiz ~~~ Question
Question ~~~ QuizSubmission
```

<!-- repo=repo://AbanobEssam19/Test_LMS  variation=class_focused -->

```mermaid
classDiagram
direction TB

namespace controller {
    class CourseController {
        <<RestController>>
    }
    class AdminController {
        <<RestController>>
    }
    class InstructorController {
        <<RestController>>
    }
    class AssignmentController {
        <<RestController>>
    }
    class AuthenticationController {
        <<RestController>>
    }
    class QuestionController {
        <<RestController>>
    }
    class NotificationController {
        <<RestController>>
    }
    class LessonController {
        <<RestController>>
    }
    class QuizController {
        <<RestController>>
    }
    class StudentController {
        <<RestController>>
    }
}

namespace service {
    class AuthenticationService {
        <<Interface>>
    }
    class AdminService {
        <<Interface>>
    }
    class AssignmentService {
        <<Interface>>
    }
    class JwtService {
        <<Interface>>
    }
    class UserService {
        <<Interface>>
    }
    class CourseService {
        <<Interface>>
    }
}

namespace model_user_related {
    class User {
        <<Entity>>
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

namespace dto {
    class JwtAuthenticationResponse {
        <<DTO>>
    }
    class SignUpRequest {
        <<DTO>>
    }
    class SignInRequest {
        <<DTO>>
    }
}

namespace service_impl {
    class AdminServiceImpl {
        <<Service>>
    }
    class AuthenticationServiceImpl {
        <<Service>>
    }
}

%% Service Implementations
AdminServiceImpl ..|> AdminService
AuthenticationServiceImpl ..|> AuthenticationService

%% User Inheritance Hierarchy
User <|-- Admin
User <|-- Instructor
User <|-- Student

%% Controller Dependencies
AdminController ..> AdminService
AdminController ..> JwtService
AdminController ..> UserService
AssignmentController ..> AssignmentService
AssignmentController ..> JwtService
AssignmentController ..> UserService
AuthenticationController ..> AuthenticationService
CourseController ..> CourseService
CourseController ..> JwtService
CourseController ..> UserService

%% Force all controllers onto one horizontal row
CourseController ~~ AdminController
AdminController ~~ InstructorController
InstructorController ~~ AssignmentController
AssignmentController ~~ AuthenticationController
AuthenticationController ~~ QuestionController
QuestionController ~~ NotificationController
NotificationController ~~ LessonController
LessonController ~~ QuizController
QuizController ~~ StudentController

%% Force service interfaces onto one row
AuthenticationService ~~ AdminService
AdminService ~~ AssignmentService
AssignmentService ~~ JwtService
JwtService ~~ UserService
UserService ~~ CourseService

%% Force user model classes onto one row
User ~~ Admin
Admin ~~ Instructor
Instructor ~~ Student
```

<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace model {
        class User {
            <<Abstract>>
            -id: Long
            -email: String
            -password: String
            -role: Role
        }
        class Admin {
            <<Entity>>
        }
        class Instructor {
            <<Entity>>
        }
        class Student {
            <<Entity>>
            -attendedLessons: List~Lesson~
        }
        class Role {
            <<Enumeration>>
        }
        class Course {
            <<Entity>>
            -id: Long
            -title: String
            -instructor: Instructor
            -students: List~Student~
            -lessons: List~Lesson~
            -assignments: List~Assignment~
            -quizzes: List~Quiz~
        }
        class Lesson {
            <<Entity>>
            -id: Long
            -title: String
            -otp: String
            -course: Course
        }
        class Assignment {
            <<Entity>>
        }
        class Quiz {
            <<Entity>>
        }
        class Question {
            <<Entity>>
        }
        class Notification {
            <<Entity>>
            -message: String
            -read: boolean
        }
    }

    namespace repository {
        class UserRepo {
            <<Interface>>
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
        class LessonRepo {
            <<Interface>>
        }
        class QuizRepo {
            <<Interface>>
        }
        class QuestionRepo {
            <<Interface>>
        }
        class AssignmentRepo {
            <<Interface>>
        }
        class NotificationRepo {
            <<Interface>>
        }
    }

    namespace service {
        class UserService {
            <<Interface>>
        }
        class AdminService {
            <<Interface>>
        }
        class InstructorService {
            <<Interface>>
        }
        class StudentService {
            <<Interface>>
        }
        class CourseService {
            <<Interface>>
        }
        class LessonService {
            <<Interface>>
        }
        class QuizService {
            <<Interface>>
        }
        class QuestionService {
            <<Interface>>
        }
        class AssignmentService {
            <<Interface>>
        }
        class NotificationService {
            <<Interface>>
        }
        class AuthenticationService {
            <<Interface>>
        }
        class JwtService {
            <<Interface>>
        }
    }

    namespace controller {
        class AdminController {
            <<RestController>>
        }
        class InstructorController {
            <<RestController>>
        }
        class StudentController {
            <<RestController>>
        }
        class CourseController {
            <<RestController>>
        }
        class LessonController {
            <<RestController>>
        }
        class QuizController {
            <<RestController>>
        }
        class QuestionController {
            <<RestController>>
        }
        class AssignmentController {
            <<RestController>>
        }
        class NotificationController {
            <<RestController>>
        }
        class AuthenticationController {
            <<RestController>>
        }
    }

    namespace config {
        class SecurityConfig {
            <<Configuration>>
            +securityFilterChain(): SecurityFilterChain
            +passwordEncoder(): PasswordEncoder
            +authenticationProvider(): AuthenticationProvider
        }
        class JwtAuthenticationFilter {
            <<Component>>
            +doFilterInternal(): void
        }
    }

    Admin <|-- User
    Instructor <|-- User
    Student <|-- User

    UserService ..|> UserRepo
    AdminService ..|> AdminRepo
    InstructorService ..|> InstructorRepo
    StudentService ..|> StudentRepo
    CourseService ..|> CourseRepo
    LessonService ..|> LessonRepo
    QuizService ..|> QuizRepo
    QuestionService ..|> QuestionRepo
    AssignmentService ..|> AssignmentRepo
    NotificationService ..|> NotificationRepo

    AdminController ..> AdminService
    InstructorController ..> InstructorService
    StudentController ..> StudentService
    CourseController ..> CourseService
    LessonController ..> LessonService
    QuizController ..> QuizService
    QuestionController ..> QuestionService
    AssignmentController ..> AssignmentService
    NotificationController ..> NotificationService
    AuthenticationController ..> AuthenticationService

    SecurityConfig ..> JwtAuthenticationFilter
    JwtAuthenticationFilter ..> JwtService

    Course "1" *-- "*" Student : has >
    Course "1" *-- "*" Lesson : contains >
    Course "1" *-- "*" Assignment : contains >
    Course "1" *-- "*" Quiz : contains >
    Quiz "1" *-- "*" Question : contains >
    Student "1" *-- "*" Lesson : attends >
```

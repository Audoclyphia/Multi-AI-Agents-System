<!-- repo=repo://AbanobEssam19/Test_LMS  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    class LmsApplication {
        +main(args: String[]): void
    }

    class AuthenticationController {
        +signup(SignUpRequest): ResponseEntity~JwtAuthenticationResponse~
        +signin(SignInRequest): JwtAuthenticationResponse
    }
    class AdminController {
        +setUserRole(id, request): ResponseEntity~?~
        +addAdmin(Admin): Admin
        +getAdmin(id): Admin
        +deleteAdmin(id): void
        +updateAdmin(id, Admin): Admin
        +getAll(): List~Admin~
    }
    class CourseController {
        +createCourse(CourseData): ResponseEntity~Course~
        +uploadFile(file, courseId): ResponseEntity~FileEntity~
        +getAllCourses(): ResponseEntity~List~Course~~
        +enrollStudent(courseId, studentId): ResponseEntity~?~
        +deleteCourse(id): ResponseEntity~?~
    }
    class InstructorController {
        +addInstructor(Instructor): Instructor
        +deleteInstructor(id): void
        +updateInstructor(id, Instructor): Instructor
        +getAllInstructors(): List~Instructor~
    }
    class AssignmentController {
        +addAssignment(Assignment): Assignment
        +submitAssignment(file, assignmentId, studentId): ResponseEntity~?~
        +gradeAssignment(submissionId, grade): ResponseEntity~?~
    }
    class LessonController {
        +addLesson(Lesson): Lesson
        +attendLesson(lessonId, otp): ResponseEntity~?~
    }
    class QuizController {
        +createQuiz(QuizData): Quiz
        +submitQuiz(QuizSubmissionData): ResponseEntity~?~
        +getQuizSubmissions(quizId): List~QuizSubmission~
    }
    class QuestionController {
        +addQuestion(QuestionData): Question
    }
    class NotificationController {
        +getNotifications(): List~Notification~
        +markAsRead(notificationId): ResponseEntity~?~
        +sendNotification(Notification): void
    }

    class SecurityConfig {
        +jwtAuthenticationFilter(): JwtAuthenticationFilter
        +passwordEncoder(): PasswordEncoder
        +authorizeHttpRequests(): SecurityFilterChain
    }
    class JwtAuthenticationFilter {
        +doFilterInternal(request, response, filterChain): void
        +extractJwtFromRequest(request): String
    }

    class SignUpRequest {
        +String email
        +String password
        +String name
    }
    class SignInRequest {
        +String email
        +String password
    }

    class JwtAuthenticationResponse {
        +String token
        +Integer userId
        +String role
    }

    class AdminService {
        <<Interface>>
        +addAdmin(Admin): Admin
        +getAdmin(Integer): Admin
        +deleteAdmin(Integer): void
        +updateAdmin(Integer, Admin): Admin
        +getAll(): List~Admin~
        +setUserRole(int, String): User
    }
    class AuthenticationService {
        <<Interface>>
        +signup(SignUpRequest): JwtAuthenticationResponse
        +signin(SignInRequest): JwtAuthenticationResponse
    }
    class CourseService {
        <<Interface>>
    }
    class InstructorService {
        <<Interface>>
    }
    class AssignmentService {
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
    class NotificationService {
        <<Interface>>
    }

    class AdminServiceImpl {
        +addAdmin(Admin): Admin
        +getAdmin(Integer): Admin
        +deleteAdmin(Integer): void
        +updateAdmin(Integer, Admin): Admin
        +getAll(): List~Admin~
        +setUserRole(int, String): User
    }
    class AuthenticationServiceImpl {
        +signup(SignUpRequest): JwtAuthenticationResponse
        +signin(SignInRequest): JwtAuthenticationResponse
    }

    class JwtService
    class Admin
    class User
    class Role
    class CourseData
    class Course
    class FileEntity
    class Assignment
    class Lesson
    class QuizData
    class Quiz
    class QuizSubmission
    class QuestionData
    class Question
    class Notification

    %% Relationships
    LmsApplication ..> SpringApplication : boots up

    AuthenticationController --> AuthenticationService
    AdminController --> AdminService
    CourseController --> CourseService
    InstructorController --> InstructorService
    AssignmentController --> AssignmentService
    LessonController --> LessonService
    QuizController --> QuizService
    QuestionController --> QuestionService
    NotificationController --> NotificationService

    AuthenticationService <|.. AuthenticationServiceImpl
    AdminService <|.. AdminServiceImpl

    SecurityConfig --> JwtAuthenticationFilter
    JwtAuthenticationFilter --> JwtService

    AuthenticationController --> JwtAuthenticationResponse
    AuthenticationController --> SignUpRequest
    AuthenticationController --> SignInRequest

    AdminController --> Admin
    AdminController --> User
    AdminController --> Role

    CourseController --> CourseData
    CourseController --> Course
    CourseController --> FileEntity

    AssignmentController --> Assignment

    LessonController --> Lesson

    QuizController --> QuizData
    QuizController --> Quiz
    QuizController --> QuizSubmission

    QuestionController --> QuestionData
    QuestionController --> Question

    NotificationController --> Notification

    %% Styling
    classDef interface fill:#cfe2f3,stroke:#4c8bf5,stroke-width:2px
    classDef service fill:#d9ead3,stroke:#6aa84f
    classDef controller fill:#fff2cc,stroke:#ffd966
    classDef config fill:#f4cccc,stroke:#ea9999
    classDef dto fill:#e8f8f5,stroke:#45b7b4

    class AdminService:::interface
    class AuthenticationService:::interface
    class CourseService:::interface
    class InstructorService:::interface
    class AssignmentService:::interface
    class LessonService:::interface
    class QuizService:::interface
    class QuestionService:::interface
    class NotificationService:::interface

    class AuthenticationServiceImpl:::service
    class AdminServiceImpl:::service
    class JwtService:::service

    class AuthenticationController:::controller
    class AdminController:::controller
    class CourseController:::controller
    class InstructorController:::controller
    class AssignmentController:::controller
    class LessonController:::controller
    class QuizController:::controller
    class QuestionController:::controller
    class NotificationController:::controller

    class SecurityConfig:::config
    class JwtAuthenticationFilter:::config

    class SignUpRequest:::dto
    class SignInRequest:::dto
    class JwtAuthenticationResponse:::dto
    class CourseData:::dto
    class QuizData:::dto
    class QuizSubmission:::dto
    class QuestionData:::dto
```

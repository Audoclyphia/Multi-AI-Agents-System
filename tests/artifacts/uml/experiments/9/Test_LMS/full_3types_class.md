<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    %% Main application entry point
    namespace main {
        class LmsApplication {
            +main(String[] args)$
        }
    }

    %% Data Transfer Objects
    namespace dto {
        class CourseData {
            -String title
            -String description
            -Integer duration
            -int instructorId
        }
        class UserData {
            -int id
            -String name
            -String email
            -Role role
        }
        class SignUpRequest {
            -String name
            -String email
            -String password
        }
        class SignInRequest {
            -String email
            -String password
        }
        class JwtAuthenticationResponse {
            -String token
            -int user_id
        }
        class QuestionData {
            -String question
            -String answer
            -int courseId
        }
        class QuizData {
            -int courseId
            -List~Integer~ questionIds
        }
        class QuizSubmissionData {
            -int grade
            -int total
        }
        class AttendanceData {
            -int studentId
            -int otp
        }
        class SubmissionResponse {
            -int id
            -int studentId
            -int grade
            -boolean marked
        }
    }

    %% Core domain models
    namespace model {
        class User {
            <<Abstract>>
            -int id
            -String name
            -String email
            -String password
            -Role role
        }
        class Student {
            -List~AssignmentSubmission~ submissions
            -List~QuizSubmission~ quizSubmissions
            -List~Lesson~ attendedLessons
        }
        class Instructor {
        }
        class Admin {
        }
        class Role {
            <<Enumeration>>
            ADMIN
            INSTRUCTOR
            STUDENT
        }
        
        class Course {
            -int id
            -String title
            -String description
            -Integer duration
            -Instructor instructor
            -List~Lesson~ lessons
            -List~FileEntity~ files
            -List~Assignment~ assignments
            -List~Quiz~ quizzes
            -List~Question~ questions
        }
        class Lesson {
            -int id
            -String title
            -int otp
            -Course course
        }
        class FileEntity {
            -int id
            -String fileName
            -String filePath
            -Course course
        }
        class Assignment {
            -int id
            -String title
            -String description
            -int grade
            -Course course
            -List~AssignmentSubmission~ submissions
        }
        class AssignmentSubmission {
            -int id
            -Student student
            -Assignment assignment
            -int grade
            -boolean marked
            -FileEntity fileEntity
        }
        class Quiz {
            -int id
            -String title
            -List~Question~ questions
            -List~QuizSubmission~ submissions
            -Course course
        }
        class Question {
            -int id
            -String question
            -String answer
            -Course course
        }
        class QuizSubmission {
            -int id
            -Student student
            -Quiz quiz
            -int grade
        }
        class Notification {
            -int id
            -String message
            -boolean read
            -Timestamp timestamp
            -User user
        }
    }

    %% Repository interfaces (Spring Data JPA)
    namespace repository {
        class UserRepo {
            <<Interface>>
            +findByEmail(String) Optional~User~
        }
        class AdminRepo {
            <<Interface>>
            +findByEmail(String) Optional~Admin~
        }
        class StudentRepo {
            <<Interface>>
        }
        class InstructorRepo {
            <<Interface>>
        }
        class CourseRepo {
            <<Interface>>
        }
        class AssignmentRepo {
            <<Interface>>
        }
        class AssignmentSubmissionRepo {
            <<Interface>>
        }
        class QuizRepo {
            <<Interface>>
        }
        class QuestionRepo {
            <<Interface>>
        }
        class LessonRepo {
            <<Interface>>
        }
        class FileRepo {
            <<Interface>>
        }
        class QuizSubmissionRepo {
            <<Interface>>
        }
        class NotificationRepo {
            <<Interface>>
        }
    }

    %% Service interfaces
    namespace service {
        class UserService {
            <<Interface>>
            +getUserByEmail(String) User
        }
        class AdminService {
            <<Interface>>
            +addAdmin(Admin) Admin
            +getAdmin(Integer) Admin
            +deleteAdmin(Integer) void
            +updateAdmin(Integer, Admin) Admin
            +getAll() List~Admin~
            +setUserRole(int, String) User
        }
        class AuthenticationService {
            <<Interface>>
            +signIn(SignInRequest) JwtAuthenticationResponse
            +signUp(SignUpRequest) JwtAuthenticationResponse
        }
        class CourseService {
            <<Interface>>
            +addCourse(CourseData) Course
        }
        class AssignmentService {
            <<Interface>>
            +addAssignment(int, Assignment) Assignment
            +submitAssignment(int, int, MultipartFile) SubmissionResponse
            +getSubmissions(int) List~SubmissionResponse~
            +gradeSubmission(int, int) SubmissionResponse
        }
        class QuizService {
            <<Interface>>
        }
        class QuestionService {
            <<Interface>>
        }
        class LessonService {
            <<Interface>>
        }
        class FileService {
            <<Interface>>
        }
        class NotificationService {
            <<Interface>>
        }
        class StudentService {
            <<Interface>>
        }
        class InstructorService {
            <<Interface>>
        }
        class JwtService {
            <<Interface>>
            +generateToken(User) String
            +extractUserName(String) String
        }
        class EmailService {
            <<Interface>>
        }
    }

    %% Service implementations
    namespace service_impl {
        class AdminServiceImpl {
            -UserRepo userRepo
            -AdminRepo adminRepo
            -StudentRepo studentRepo
            -InstructorRepo instructorRepo
            +setUserRole(int, String) User
            +addAdmin(Admin) Admin
            +deleteAdmin(Integer) void
            +updateAdmin(Integer, Admin) Admin
            +getAdmin(Integer) Admin
            +getAll() List~Admin~
        }
        class AuthenticationServiceImpl {
            -UserRepo userRepository
            -PasswordEncoder passwordEncoder
            -JwtService jwtService
            -AuthenticationManager authenticationManager
            +signIn(SignInRequest) JwtAuthenticationResponse
            +signUp(SignUpRequest) JwtAuthenticationResponse
        }
        class AssignmentServiceImpl {
            -AssignmentRepo assignmentRepo
            -CourseService courseService
            -FileService fileService
            -StudentService studentService
            -AssignmentSubmissionRepo assignmentSubmissionRepo
            -NotificationService notificationService
            -EmailService emailService
            +addAssignment(int, Assignment) Assignment
            +submitAssignment(int, int, MultipartFile) SubmissionResponse
            +getSubmissions(int) List~SubmissionResponse~
            +gradeSubmission(int, int) SubmissionResponse
        }
    }

    %% Controllers (REST endpoints)
    namespace controller {
        class CourseController {
            -CourseService courseService
            -JwtService jwtService
            -UserService userService
        }
        class AssignmentController {
            -AssignmentService assignmentService
            -JwtService jwtService
            -UserService userService
        }
        class AuthenticationController {
            -AuthenticationService authenticationService
        }
        class AdminController {
            -AdminService adminService
            -JwtService jwtService
            -UserService userService
        }
        class StudentController {
        }
        class InstructorController {
        }
        class QuizController {
        }
        class QuestionController {
        }
        class LessonController {
        }
        class NotificationController {
        }
    }

    %% Security configuration
    namespace config {
        class SecurityConfig {
        }
        class JwtAuthenticationFilter {
        }
    }

    %% Inheritance relationships
    Student --|> User
    Instructor --|> User
    Admin --|> User

    %% Service implementations
    AdminServiceImpl ..|> AdminService
    AuthenticationServiceImpl ..|> AuthenticationService
    AssignmentServiceImpl ..|> AssignmentService

    %% Controller dependencies on services
    CourseController --> CourseService
    AssignmentController --> AssignmentService
    AuthenticationController --> AuthenticationService
    AdminController --> AdminService
    AdminController --> JwtService
    AdminController --> UserService
    CourseController --> JwtService
    CourseController --> UserService
    AssignmentController --> JwtService
    AssignmentController --> UserService

    %% Service dependencies on repositories
    AdminServiceImpl --> UserRepo
    AdminServiceImpl --> AdminRepo
    AdminServiceImpl --> StudentRepo
    AdminServiceImpl --> InstructorRepo
    AuthenticationServiceImpl --> UserRepo
    AuthenticationServiceImpl --> JwtService
    AssignmentServiceImpl --> AssignmentRepo
    AssignmentServiceImpl --> CourseService
    AssignmentServiceImpl --> FileService
    AssignmentServiceImpl --> StudentService
    AssignmentServiceImpl --> AssignmentSubmissionRepo
    AssignmentServiceImpl --> NotificationService
    AssignmentServiceImpl --> EmailService

    %% Model relationships
    Course "1" *-- "*" Lesson : contains
    Course "1" *-- "*" FileEntity : contains
    Course "1" *-- "*" Assignment : contains
    Course "1" *-- "*" Quiz : contains
    Course "1" *-- "*" Question : contains
    Assignment "1" *-- "*" AssignmentSubmission : has
    Quiz "1" *-- "*" Question : contains
    Quiz "1" *-- "*" QuizSubmission : has
    Student "1" *-- "*" AssignmentSubmission : submits
    Student "1" *-- "*" QuizSubmission : submits
    Student "1" *-- "*" Lesson : attends
    AssignmentSubmission "1" -- "1" FileEntity : includes
    Notification "1" -- "*" User : sent_to

    %% DTO usage
    Course ..> CourseData : constructs from
    AuthenticationService ..> SignUpRequest
    AuthenticationService ..> SignInRequest
    AuthenticationService ..> JwtAuthenticationResponse
    AssignmentService ..> SubmissionResponse
    CourseService ..> CourseData

    %% Force peer classes onto same rows for better layout
    Student ~~~ Instructor
    Instructor ~~~ Admin
    AdminServiceImpl ~~~ AuthenticationServiceImpl
    AuthenticationServiceImpl ~~~ AssignmentServiceImpl
    CourseController ~~~ AssignmentController
    AssignmentController ~~~ AuthenticationController
    AuthenticationController ~~~ AdminController
    Assignment ~~~ Quiz
    Quiz ~~~ Question
    AssignmentSubmission ~~~ QuizSubmission
    UserRepo ~~~ AdminRepo
    AdminRepo ~~~ StudentRepo
    StudentRepo ~~~ InstructorRepo
    CourseRepo ~~~ AssignmentRepo
    AssignmentRepo ~~~ AssignmentSubmissionRepo
    QuizRepo ~~~ QuestionRepo
    LessonRepo ~~~ FileRepo
    FileRepo ~~~ QuizSubmissionRepo
    QuizSubmissionRepo ~~~ NotificationRepo
```

<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace model {
        class User {
            <<Abstract>>
            +id: Long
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
            +name: String
        }
        class Course {
            +title: String
            +instructor: Instructor
            +students: List~Student~
            +lessons: List~Lesson~
            +files: List~FileEntity~
            +assignments: List~Assignment~
            +quizzes: List~Quiz~
            +questions: List~Question~
        }
        class Lesson {
            +title: String
            +otp: String
            +course: Course
            +students: List~Student~
        }
        class FileEntity {
            +fileName: String
            +filePath: String
            +course: Course
        }
        class Assignment {
            +title: String
            +course: Course
            +submissions: List~AssignmentSubmission~
        }
        class AssignmentSubmission {
            +grade: Double
            +file: String
            +assignment: Assignment
            +student: Student
        }
        class Quiz {
            +questions: List~Question~
            +submissions: List~QuizSubmission~
            +course: Course
        }
        class QuizSubmission {
            +grade: Double
            +quiz: Quiz
            +student: Student
        }
        class Question {
            +text: String
            +course: Course
            +quiz: Quiz
        }
        class Notification {
            +message: String
            +isRead: boolean
            +user: User
        }
    }

    namespace repository {
        class UserRepo {
            <<Interface>>
            +findByEmail(String): Optional~User~
        }
        class StudentRepo {
            <<Interface>>
        }
        class InstructorRepo {
            <<Interface>>
        }
        class AdminRepo {
            <<Interface>>
        }
        class CourseRepo {
            <<Interface>>
            +findInstructorByCourseId(Long): Optional~Instructor~
        }
        class LessonRepo {
            <<Interface>>
            +findByCourseId(Long): List~Lesson~
        }
        class FileRepo {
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
        class QuizSubmissionRepo {
            <<Interface>>
        }
        class QuestionRepo {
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
        class AuthenticationService {
            <<Interface>>
            +signup(SignUpRequest): JwtAuthenticationResponse
            +signin(SignInRequest): JwtAuthenticationResponse
        }
        class JwtService {
            <<Interface>>
            +generateToken(UserDetails): String
            +extractUserName(String): String
            +isTokenValid(String, UserDetails): boolean
        }
        class CourseService {
            <<Interface>>
        }
        class InstructorService {
            <<Interface>>
        }
        class StudentService {
            <<Interface>>
        }
        class AdminService {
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
        class FileService {
            <<Interface>>
        }
        class NotificationService {
            <<Interface>>
        }
        class EmailService {
            <<Interface>>
        }
    }

    namespace controller {
        class AuthenticationController {
            +signup(SignUpRequest): ResponseEntity~JwtAuthenticationResponse~
            +signin(SignInRequest): ResponseEntity~JwtAuthenticationResponse~
        }
        class CourseController {
            +addCourse(CourseData): ResponseEntity~String~
            +uploadFile(MultipartFile, Long): ResponseEntity~String~
            +getCourse(Long): ResponseEntity~Course~
            +enrollStudent(Long, Long): ResponseEntity~String~
            +deleteCourse(Long): ResponseEntity~String~
        }
        class InstructorController {
            +addInstructor(UserData): ResponseEntity~String~
            +deleteInstructor(Long): ResponseEntity~String~
            +updateInstructor(Long, UserData): ResponseEntity~String~
            +getInstructor(Long): ResponseEntity~Instructor~
            +getAllInstructors(): ResponseEntity~List~Instructor~~
        }
        class StudentController {
            +addStudent(UserData): ResponseEntity~String~
            +deleteStudent(Long): ResponseEntity~String~
            +updateStudent(Long, UserData): ResponseEntity~String~
            +getStudent(Long): ResponseEntity~Student~
            +getAllStudents(): ResponseEntity~List~Student~~
        }
        class AdminController {
            +setUserRole(Long, String): ResponseEntity~String~
            +addAdmin(UserData): ResponseEntity~String~
            +deleteAdmin(Long): ResponseEntity~String~
            +getAdmin(Long): ResponseEntity~Admin~
            +getAllAdmin(): ResponseEntity~List~Admin~~
        }
        class AssignmentController {
            +addAssignment(Assignment, Long): ResponseEntity~String~
            +submitAssignment(MultipartFile, Long, Long): ResponseEntity~SubmissionResponse~
            +gradeAssignment(Long, Double): ResponseEntity~String~
        }
        class LessonController {
            +addLesson(Lesson, Long): ResponseEntity~String~
            +getLessons(Long): ResponseEntity~List~Lesson~~
            +attendLesson(Long, String): ResponseEntity~AttendanceData~
        }
        class QuizController {
            +addQuiz(QuizData, Long): ResponseEntity~String~
            +submitQuiz(QuizSubmissionData, Long, Long): ResponseEntity~QuizSubmissionData~
            +getSubmissions(Long): ResponseEntity~List~QuizSubmissionData~~
        }
        class QuestionController {
            +addQuestion(QuestionData, Long): ResponseEntity~String~
        }
        class NotificationController {
            +getNotifications(): ResponseEntity~List~Notification~~
            +markAsRead(Long): ResponseEntity~String~
            +sendNotification(Notification, Long): ResponseEntity~String~
        }
    }

    namespace config {
        class SecurityConfig {
            +securityFilterChain(HttpSecurity): SecurityFilterChain
            +passwordEncoder(): PasswordEncoder
            +authenticationProvider(): DaoAuthenticationProvider
            +authenticationManager(AuthenticationConfiguration): AuthenticationManager
        }
        class JwtAuthenticationFilter {
            +doFilterInternal(HttpServletRequest, HttpServletResponse, FilterChain): void
        }
    }

    %% Inheritance relationships
    User <|-- Student
    User <|-- Instructor
    User <|-- Admin

    %% Composition/Aggregation relationships
    Course "1" *-- "*" Lesson : contains
    Course "1" *-- "*" FileEntity : has
    Course "1" *-- "*" Assignment : has
    Course "1" *-- "*" Quiz : has
    Course "1" *-- "*" Question : has
    Assignment "1" *-- "*" AssignmentSubmission : receives
    Quiz "1" *-- "*" QuizSubmission : receives
    Quiz "1" *-- "*" Question : contains

    %% Association relationships
    Course "1" --> "1" Instructor : taught by
    Course "*" --> "*" Student : enrolled by
    Lesson "*" --> "*" Student : attended by
    AssignmentSubmission "1" --> "1" Student : submitted by
    QuizSubmission "1" --> "1" Student : submitted by
    Notification "*" --> "1" User : sent to

    %% Dependency relationships (controllers depend on services)
    AuthenticationController ..> AuthenticationService
    CourseController ..> CourseService
    InstructorController ..> InstructorService
    StudentController ..> StudentService
    AdminController ..> AdminService
    AssignmentController ..> AssignmentService
    LessonController ..> LessonService
    QuizController ..> QuizService
    QuestionController ..> QuestionService
    NotificationController ..> NotificationService

    %% Services depend on repositories
    UserService ..> UserRepo
    CourseService ..> CourseRepo
    InstructorService ..> InstructorRepo
    StudentService ..> StudentRepo
    AdminService ..> AdminRepo
    AssignmentService ..> AssignmentRepo
    AssignmentService ..> AssignmentSubmissionRepo
    LessonService ..> LessonRepo
    QuizService ..> QuizRepo
    QuizService ..> QuizSubmissionRepo
    QuestionService ..> QuestionRepo
    FileService ..> FileRepo
    NotificationService ..> NotificationRepo

    %% Security dependencies
    SecurityConfig ..> JwtAuthenticationFilter
    JwtAuthenticationFilter ..> JwtService
    JwtAuthenticationFilter ..> UserService
```

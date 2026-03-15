<!-- repo=repo://AbanobEssam19/Test_LMS  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace controller {
        class AuthenticationController {
            <<Controller>>
            +authenticate(SignInRequest): ResponseEntity~JwtAuthenticationResponse~
            +signup(SignUpRequest): ResponseEntity~JwtAuthenticationResponse~
        }
        class CourseController {
            <<Controller>>
            +createCourse(CreateCourseRequest): ResponseEntity~String~
            +uploadFile(MultipartFile): ResponseEntity~String~
            +enrollStudent(int): ResponseEntity~String~
        }
        class AdminController {
            <<Controller>>
            +setUserRole(int, Map~String,String~): ResponseEntity~User~
            +addAdmin(Admin): Admin
            +deleteAdmin(int): ResponseEntity~String~
        }
        class InstructorController {
            <<Controller>>
            +addInstructor(Instructor): ResponseEntity~String~
            +deleteInstructor(int): ResponseEntity~String~
        }
        class AssignmentController {
            <<Controller>>
            +addAssignment(AssignmentRequest): ResponseEntity~String~
            +submitAssignment(MultipartFile): ResponseEntity~String~
            +gradeAssignment(int, GradeRequest): ResponseEntity~String~
        }
        class LessonController {
            <<Controller>>
            +addLesson(LessonRequest): ResponseEntity~String~
            +attendLesson(int, OtpRequest): ResponseEntity~String~
        }
        class QuestionController {
            <<Controller>>
            +addQuestion(QuestionRequest): ResponseEntity~String~
        }
        class NotificationController {
            <<Controller>>
            +getNotifications(): ResponseEntity~List~Notification~~
            +markAsRead(int): ResponseEntity~String~
        }
    }

    namespace config {
        class SecurityConfig {
            <<Configuration>>
            +configure(HttpSecurity): void
            +authenticationManager(AuthenticationConfiguration): AuthenticationManager
            +jwtAuthenticationFilter(): JwtAuthenticationFilter
        }
        class JwtAuthenticationFilter {
            <<Filter>>
            +doFilterInternal(HttpServletRequest, HttpServletResponse, FilterChain): void
        }
    }

    namespace dao_request {
        class SignInRequest {
            <<DTO>>
            +email: String
            +password: String
        }
        class SignUpRequest {
            <<DTO>>
            +name: String
            +email: String
            +password: String
        }
    }

    namespace dao_response {
        class JwtAuthenticationResponse {
            <<DTO>>
            +token: String
            +refreshToken: String
            +userId: Integer
        }
    }

    namespace service {
        class AuthenticationService {
            <<Service>>
            +signup(SignUpRequest): JwtAuthenticationResponse
            +authenticate(SignInRequest): JwtAuthenticationResponse
        }
        class AdminService {
            <<Service>>
            +addAdmin(Admin): Admin
            +setUserRole(int, String): User
            +deleteAdmin(int): void
            +updateAdmin(int, Admin): Admin
            +getAll(): List~Admin~
        }
        class CourseService {
            <<Service>>
            +createCourse(CreateCourseRequest): Course
            +uploadFile(MultipartFile, int): FileEntity
            +enrollStudent(int, int): void
        }
        class InstructorService {
            <<Service>>
            +addInstructor(Instructor): Instructor
            +deleteInstructor(int): void
        }
        class AssignmentService {
            <<Service>>
            +addAssignment(AssignmentRequest): Assignment
            +submitAssignment(MultipartFile, int): AssignmentSubmission
            +gradeAssignment(int, int): void
        }
        class LessonService {
            <<Service>>
            +addLesson(LessonRequest): Lesson
            +attendLesson(int, int): AttendanceData
        }
        class QuestionService {
            <<Service>>
            +addQuestion(QuestionRequest): Question
        }
        class NotificationService {
            <<Service>>
            +getNotifications(int): List~Notification~
            +markAsRead(int): void
        }
        class UserService {
            <<Service>>
            +loadUserByEmail(String): UserDetails
        }
        class JwtService {
            <<Service>>
            +generateToken(User): String
            +extractUsername(String): String
            +isTokenValid(String, User): boolean
        }
    }

    namespace model_user_related {
        class User {
            <<Abstract>>
            +id: Integer
            +name: String
            +email: String
            +password: String
            +role: Role
        }
        class Admin {
            <<Entity>>
            +id: Integer
            +name: String
            +email: String
            +password: String
        }
        class Instructor {
            <<Entity>>
            +id: Integer
            +name: String
            +email: String
            +password: String
        }
        class Student {
            <<Entity>>
            +id: Integer
            +name: String
            +email: String
            +password: String
        }
    }

    namespace model {
        class Role {
            <<Enumeration>>
            ADMIN
            INSTRUCTOR
            STUDENT
        }
    }

    namespace dto {
        class CreateCourseRequest {
            <<DTO>>
            +title: String
            +description: String
        }
        class AssignmentRequest {
            <<DTO>>
            +courseId: Integer
            +title: String
            +description: String
            +dueDate: LocalDate
        }
        class GradeRequest {
            <<DTO>>
            +grade: Integer
        }
        class LessonRequest {
            <<DTO>>
            +courseId: Integer
            +title: String
            +content: String
        }
        class OtpRequest {
            <<DTO>>
            +otp: String
        }
        class QuestionRequest {
            <<DTO>>
            +quizId: Integer
            +text: String
            +correctAnswer: String
        }
    }

    namespace repository {
        class AdminRepo {
            <<Repository>>
            +findById(int): Optional~Admin~
            +save(Admin): Admin
            +deleteById(int): void
        }
        class UserRepo {
            <<Repository>>
            +findByEmail(String): Optional~User~
            +save(User): User
        }
        class StudentRepo {
            <<Repository>>
            +findById(int): Optional~Student~
        }
        class InstructorRepo {
            <<Repository>>
            +findById(int): Optional~Instructor~
            +save(Instructor): Instructor
        }
        class CourseRepo {
            <<Repository>>
            +findById(int): Optional~Course~
            +save(Course): Course
        }
        class FileRepo {
            <<Repository>>
            +save(FileEntity): FileEntity
        }
        class AssignmentRepo {
            <<Repository>>
            +save(Assignment): Assignment
        }
        class AssignmentSubmissionRepo {
            <<Repository>>
            +save(AssignmentSubmission): AssignmentSubmission
        }
        class LessonRepo {
            <<Repository>>
            +save(Lesson): Lesson
        }
        class QuizRepo {
            <<Repository>>
            +findById(int): Optional~Quiz~
        }
        class QuestionRepo {
            <<Repository>>
            +save(Question): Question
        }
        class NotificationRepo {
            <<Repository>>
            +findByUserId(int): List~Notification~
            +save(Notification): Notification
        }
        class QuizSubmissionRepo {
            <<Repository>>
            +save(QuizSubmission): QuizSubmission
        }
    }

    namespace model_course_related {
        class Course {
            <<Entity>>
            +id: Integer
            +title: String
            +description: String
            +instructor: Instructor
            +students: List~Student~
            +lessons: List~Lesson~
        }
        class FileEntity {
            <<Entity>>
            +id: Integer
            +fileName: String
            +filePath: String
            +course: Course
        }
        class Lesson {
            <<Entity>>
            +id: Integer
            +title: String
            +content: String
            +course: Course
            +otp: String
            +attendance: List~Student~
        }
    }

    namespace model_course_related_assignment_related {
        class Assignment {
            <<Entity>>
            +id: Integer
            +title: String
            +description: String
            +dueDate: LocalDate
            +course: Course
        }
        class AssignmentSubmission {
            <<Entity>>
            +id: Integer
            +student: Student
            +assignment: Assignment
            +file: FileEntity
            +grade: Integer
        }
    }

    namespace model_course_related_quiz_related {
        class Quiz {
            <<Entity>>
            +id: Integer
            +title: String
            +course: Course
        }
        class Question {
            <<Entity>>
            +id: Integer
            +text: String
            +correctAnswer: String
            +quiz: Quiz
        }
        class QuizSubmission {
            <<Entity>>
            +id: Integer
            +student: Student
            +quiz: Quiz
            +score: Integer
        }
    }

    %% Relationships
    AuthenticationController --> AuthenticationService : uses
    AuthenticationController --> SignInRequest : consumes
    AuthenticationController --> SignUpRequest : consumes
    AuthenticationController --> JwtAuthenticationResponse : produces

    AdminController --> AdminService : uses
    AdminService --> AdminRepo : uses
    AdminService --> UserRepo : uses
    AdminService --> StudentRepo : uses
    AdminService --> InstructorRepo : uses

    CourseController --> CourseService : uses
    CourseService --> CourseRepo : uses
    CourseService --> FileService : uses
    CourseService --> EmailService : sends notifications
    CourseController --> CreateCourseRequest : consumes
    CourseController --> FileService : uses

    InstructorController --> InstructorService : uses
    InstructorService --> InstructorRepo : uses

    AssignmentController --> AssignmentService : uses
    AssignmentService --> AssignmentRepo : uses
    AssignmentService --> AssignmentSubmissionRepo : uses
    AssignmentService --> FileService : uses

    LessonController --> LessonService : uses
    LessonService --> LessonRepo : uses
    LessonService --> CourseService : checks course access

    QuestionController --> QuestionService : uses
    QuestionService --> QuestionRepo : uses
    QuestionService --> QuizService : uses

    NotificationController --> NotificationService : uses
    NotificationService --> NotificationRepo : uses

    SecurityConfig --> JwtAuthenticationFilter : creates
    JwtAuthenticationFilter --> JwtService : uses
    JwtService --> UserRepo : loads user

    AuthenticationService --> UserService : uses
    AuthenticationService --> JwtService : uses
    AuthenticationService --> UserRepo : saves new users
    UserService --> UserRepo : findByEmail

    Admin <|-- User : inherits
    Instructor <|-- User : inherits
    Student <|-- User : inherits

    SignInRequest ..> User : maps to
    SignUpRequest ..> User : maps to
    JwtAuthenticationResponse ..> User : includes user info

    CreateCourseRequest ..> Course : creates
    AssignmentRequest ..> Assignment : creates
    LessonRequest ..> Lesson : creates
    QuestionRequest ..> Question : creates

    Course --> Lesson : contains
    Course --> Assignment : contains
    Course --> Quiz : contains
    Course --> FileEntity : contains
    Course --> Student : enrolls
    Course --> Instructor : taught by

    Lesson --> Assignment : has
    Lesson --> Quiz : has

    Assignment --> AssignmentSubmission : receives
    Quiz --> Question : contains
    Quiz --> QuizSubmission : receives

    FileEntity --> AssignmentSubmission : submitted as
    FileEntity --> QuizSubmission : submitted as

    User --> Notification : receives
    Notification --> User : target

    Student --> AssignmentSubmission : submits
    Student --> QuizSubmission : submits
    Student --> AttendanceData : records attendance
```

<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    class User {
        <<Abstract>>
        +int id
        +String name
        +String email
        +String password
        +Role role
    }
    class Admin {
    }
    class Instructor {
    }
    class Student {
    }
    class Course {
        +String title
        +String description
        +String category
    }
    class Lesson {
        +String title
        +String content
        +String otp
    }
    class Assignment {
        +String title
        +String description
        +Date deadline
    }
    class Quiz {
        +String title
        +int timeLimit
    }
    class Question {
        +String text
        +String options
        +String correctAnswer
    }
    class AssignmentSubmission {
        +String submittedFile
        +Date submittedAt
        +double grade
    }
    class QuizSubmission {
        +Map~String#59;String~ answers
        +double score
    }
    class FileEntity {
        +String fileName
        +String fileType
        +byte[] data
    }
    class Notification {
        +String message
        +boolean read
        +Date createdAt
    }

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
        +String title
        +String description
    }
    class AttendanceData {
        +int lessonId
        +int studentId
        +boolean present
    }
    class QuizData {
        +String title
        +List~QuestionData~ questions
    }
    class QuestionData {
        +String text
        +List~String~ options
    }
    class QuizSubmissionData {
        +int quizId
        +Map~String#59;String~ answers
    }
    class UserData {
        +String name
        +String email
        +String role
    }
    class SubmissionResponse {
        +String status
        +String feedback
    }

    class UserRepo {
        +Optional~User~ findByEmail(String)
        +User save(User)
    }
    class AdminRepo {
        +Optional~Admin~ findByEmail(String)
    }
    class CourseRepo {
        +List~Course~ findByInstructorId(int)
    }
    class LessonRepo {
        +List~Lesson~ findByCourseId(int)
    }
    class AssignmentRepo {
        +List~Assignment~ findByCourseId(int)
    }
    class QuizRepo {
        +List~Quiz~ findByCourseId(int)
    }
    class QuestionRepo {
        +List~Question~ findByQuizId(int)
    }
    class AssignmentSubmissionRepo {
        +List~AssignmentSubmission~ findByAssignmentId(int)
    }
    class QuizSubmissionRepo {
        +List~QuizSubmission~ findByQuizIdAndStudentId(int#59; int)
    }
    class FileRepo {
        +FileEntity save(FileEntity)
    }
    class NotificationRepo {
        +List~Notification~ findByUserIdOrderByCreatedAtDesc(int)
    }
    class StudentRepo {
        +Optional~Student~ findByUserId(int)
    }
    class InstructorRepo {
        +Optional~Instructor~ findByUserId(int)
    }

    class AdminService {
        <<Interface>>
        +Admin addAdmin(Admin)
        +Admin getAdmin(Integer)
        +void deleteAdmin(Integer)
        +Admin updateAdmin(Integer#59; Admin)
        +List~Admin~ getAll()
        +User setUserRole(int#59; String)
    }
    class CourseService {
        <<Interface>>
        +Course createCourse(CourseData#59; int)
        +void enrollStudent(int#59; int)
    }
    class AssignmentService {
        <<Interface>>
        +Assignment createAssignment(Assignment)
        +AssignmentSubmission submitAssignment(Submission)
        +void gradeSubmission(int#59; double)
    }
    class QuizService {
        <<Interface>>
        +Quiz createQuiz(QuizData)
        +QuizSubmission submitQuiz(QuizSubmissionData)
    }
    class LessonService {
        <<Interface>>
        +Lesson addLesson(Lesson)
        +boolean verifyOtp(int#59; String)
    }
    class FileService {
        <<Interface>>
        +FileEntity uploadFile(MultipartFile#59; int)
    }
    class NotificationService {
        <<Interface>>
        +void sendNotification(Notification)
        +List~Notification~ getUserNotifications(int)
    }
    class StudentService {
        <<Interface>>
        +Student getStudentById(int)
    }
    class InstructorService {
        <<Interface>>
        +Instructor getInstructorById(int)
    }
    class AuthenticationService {
        <<Interface>>
        +JwtAuthenticationResponse signup(SignUpRequest)
        +JwtAuthenticationResponse signin(SignInRequest)
    }
    class JwtService {
        +String generateToken(User)
        +String extractUsername(String)
        +boolean isTokenValid(String#59; User)
    }
    class EmailService {
        +void sendEmail(String#59; String#59; String)
    }
    class UserDetailsService {
        +UserDetails loadUserByEmail(String)
    }

    class AuthenticationController {
        +JwtAuthenticationResponse signup(SignUpRequest)
        +JwtAuthenticationResponse signin(SignInRequest)
    }
    class AdminController {
        +ResponseEntity~User~ setUserRole(int#59; Map~String#59;String~)
        +Admin addAdmin(Admin)
    }
    class CourseController {
        +Course createCourse(CourseData)
        +void uploadFile(MultipartFile#59; int)
        +List~Course~ getCourses()
        +void enrollStudent(int)
    }
    class LessonController {
        +Lesson addLesson(Lesson)
        +List~Lesson~ getLessons(int)
        +String attendLesson(int#59; String)
    }
    class AssignmentController {
        +Assignment createAssignment(Assignment)
        +SubmissionResponse submitAssignment(MultipartFile)
        +void gradeSubmission(int#59; double)
    }
    class QuizController {
        +Quiz createQuiz(QuizData)
        +QuizSubmission submitQuiz(QuizSubmissionData)
    }
    class QuestionController {
        +Question addQuestion(QuestionData)
    }
    class NotificationController {
        +List~Notification~ getNotifications()
        +void markAsRead(int)
    }
    class InstructorController {
        +Instructor addInstructor(Instructor)
        +void deleteInstructor(int)
    }
    class StudentController {
        +Student getStudentProfile()
    }

    class SecurityConfig {
        +void configure(HttpSecurity)
    }
    class JwtAuthenticationFilter {
        +void doFilterInternal(HttpServletRequest#59; HttpServletResponse#59; FilterChain)
    }

    class AdminServiceImpl {
    }
    class AuthenticationServiceImpl {
    }
    class CourseServiceImpl {
    }
    class AssignmentServiceImpl {
    }
    class QuizServiceImpl {
    }
    class LessonServiceImpl {
    }
    class FileServiceImpl {
    }
    class NotificationServiceImpl {
    }
    class StudentServiceImpl {
    }
    class InstructorServiceImpl {
    }

    %% Inheritance Relationships
    User <|-- Admin
    User <|-- Instructor
    User <|-- Student

    %% Composition/Aggregation in course structure
    Course "1" *-- "0..*" Lesson : contains
    Course "1" *-- "0..*" Assignment : contains
    Course "1" *-- "0..*" Quiz : contains
    Course "1" *-- "0..*" FileEntity : contains
    Course "1" *-- "0..*" Notification : receives

    Quiz "1" *-- "0..*" Question : contains
    Assignment "1" *-- "0..*" AssignmentSubmission : receives
    Quiz "1" *-- "0..*" QuizSubmission : receives

    User "1" -- "0..*" Notification : receives
    Student "1" -- "0..*" AssignmentSubmission : submits
    Student "1" -- "0..*" QuizSubmission : submits

    %% Service Dependencies (simplified)
    AuthenticationController ..> AuthenticationService : uses
    AdminController ..> AdminService : uses
    CourseController ..> CourseService : uses
    LessonController ..> LessonService : uses
    AssignmentController ..> AssignmentService : uses
    QuizController ..> QuizService : uses
    QuestionController ..> QuestionService : uses
    NotificationController ..> NotificationService : uses
    InstructorController ..> InstructorService : uses
    StudentController ..> StudentService : uses

    %% Core Services Dependencies
    AuthenticationService ..> UserRepo : uses
    AdminService ..> UserRepo : uses
    CourseService ..> CourseRepo : uses
    LessonService ..> LessonRepo : uses
    AssignmentService ..> AssignmentRepo : uses
    QuizService ..> QuizRepo : uses
    NotificationService ..> NotificationRepo : uses
    AdminService ..> StudentRepo : uses
    AdminService ..> InstructorRepo : uses
    CourseService ..> EmailService : uses
    AssignmentService ..> NotificationService : uses
    QuizService ..> NotificationService : uses

    %% Security Layer
    JwtAuthenticationFilter ..> JwtService : validates
    SecurityConfig ..> JwtAuthenticationFilter : registers
    SecurityConfig ..> UserDetailsService : integrates

    %% DTO Flows
    SignUpRequest --> AuthenticationService : input
    SignInRequest --> AuthenticationService : input
    JwtAuthenticationResponse --> AuthenticationController : output

    CourseData --> CourseService : input
    QuizData --> QuizService : input
    QuestionData --> QuestionService : input
    AttendanceData --> LessonService : input
    SubmissionResponse --> AssignmentController : output
    UserData --> StudentService : output

    %% Implementation relationships
    AdminServiceImpl ..|> AdminService
    AdminServiceImpl ..> StudentRepo
    AdminServiceImpl ..> InstructorRepo
    AuthenticationServiceImpl ..|> AuthenticationService
    CourseServiceImpl ..|> CourseService
    AssignmentServiceImpl ..|> AssignmentService
    QuizServiceImpl ..|> QuizService
    LessonServiceImpl ..|> LessonService
    FileServiceImpl ..|> FileService
    NotificationServiceImpl ..|> NotificationService
    StudentServiceImpl ..|> StudentService
    InstructorServiceImpl ..|> InstructorService
```

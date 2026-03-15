<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
classDiagram
direction TB

%% Grouping by module/purpose
namespace model {
    class User {
        <<Abstract>>
        +id: Long
        +firstName: String
        +lastName: String
        +email: String
        +password: String
        +role: Role
    }
    class Student {
        -attendedLessons: List~Lesson~
        -assignmentSubmissions: List~AssignmentSubmission~
        -quizSubmissions: List~QuizSubmission~
    }
    class Admin {
    }
    class Instructor {
    }
    class Course {
        -title: String
        -description: String
        -instructor: Instructor
        -students: List~Student~
        -lessons: List~Lesson~
        -files: List~FileEntity~
        -assignments: List~Assignment~
        -quizzes: List~Quiz~
        -questions: List~Question~
    }
    class Lesson {
        -title: String
        -otp: String
        -course: Course
        -attendingStudents: List~Student~
    }
    class Assignment {
        -title: String
        -description: String
        -course: Course
        -submissions: List~AssignmentSubmission~
    }
    class AssignmentSubmission {
        -student: Student
        -assignment: Assignment
        -filePath: String
        -grade: Integer
    }
    class Quiz {
        -title: String
        -description: String
        -course: Course
        -questions: List~Question~
        -submissions: List~QuizSubmission~
    }
    class Question {
        -text: String
        -options: List~String~
        -correctOption: Integer
        -quiz: Quiz
        -course: Course
    }
    class QuizSubmission {
        -student: Student
        -quiz: Quiz
        -grade: Integer
    }
    class FileEntity {
        -fileName: String
        -filePath: String
        -course: Course
    }
    class Notification {
        -message: String
        -user: User
        -isRead: boolean
        -timestamp: LocalDateTime
    }
    class Role {
        <<Enumeration>>
        ADMIN
        INSTRUCTOR
        STUDENT
    }
}

namespace service {
    class UserService {
        <<Interface>>
        +loadUserByUsername(username: String): UserDetails
    }
    class AuthenticationService {
        <<Interface>>
        +signup(request: SignUpRequest): JwtAuthenticationResponse
        +signin(request: SignInRequest): JwtAuthenticationResponse
    }
    class JwtService {
        <<Interface>>
        +extractUserName(token: String): String
        +generateToken(userDetails: UserDetails): String
        +isTokenValid(token: String, userDetails: UserDetails): boolean
    }
    class CourseService {
        <<Interface>>
        +createCourse(courseData: CourseData): String
        +enrollStudent(courseId: Long, studentId: Long): String
    }
    class AdminService {
        <<Interface>>
        +addAdmin(adminData: UserData): String
        +deleteAdmin(adminId: Long): String
    }
    class InstructorService {
        <<Interface>>
        +addInstructor(instructorData: UserData): String
        +updateInstructor(instructorId: Long, instructorData: UserData): String
    }
    class StudentService {
        <<Interface>>
        +addStudent(studentData: UserData): String
        +updateStudent(studentId: Long, studentData: UserData): String
    }
    class AssignmentService {
        <<Interface>>
        +addAssignment(courseId: Long, assignmentData: AssignmentData): String
        +submitAssignment(assignmentId: Long, studentId: Long, file: MultipartFile): String
    }
    class LessonService {
        <<Interface>>
        +addLesson(courseId: Long, lessonData: LessonData): String
        +attendLesson(lessonId: Long, studentId: Long, otp: String): String
    }
    class QuizService {
        <<Interface>>
        +addQuiz(courseId: Long, quizData: QuizData): String
        +submitQuiz(quizId: Long, studentId: Long, answers: Map~Long, Integer~): QuizSubmissionData
    }
    class QuestionService {
        <<Interface>>
        +addQuestion(courseId: Long, questionData: QuestionData): String
    }
    class NotificationService {
        <<Interface>>
        +sendNotification(userId: Long, message: String): String
        +getUserNotifications(userId: Long): List~Notification~
    }
    class FileService {
        <<Interface>>
        +uploadFile(courseId: Long, file: MultipartFile): String
    }
}

namespace controller {
    class AuthenticationController {
        +signup(signUpRequest: SignUpRequest): ResponseEntity~JwtAuthenticationResponse~
        +signin(signInRequest: SignInRequest): ResponseEntity~JwtAuthenticationResponse~
    }
    class AdminController {
        +addAdmin(adminData: UserData): ResponseEntity~String~
        +deleteAdmin(adminId: Long): ResponseEntity~String~
        +setUserRole(userId: Long, role: Role): ResponseEntity~String~
    }
    class CourseController {
        +createCourse(courseData: CourseData): ResponseEntity~String~
        +enrollStudent(courseId: Long, studentId: Long): ResponseEntity~String~
        +uploadFile(courseId: Long, file: MultipartFile): ResponseEntity~String~
    }
    class InstructorController {
        +addInstructor(instructorData: UserData): ResponseEntity~String~
        +updateInstructor(instructorId: Long, instructorData: UserData): ResponseEntity~String~
    }
    class StudentController {
        +addStudent(studentData: UserData): ResponseEntity~String~
        +updateStudent(studentId: Long, studentData: UserData): ResponseEntity~String~
    }
    class AssignmentController {
        +addAssignment(courseId: Long, assignmentData: AssignmentData): ResponseEntity~String~
        +submitAssignment(assignmentId: Long, studentId: Long, file: MultipartFile): ResponseEntity~String~
    }
    class LessonController {
        +addLesson(courseId: Long, lessonData: LessonData): ResponseEntity~String~
        +attendLesson(lessonId: Long, studentId: Long, otp: String): ResponseEntity~String~
    }
    class QuizController {
        +addQuiz(courseId: Long, quizData: QuizData): ResponseEntity~String~
        +submitQuiz(quizId: Long, studentId: Long, answers: Map~Long, Integer~): ResponseEntity~QuizSubmissionData~
    }
    class QuestionController {
        +addQuestion(courseId: Long, questionData: QuestionData): ResponseEntity~String~
    }
    class NotificationController {
        +sendNotification(userId: Long, message: String): ResponseEntity~String~
        +getUserNotifications(userId: Long): ResponseEntity~List~Notification~~
    }
}

namespace config {
    class SecurityConfig {
        +securityFilterChain(http: HttpSecurity): SecurityFilterChain
        +passwordEncoder(): PasswordEncoder
        +authenticationProvider(): DaoAuthenticationProvider
        +authenticationManager(config: AuthenticationConfiguration): AuthenticationManager
    }
    class JwtAuthenticationFilter {
        +doFilterInternal(request: HttpServletRequest, response: HttpServletResponse, filterChain: FilterChain): void
    }
}

%% Inheritance relationships
Student <|-- User
Admin <|-- User
Instructor <|-- User

%% Composition/Aggregation relationships
Course "1" *-- "*" Lesson : contains
Course "1" *-- "*" FileEntity : contains
Course "1" *-- "*" Assignment : contains
Course "1" *-- "*" Quiz : contains
Course "1" *-- "*" Question : contains
Assignment "1" *-- "*" AssignmentSubmission : has
Quiz "1" *-- "*" Question : has
Quiz "1" *-- "*" QuizSubmission : has
Lesson "1" o-- "*" Student : attended by
User "1" o-- "*" Notification : receives

%% Service dependencies on Model entities
AuthenticationService ..> User
CourseService ..> Course
CourseService ..> Student
AdminService ..> Admin
InstructorService ..> Instructor
StudentService ..> Student
AssignmentService ..> Assignment
AssignmentService ..> AssignmentSubmission
LessonService ..> Lesson
QuizService ..> Quiz
QuizService ..> Question
QuizService ..> QuizSubmission
QuestionService ..> Question
NotificationService ..> Notification
FileService ..> FileEntity

%% Controller dependencies on Services
AuthenticationController ..> AuthenticationService
AdminController ..> AdminService
CourseController ..> CourseService
CourseController ..> FileService
InstructorController ..> InstructorService
StudentController ..> StudentService
AssignmentController ..> AssignmentService
LessonController ..> LessonService
QuizController ..> QuizService
QuestionController ..> QuestionService
NotificationController ..> NotificationService

%% Security dependencies
SecurityConfig ..> JwtAuthenticationFilter
JwtAuthenticationFilter ..> JwtService
JwtAuthenticationFilter ..> UserService

%% Force peer user types onto same row
Student ~~ Admin
Admin ~~ Instructor

%% Force main service interfaces onto same row
AuthenticationService ~~ UserService
UserService ~~ JwtService
JwtService ~~ CourseService
CourseService ~~ AdminService
AdminService ~~ InstructorService
InstructorService ~~ StudentService
StudentService ~~ AssignmentService
AssignmentService ~~ LessonService
LessonService ~~ QuizService
QuizService ~~ QuestionService
QuestionService ~~ NotificationService
NotificationService ~~ FileService

%% Force main controllers onto same row
AuthenticationController ~~ AdminController
AdminController ~~ CourseController
CourseController ~~ InstructorController
InstructorController ~~ StudentController
StudentController ~~ AssignmentController
AssignmentController ~~ LessonController
LessonController ~~ QuizController
QuizController ~~ QuestionController
QuestionController ~~ NotificationController
```

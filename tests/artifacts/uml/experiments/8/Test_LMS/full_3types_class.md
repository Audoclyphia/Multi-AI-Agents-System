<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    %% Grouping classes by module using namespaces
    namespace model_user_related {
        class User {
            <<Abstract>>
            +int id
            +String email
            +String password
            +String name
            +Role role
        }

        class Admin {
            +String phoneNumber
        }

        class Instructor {
            +String department
        }

        class Student {
            +String major
        }
    }

    namespace model_course_related {
        class Course {
            +int id
            +String title
            +String description
            +Integer duration
        }

        class Lesson {
            +int id
            +String title
            +int OTP
        }

        class FileEntity {
            +int id
            +String filename
            +String filepath
            +String contentType
            +long size
        }
    }

    namespace model_course_related_assignment_related {
        class Assignment {
            +int id
            +String title
            +String description
            +int grade
        }

        class AssignmentSubmission {
            +int id
            +String submittedFileUrl
            +int grade
            +String feedback
        }
    }

    namespace model_course_related_quiz_related {
        class Quiz {
            +int id
            +String title
            +int passingGrade
        }

        class Question {
            +int id
            +String text
            +String optionA
            +String optionB
            +String optionC
            +String optionD
            +char correctOption
        }

        class QuizSubmission {
            +int id
            +int score
        }
    }

    namespace dao_request {
        class SignUpRequest {
            +String email
            +String password
            +String name
            +Role role
        }

        class SignInRequest {
            +String email
            +String password
        }
    }

    namespace dao_response {
        class JwtAuthenticationResponse {
            +String token
            +Integer userId
        }
    }

    namespace dto {
        class CourseData {
            +String title
            +String description
            +Integer duration
        }

        class QuestionData {
            +String text
            +String optionA
            +String optionB
            +String optionC
            +String optionD
            +char correctOption
        }

        class QuizData {
            +String title
            +int passingGrade
        }

        class QuizSubmissionData {
            +int quizId
            +Map~Integer, Character~ answers
        }

        class SubmissionResponse {
            +int submissionId
            +String message
        }

        class UserData {
            +int id
            +String name
            +String email
            +Role role
        }

        class AttendanceData {
            +int lessonId
            +int studentId
        }
    }

    namespace repository {
        class UserRepo {
            +findById(int id) User
            +findByEmail(String email) Optional~User~
            +save(User user) User
        }

        class AdminRepo {
            +findByEmail(String email) Optional~Admin~
        }

        class InstructorRepo {
            +findByEmail(String email) Optional~Instructor~
        }

        class StudentRepo {
            +findByEmail(String email) Optional~Student~
        }

        class CourseRepo {
            +findById(int id) Optional~Course~
            +save(Course course) Course
        }

        class LessonRepo {
            +findById(int id) Optional~Lesson~
            +save(Lesson lesson) Lesson
        }

        class AssignmentRepo {
            +save(Assignment assignment) Assignment
        }

        class AssignmentSubmissionRepo {
            +save(AssignmentSubmission submission) AssignmentSubmission
        }

        class QuizRepo {
            +save(Quiz quiz) Quiz
        }

        class QuestionRepo {
            +save(Question question) Question
        }

        class QuizSubmissionRepo {
            +save(QuizSubmission submission) QuizSubmission
        }

        class FileRepo {
            +save(FileEntity file) FileEntity
        }

        class NotificationRepo {
            +save(Notification notification) Notification
        }
    }

    namespace service {
        class UserService {
            +User getUserById(int id)
            +User updateUser(int id, User user)
        }

        class AdminService {
            +Admin addAdmin(Admin admin)
            +Admin getAdmin(Integer id)
            +void deleteAdmin(Integer id)
            +Admin updateAdmin(Integer id, Admin admin)
            +List~Admin~ getAll()
            +User setUserRole(int userId, String roleName)
        }

        class InstructorService {
            +Instructor addInstructor(Instructor instructor)
            +Instructor getInstructorById(int id)
        }

        class StudentService {
            +Student addStudent(Student student)
            +Student getStudentById(int id)
        }

        class CourseService {
            +Course createCourse(CourseData data, int instructorId)
            +Course getCourseById(int id)
            +List~Course~ getAllCourses()
            +void enrollStudent(int courseId, int studentId)
        }

        class LessonService {
            +Lesson addLesson(int courseId, Lesson lesson)
            +void markAttendance(int lessonId, int studentId)
        }

        class AssignmentService {
            +Assignment createAssignment(Assignment assignment, int courseId)
            +AssignmentSubmission submitAssignment(AssignmentSubmission submission, int assignmentId, int studentId)
            +void gradeSubmission(int submissionId, int grade, String feedback)
        }

        class QuizService {
            +Quiz createQuiz(QuizData quizData, int courseId)
            +QuizSubmission submitQuiz(QuizSubmissionData submissionData, int studentId)
        }

        class QuestionService {
            +Question addQuestionToBank(QuestionData questionData, int courseId)
        }

        class FileService {
            +FileEntity uploadFile(MultipartFile file, int lessonId)
        }

        class NotificationService {
            +Notification sendNotification(String message, int recipientId)
        }

        class JwtService {
            +String generateToken(User user)
            +String extractUsername(String token)
            +boolean isTokenValid(String token, User user)
        }

        class AuthenticationService {
            +JwtAuthenticationResponse signup(SignUpRequest request)
            +JwtAuthenticationResponse signin(SignInRequest request)
        }
    }

    namespace controller {
        class AuthenticationController {
            +JwtAuthenticationResponse signup(SignUpRequest request)
            +JwtAuthenticationResponse signin(SignInRequest request)
        }

        class AdminController {
            +ResponseEntity~?~ setUserRole(int id, Map~String,String~ request)
            +Admin addAdmin(Admin admin)
        }

        class InstructorController {
            +Instructor addInstructor(Instructor instructor)
            +void deleteInstructor(int id)
        }

        class StudentController {
            +Student addStudent(Student student)
            +void deleteStudent(int id)
        }

        class CourseController {
            +Course createCourse(CourseData courseData)
            +void enrollStudent(int courseId, int studentId)
            +List~Course~ getAllCourses()
        }

        class LessonController {
            +Lesson addLesson(int courseId, Lesson lesson)
            +void markAttendance(int lessonId, int studentId)
        }

        class AssignmentController {
            +Assignment addAssignment(Assignment assignment)
            +AssignmentSubmission submitAssignment(int assignmentId, int studentId, MultipartFile file)
            +void gradeSubmission(int submissionId, Map~String,Object~ gradingData)
        }

        class QuizController {
            +Quiz addQuiz(QuizData quizData)
            +QuizSubmission submitQuiz(QuizSubmissionData submissionData)
        }

        class QuestionController {
            +Question addQuestion(QuestionData questionData)
        }

        class NotificationController {
            +List~Notification~ getNotificationsForUser(int userId)
            +void markAsRead(int notificationId)
        }
    }

    namespace model {
        class Notification {
            +int id
            +String message
            +boolean readStatus
            +User recipient
        }
    }

    %% Relationships - Inheritance
    User <|-- Admin
    User <|-- Instructor
    User <|-- Student

    %% Associations and Dependencies
    Instructor --> Course : teaches
    Student --> Course : enrolls in
    Course --> Lesson : contains
    Course --> Assignment : contains
    Course --> Quiz : contains
    Course --> Question : has question bank
    Lesson --> FileEntity : has materials
    Lesson "0..*" --> "0..*" Student : attendance
    Assignment --> AssignmentSubmission : receives
    Quiz --> Question : includes
    Quiz --> QuizSubmission : receives
    Student --> Notification : receives
    Student --> AssignmentSubmission : submits
    Student --> QuizSubmission : submits

    %% Controller to Service dependencies
    AuthenticationController ..> AuthenticationService : uses
    AdminController ..> AdminService : uses
    InstructorController ..> InstructorService : uses
    StudentController ..> StudentService : uses
    CourseController ..> CourseService : uses
    LessonController ..> LessonService : uses
    AssignmentController ..> AssignmentService : uses
    QuizController ..> QuizService : uses
    QuestionController ..> QuestionService : uses
    NotificationController ..> NotificationService : uses

    %% Service to Repository dependencies
    UserService ..> UserRepo : uses
    AdminService ..> AdminRepo : uses
    InstructorService ..> InstructorRepo : uses
    StudentService ..> StudentRepo : uses
    CourseService ..> CourseRepo : uses
    LessonService ..> LessonRepo : uses
    AssignmentService ..> AssignmentRepo : uses
    AssignmentService ..> AssignmentSubmissionRepo : uses
    QuizService ..> QuizRepo : uses
    QuizService ..> QuestionRepo : uses
    QuizService ..> QuizSubmissionRepo : uses
    QuestionService ..> QuestionRepo : uses
    FileService ..> FileRepo : uses
    NotificationService ..> NotificationRepo : uses
    AuthenticationService ..> UserRepo : uses
    AuthenticationService ..> JwtService : uses

    %% DTO and Request/Response flows
    SignUpRequest --> AuthenticationService : input
    SignInRequest --> AuthenticationService : input
    JwtAuthenticationResponse --> AuthenticationController : output
    CourseData --> CourseService : input
    QuestionData --> QuestionService : input
    QuizData --> QuizService : input
    QuizSubmissionData --> QuizService : input
    SubmissionResponse --> AssignmentController : output
    UserData --> StudentController : output
    AttendanceData --> LessonController : input
```

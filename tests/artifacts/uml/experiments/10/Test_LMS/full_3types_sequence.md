<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Client"
        actor User
    end
    box "Controllers"
        participant CourseController
        participant AuthenticationController
        participant AdminController
        participant InstructorController
        participant AssignmentController
        participant LessonController
        participant QuizController
        participant StudentController
        participant NotificationController
        participant QuestionController
    end
    box "Services"
        participant CourseService
        participant AuthenticationService
        participant AdminService
        participant InstructorService
        participant AssignmentService
        participant LessonService
        participant QuizService
        participant StudentService
        participant NotificationService
        participant QuestionService
        participant JwtService
        participant UserService
        participant FileService
        participant EmailService
    end
    box "Repositories"
        participant CourseRepo
        participant UserRepo
        participant AdminRepo
        participant InstructorRepo
        participant StudentRepo
        participant AssignmentRepo
        participant AssignmentSubmissionRepo
        participant LessonRepo
        participant QuizRepo
        participant QuizSubmissionRepo
        participant QuestionRepo
        participant NotificationRepo
        participant FileRepo
    end

    %% Authentication Flow
    User->>AuthenticationController: POST /auth/signin (SignInRequest)
    AuthenticationController->>AuthenticationService: signin(SignInRequest)
    AuthenticationService->>UserRepo: findByEmail(email)
    UserRepo-->>AuthenticationService: User
    AuthenticationService->>JwtService: generateToken(User)
    JwtService-->>AuthenticationService: token
    AuthenticationService-->>AuthenticationController: JwtAuthenticationResponse
    AuthenticationController-->>User: JWT Token

    %% Course Creation Flow
    User->>CourseController: POST /course/create (CourseData, JWT)
    CourseController->>JwtService: extractUserName(token)
    JwtService-->>CourseController: email
    CourseController->>UserService: getUserByEmail(email)
    UserService->>UserRepo: findByEmail(email)
    UserRepo-->>UserService: User
    UserService-->>CourseController: User
    CourseController->>CourseService: addCourse(CourseData)
    CourseService->>CourseRepo: save(Course)
    CourseRepo-->>CourseService: Course
    CourseService-->>CourseController: Course
    CourseController-->>User: Course

    %% Student Enrollment Flow
    User->>CourseController: POST /course/{courseId}/enroll (JWT)
    CourseController->>JwtService: extractUserName(token)
    JwtService-->>CourseController: email
    CourseController->>UserService: getUserByEmail(email)
    UserService->>UserRepo: findByEmail(email)
    UserRepo-->>UserService: User
    UserService-->>CourseController: User
    CourseController->>CourseService: enrollInCourse(userId, courseId)
    CourseService->>CourseRepo: findById(courseId)
    CourseRepo-->>CourseService: Course
    CourseService->>StudentRepo: findById(userId)
    StudentRepo-->>CourseService: Student
    CourseService->>CourseRepo: save(Course)
    CourseRepo-->>CourseService: Course
    CourseService-->>CourseController: enrollment success message
    CourseController-->>User: enrollment success message

    %% Assignment Submission Flow
    User->>AssignmentController: POST /assignment/{id}/submit (file, JWT)
    AssignmentController->>JwtService: extractUserName(token)
    JwtService-->>AssignmentController: email
    AssignmentController->>UserService: getUserByEmail(email)
    UserService->>UserRepo: findByEmail(email)
    UserRepo-->>UserService: User
    UserService-->>AssignmentController: User
    AssignmentController->>AssignmentService: submitAssignment(assignmentId, file, userId)
    AssignmentService->>AssignmentRepo: findById(assignmentId)
    AssignmentRepo-->>AssignmentService: Assignment
    AssignmentService->>FileService: uploadFile(file)
    FileService->>FileRepo: save(FileEntity)
    FileRepo-->>FileService: FileEntity
    FileService-->>AssignmentService: FileEntity
    AssignmentService->>AssignmentSubmissionRepo: save(AssignmentSubmission)
    AssignmentSubmissionRepo-->>AssignmentService: AssignmentSubmission
    AssignmentService-->>AssignmentController: SubmissionResponse
    AssignmentController-->>User: SubmissionResponse
```

<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Client"
        actor User
    end
    box "REST Controllers"
        participant CourseController
        participant AuthenticationController
        participant AdminController
        participant InstructorController
        participant StudentController
        participant AssignmentController
        participant QuizController
        participant QuestionController
        participant LessonController
        participant NotificationController
    end
    box "Services"
        participant CourseService
        participant AuthenticationService
        participant AdminService
        participant InstructorService
        participant StudentService
        participant AssignmentService
        participant QuizService
        participant QuestionService
        participant LessonService
        participant NotificationService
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
        participant QuizRepo
        participant QuestionRepo
        participant LessonRepo
        participant FileRepo
        participant NotificationRepo
    end

    %% User authentication flow
    User->>AuthenticationController: POST /auth/signin (SignInRequest)
    AuthenticationController->>AuthenticationService: signin(SignInRequest)
    AuthenticationService->>UserRepo: findByEmail(email)
    UserRepo-->>AuthenticationService: User
    AuthenticationService->>JwtService: generateToken(User)
    JwtService-->>AuthenticationService: JWT token
    AuthenticationService-->>AuthenticationController: JwtAuthenticationResponse
    AuthenticationController-->>User: JwtAuthenticationResponse (token)

    %% Course creation flow (Instructor)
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

    %% Admin adds a new instructor
    User->>AdminController: POST /admin/user/{id}/role (role#61#59;INSTRUCTOR)
    AdminController->>AdminService: setUserRole(id, role)
    AdminService->>UserRepo: findById(id)
    UserRepo-->>AdminService: User
    AdminService->>UserRepo: save(User)
    UserRepo-->>AdminService: User
    AdminService-->>AdminController: User
    AdminController-->>User: User

    %% Student enrolls in a course
    User->>CourseController: POST /course/{courseId}/enroll (JWT)
    CourseController->>JwtService: extractUserName(token)
    JwtService-->>CourseController: email
    CourseController->>UserService: getUserByEmail(email)
    UserService->>UserRepo: findByEmail(email)
    UserRepo-->>UserService: User
    UserService-->>CourseController: User
    CourseController->>CourseService: enrollInCourse(userId, courseId)
    CourseService->>EmailService: sendEnrollmentNotification(...)
    EmailService-->>CourseService: 
    CourseService-->>CourseController: "Enrollment successful"
    CourseController-->>User: "Enrollment successful"
```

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
        participant AssignmentController
        participant QuizController
        participant LessonController
        participant AdminController
        participant NotificationController
    end
    box "Services"
        participant CourseService
        participant AuthenticationService
        participant AssignmentService
        participant QuizService
        participant LessonService
        participant AdminService
        participant NotificationService
        participant JwtService
        participant UserService
        participant FileService
        participant EmailService
    end
    box "Repositories"
        participant CourseRepo
        participant UserRepo
        participant AssignmentRepo
        participant QuizRepo
        participant LessonRepo
        participant NotificationRepo
        participant FileRepo
        participant AssignmentSubmissionRepo
        participant QuizSubmissionRepo
    end

    %% User signs up
    User->>+AuthenticationController: signUp(SignUpRequest)
    AuthenticationController->>+AuthenticationService: signup(SignUpRequest)
    AuthenticationService->>+UserRepo: save(user)
    UserRepo-->>-AuthenticationService: savedUser
    AuthenticationService->>+JwtService: generateToken(user)
    JwtService-->>-AuthenticationService: jwtToken
    AuthenticationService-->>-AuthenticationController: JwtAuthenticationResponse
    AuthenticationController-->>-User: JwtAuthenticationResponse

    %% User signs in
    User->>+AuthenticationController: signIn(SignInRequest)
    AuthenticationController->>+AuthenticationService: signin(SignInRequest)
    AuthenticationService->>+UserRepo: findByEmail(email)
    UserRepo-->>-AuthenticationService: user
    alt user exists #59; password valid
        AuthenticationService->>+JwtService: generateToken(user)
        JwtService-->>-AuthenticationService: jwtToken
        AuthenticationService-->>AuthenticationController: JwtAuthenticationResponse
    else authentication fails
        AuthenticationService-->>AuthenticationController: error
    end
    AuthenticationController-->>-User: JwtAuthenticationResponse or error

    %% Instructor creates a course
    User->>+CourseController: addCourse(CourseData#59; Authorization header)
    CourseController->>+JwtService: extractUserName(token)
    JwtService-->>-CourseController: email
    CourseController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: user
    UserService-->>-CourseController: user
    CourseController->>+CourseService: addCourse(CourseData with instructorId)
    CourseService->>+CourseRepo: save(course)
    CourseRepo-->>-CourseService: savedCourse
    CourseService-->>-CourseController: Course
    CourseController-->>-User: Course

    %% Student enrolls in a course
    User->>+CourseController: enrollInCourse(courseId#59; Authorization header)
    CourseController->>+JwtService: extractUserName(token)
    JwtService-->>-CourseController: email
    CourseController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: user
    UserService-->>-CourseController: user
    CourseController->>+CourseService: enrollInCourse(userId#59; courseId)
    CourseService->>+CourseRepo: findById(courseId)
    CourseRepo-->>-CourseService: optionalCourse
    CourseService->>+UserRepo: findById(userId)
    UserRepo-->>-CourseService: optionalUser
    CourseService->>+EmailService: sendEnrollmentEmail(user#59; course)
    EmailService-->>-CourseService: email sent
    CourseService-->>-CourseController: enrollment message
    CourseController-->>-User: enrollment message

    %% Instructor uploads a file to a course
    User->>+CourseController: uploadFile(courseId#59; MultipartFile)
    CourseController->>+CourseService: uploadFile(courseId#59; file)
    CourseService->>+FileService: uploadFile(file)
    FileService->>+FileRepo: save(fileEntity)
    FileRepo-->>-FileService: savedFileEntity
    FileService-->>-CourseService: FileEntity
    CourseService-->>-CourseController: FileEntity
    CourseController-->>-User: FileEntity

    %% Instructor creates an assignment
    User->>+AssignmentController: addAssignment(courseId#59; Assignment)
    AssignmentController->>+AssignmentService: addAssignment(courseId#59; assignment)
    AssignmentService->>+AssignmentRepo: save(assignment)
    AssignmentRepo-->>-AssignmentService: savedAssignment
    AssignmentService-->>-AssignmentController: Assignment
    AssignmentController-->>-User: Assignment

    %% Student submits an assignment
    User->>+AssignmentController: submitAssignment(assignmentId#59; MultipartFile#59; Authorization header)
    AssignmentController->>+JwtService: extractUserName(token)
    JwtService-->>-AssignmentController: email
    AssignmentController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: user
    UserService-->>-AssignmentController: user
    AssignmentController->>+AssignmentService: submitAssignment(assignmentId#59; file#59; user)
    AssignmentService->>+FileService: uploadFile(file)
    FileService->>+FileRepo: save(fileEntity)
    FileRepo-->>-FileService: savedFileEntity
    FileService-->>-AssignmentService: FileEntity
    AssignmentService->>+AssignmentSubmissionRepo: save(submission)
    AssignmentSubmissionRepo-->>-AssignmentService: savedSubmission
    AssignmentService-->>-AssignmentController: SubmissionResponse
    AssignmentController-->>-User: SubmissionResponse

    %% Instructor creates a quiz
    User->>+QuizController: addQuiz(QuizData#59; Authorization header)
    QuizController->>+JwtService: extractUserName(token)
    JwtService-->>-QuizController: email
    QuizController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: user
    UserService-->>-QuizController: user
    QuizController->>+QuizService: addQuiz(QuizData)
    QuizService->>+QuizRepo: save(quiz)
    QuizRepo-->>-QuizService: savedQuiz
    QuizService-->>-QuizController: Quiz
    QuizController-->>-User: Quiz

    %% Student submits a quiz
    User->>+QuizController: submitQuiz(quizId#59; QuizSubmissionData#59; Authorization header)
    QuizController->>+JwtService: extractUserName(token)
    JwtService-->>-QuizController: email
    QuizController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: user
    UserService-->>-QuizController: user
    QuizController->>+QuizService: submitQuiz(quizId#59; submissionData#59; user)
    QuizService->>+QuizRepo: findById(quizId)
    QuizRepo-->>-QuizService: optionalQuiz
    QuizService->>+QuizSubmissionRepo: save(submission)
    QuizSubmissionRepo-->>-QuizService: savedSubmission
    QuizService->>QuizService: autoGradeSubmission(submission)
    QuizService-->>-QuizController: QuizSubmissionData
    QuizController-->>-User: QuizSubmissionData

    %% Instructor adds a lesson
    User->>+LessonController: addLesson(Lesson#59; Authorization header)
    LessonController->>+JwtService: extractUserName(token)
    JwtService-->>-LessonController: email
    LessonController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: user
    UserService-->>-LessonController: user
    LessonController->>+LessonService: addLesson(Lesson)
    LessonService->>+LessonRepo: save(lesson)
    LessonRepo-->>-LessonService: savedLesson
    LessonService-->>-LessonController: Lesson
    LessonController-->>-User: Lesson

    %% Admin assigns a user role
    User->>+AdminController: setUserRole(userId#59; role)
    AdminController->>+AdminService: setUserRole(userId#59; role)
    AdminService->>+UserRepo: findById(userId)
    UserRepo-->>-AdminService: optionalUser
    AdminService->>+UserRepo: save(user)
    UserRepo-->>-AdminService: savedUser
    AdminService-->>-AdminController: User
    AdminController-->>-User: User

    %% System sends a notification
    Note over NotificationService,UserRepo: Notification triggered by an event
    NotificationService->>+NotificationRepo: save(notification)
    NotificationRepo-->>-NotificationService: savedNotification
    NotificationService->>+UserRepo: findById(userId)
    UserRepo-->>-NotificationService: optionalUser

    %% User retrieves notifications
    User->>+NotificationController: getMyNotifications(Authorization header)
    NotificationController->>+JwtService: extractUserName(token)
    JwtService-->>-NotificationController: email
    NotificationController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: user
    UserService-->>-NotificationController: user
    NotificationController->>+NotificationService: getNotificationsForUser(userId)
    NotificationService->>+NotificationRepo: findByUserId(userId)
    NotificationRepo-->>-NotificationService: notifications
    NotificationService-->>-NotificationController: List#60#59;Notification#62#59;
    NotificationController-->>-User: List#60#59;Notification#62#59;
```

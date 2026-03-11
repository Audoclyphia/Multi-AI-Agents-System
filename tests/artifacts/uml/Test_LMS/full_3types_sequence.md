<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Client"
        actor User
    end
    box "Controllers"
        participant AuthController as AuthenticationController
        participant CourseController as CourseController
        participant AssignmentController as AssignmentController
        participant QuizController as QuizController
        participant LessonController as LessonController
    end
    box "Services"
        participant AuthService as AuthenticationService
        participant CourseService as CourseService
        participant AssignmentService as AssignmentService
        participant QuizService as QuizService
        participant LessonService as LessonService
        participant JwtService as JwtService
        participant UserService as UserService
        participant StudentService as StudentService
        participant FileService as FileService
    end
    box "Repositories"
        participant UserRepo as UserRepo
        participant CourseRepo as CourseRepo
        participant AssignmentRepo as AssignmentRepo
        participant QuizRepo as QuizRepo
        participant LessonRepo as LessonRepo
        participant AssignmentSubmissionRepo as AssignmentSubmissionRepo
        participant QuizSubmissionRepo as QuizSubmissionRepo
        participant QuestionRepo as QuestionRepo
    end

    %% Authentication Flow
    User->>+AuthController: POST /auth/signin (SignInRequest)
    AuthController->>+AuthService: signin(SignInRequest)
    AuthService->>+UserRepo: findByEmail(email)
    UserRepo-->>-AuthService: User
    AuthService->>+JwtService: generateToken(User)
    JwtService-->>-AuthService: token
    AuthService-->>-AuthController: JwtAuthenticationResponse
    AuthController-->>-User: JWT token

    %% Course Creation Flow
    User->>+CourseController: POST /course/create (CourseData#59; JWT)
    CourseController->>+JwtService: extractUserName(token)
    JwtService-->>-CourseController: email
    CourseController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: User
    UserService-->>-CourseController: User
    alt User not found
        CourseController-->>User: null
    else User found
        CourseController->>+CourseService: addCourse(CourseData)
        CourseService->>+CourseRepo: save(Course)
        CourseRepo-->>-CourseService: saved Course
        CourseService-->>-CourseController: Course
        CourseController-->>-User: Course
    end

    %% Assignment Submission Flow
    User->>+AssignmentController: POST /assignment/{id}/submit (file#59; JWT)
    AssignmentController->>+JwtService: extractUserName(token)
    JwtService-->>-AssignmentController: email
    AssignmentController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: User
    UserService-->>-AssignmentController: User
    alt User not found
        AssignmentController-->>User: error
    else User found
        AssignmentController->>+AssignmentService: submitAssignment(assignmentId#59; file#59; userId)
        AssignmentService->>+AssignmentRepo: findById(assignmentId)
        AssignmentRepo-->>-AssignmentService: Assignment
        AssignmentService->>+FileService: save file
        FileService-->>-AssignmentService: file saved
        AssignmentService->>+AssignmentSubmissionRepo: save(AssignmentSubmission)
        AssignmentSubmissionRepo-->>-AssignmentService: saved
        AssignmentService-->>-AssignmentController: SubmissionResponse
        AssignmentController-->>-User: SubmissionResponse
    end

    %% Quiz Submission Flow
    User->>+QuizController: POST /quiz/{id}/submit (QuizSubmissionData#59; JWT)
    QuizController->>+QuizService: submitQuiz(quizId#59; QuizSubmissionData)
    QuizService->>+QuizRepo: findById(quizId)
    QuizRepo-->>-QuizService: Quiz
    QuizService->>+QuestionRepo: find questions
    QuestionRepo-->>-QuizService: questions
    QuizService->>+QuizSubmissionRepo: save(QuizSubmission)
    QuizSubmissionRepo-->>-QuizService: saved
    QuizService-->>-QuizController: QuizSubmissionData (graded)
    QuizController-->>-User: result

    %% Lesson Attendance Flow
    User->>+LessonController: POST /lesson/{id}/attend (otp)
    LessonController->>+LessonService: attendLesson(lessonId#59; otp#59; userId)
    LessonService->>+LessonRepo: findById(lessonId)
    LessonRepo-->>-LessonService: Lesson
    alt OTP valid
        LessonService->>+StudentService: record attendance
        StudentService-->>-LessonService: recorded
        LessonService-->>-LessonController: success
        LessonController-->>-User: Attendance recorded
    else OTP invalid
        LessonService-->>-LessonController: error
        LessonController-->>User: Invalid OTP
    end
```

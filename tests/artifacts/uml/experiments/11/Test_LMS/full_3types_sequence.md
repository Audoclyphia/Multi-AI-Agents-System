<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Client"
        actor User as "User"
    end
    box "Controllers"
        participant AuthC as "AuthenticationController"
        participant CourseC as "CourseController"
        participant AssignC as "AssignmentController"
        participant QuizC as "QuizController"
        participant LessonC as "LessonController"
        participant AdminC as "AdminController"
        participant InstructC as "InstructorController"
        participant StudentC as "StudentController"
    end
    box "Services"
        participant AuthS as "AuthenticationService"
        participant JwtS as "JwtService"
        participant UserS as "UserService"
        participant CourseS as "CourseService"
        participant AssignS as "AssignmentService"
        participant QuizS as "QuizService"
        participant LessonS as "LessonService"
        participant AdminS as "AdminService"
        participant InstructS as "InstructorService"
        participant StudentS as "StudentService"
    end
    box "Repositories"
        participant UserR as "UserRepo"
        participant CourseR as "CourseRepo"
        participant AssignR as "AssignmentRepo"
        participant QuizR as "QuizRepo"
        participant LessonR as "LessonRepo"
        participant AdminR as "AdminRepo"
        participant InstructR as "InstructorRepo"
        participant StudentR as "StudentRepo"
    end

    %% Authentication Flow
    User->>+AuthC: POST /auth/signup (SignUpRequest)
    AuthC->>+AuthS: signUp(SignUpRequest)
    AuthS->>+UserR: save(user)
    UserR-->>-AuthS: User
    AuthS-->>-AuthC: JwtAuthenticationResponse
    AuthC-->>-User: JwtAuthenticationResponse

    User->>+AuthC: POST /auth/signin (SignInRequest)
    AuthC->>+AuthS: signIn(SignInRequest)
    AuthS->>+UserR: findByEmail(email)
    UserR-->>-AuthS: Optional<User>
    AuthS->>+JwtS: generateToken(user)
    JwtS-->>-AuthS: token
    AuthS-->>-AuthC: JwtAuthenticationResponse
    AuthC-->>-User: JwtAuthenticationResponse

    %% Course Creation Flow
    User->>+CourseC: POST /course/create (CourseData#59; JWT)
    CourseC->>+JwtS: extractUserName(token)
    JwtS-->>-CourseC: email
    CourseC->>+UserS: getUserByEmail(email)
    UserS->>+UserR: findByEmail(email)
    UserR-->>-UserS: Optional<User>
    UserS-->>-CourseC: User
    CourseC->>+CourseS: addCourse(CourseData)
    CourseS->>+CourseR: save(course)
    CourseR-->>-CourseS: Course
    CourseS-->>-CourseC: Course
    CourseC-->>-User: Course

    %% Student Course Enrollment
    User->>+CourseC: POST /course/{id}/enroll (JWT)
    CourseC->>+JwtS: extractUserName(token)
    JwtS-->>-CourseC: email
    CourseC->>+UserS: getUserByEmail(email)
    UserS->>+UserR: findByEmail(email)
    UserR-->>-UserS: Optional<User>
    UserS-->>-CourseC: User
    CourseC->>+CourseS: enrollInCourse(userId#59; courseId)
    CourseS->>+CourseR: findById(courseId)
    CourseR-->>-CourseS: Optional<Course>
    CourseS->>+UserR: findById(userId)
    UserR-->>-CourseS: Optional<User>
    CourseS->>CourseR: save(course)
    CourseR-->>CourseS: Course
    CourseS-->>-CourseC: String
    CourseC-->>-User: String

    %% Assignment Submission Flow
    User->>+AssignC: POST /assignment/{id}/submit (file#59; JWT)
    AssignC->>+JwtS: extractUserName(token)
    JwtS-->>-AssignC: email
    AssignC->>+UserS: getUserByEmail(email)
    UserS->>+UserR: findByEmail(email)
    UserR-->>-UserS: Optional<User>
    UserS-->>-AssignC: User
    AssignC->>+AssignS: submitAssignment(assignmentId#59; file#59; userId)
    AssignS->>+AssignR: findById(assignmentId)
    AssignR-->>-AssignS: Optional<Assignment>
    AssignS->>AssignR: save(assignmentSubmission)
    AssignR-->>AssignS: AssignmentSubmission
    AssignS-->>-AssignC: SubmissionResponse
    AssignC-->>-User: SubmissionResponse

    %% Admin Role Management
    User->>+AdminC: POST /admin/user/{id}/role (role#59; JWT)
    AdminC->>+AdminS: setUserRole(userId#59; role)
    AdminS->>+UserR: findById(userId)
    UserR-->>-AdminS: Optional<User>
    AdminS->>UserR: save(user)
    UserR-->>AdminS: User
    AdminS-->>-AdminC: User
    AdminC-->>-User: ResponseEntity<User>
```

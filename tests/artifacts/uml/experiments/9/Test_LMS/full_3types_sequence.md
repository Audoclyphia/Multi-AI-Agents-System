<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    actor User as "User (Client)"
    box "API Layer (Controllers)"
        participant CourseController as "CourseController"
        participant AuthenticationController as "AuthenticationController"
        participant AssignmentController as "AssignmentController"
        participant QuizController as "QuizController"
    end
    box "Service Layer"
        participant CourseService as "CourseService"
        participant AuthenticationService as "AuthenticationService"
        participant JwtService as "JwtService"
        participant UserService as "UserService"
        participant AssignmentService as "AssignmentService"
        participant QuizService as "QuizService"
    end
    box "Persistence Layer (Repositories)"
        participant CourseRepo as "CourseRepo"
        participant UserRepo as "UserRepo"
        participant AssignmentRepo as "AssignmentRepo"
        participant QuizRepo as "QuizRepo"
    end

    %% Authentication Flow
    User->>+AuthenticationController: POST /auth/signin (SignInRequest)
    AuthenticationController->>+AuthenticationService: signin(request)
    AuthenticationService->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: User entity
    UserService-->>-AuthenticationService: User
    AuthenticationService->>+JwtService: generateToken(user)
    JwtService-->>-AuthenticationService: JWT token
    AuthenticationService-->>-AuthenticationController: JwtAuthenticationResponse
    AuthenticationController-->>-User: JWT Token (in response)

    %% Course Creation Flow (Instructor)
    User->>+CourseController: POST /course/create (CourseData#59; JWT)
    CourseController->>+JwtService: extractUserName(token)
    JwtService-->>-CourseController: email
    CourseController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: User entity
    UserService-->>-CourseController: Instructor User
    CourseController->>+CourseService: addCourse(CourseData with instructorId)
    CourseService->>+CourseRepo: save(Course)
    CourseRepo-->>-CourseService: saved Course entity
    CourseService-->>-CourseController: Course
    CourseController-->>-User: Course entity

    %% Assignment Submission Flow (Student)
    User->>+AssignmentController: POST /assignment/{id}/submit (file#59; JWT)
    AssignmentController->>+JwtService: extractUserName(token)
    JwtService-->>-AssignmentController: email
    AssignmentController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: Student User entity
    UserService-->>-AssignmentController: Student User
    AssignmentController->>+AssignmentService: submitAssignment(assignmentId#59; file#59; studentId)
    AssignmentService->>+AssignmentRepo: findById(assignmentId)
    AssignmentRepo-->>-AssignmentService: Assignment entity
    AssignmentService->>+AssignmentService: saveSubmission(file#59; student#59; assignment)
    AssignmentService-->>-AssignmentController: SubmissionResponse
    AssignmentController-->>-User: SubmissionResponse DTO

    %% Quiz Submission Flow (Student)
    User->>+QuizController: POST /quiz/{id}/submit (QuizSubmissionData#59; JWT)
    QuizController->>+JwtService: extractUserName(token)
    JwtService-->>-QuizController: email
    QuizController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: Student User entity
    UserService-->>-QuizController: Student User
    QuizController->>+QuizService: submitQuiz(quizId#59; submissionData#59; studentId)
    QuizService->>+QuizRepo: findById(quizId)
    QuizRepo-->>-QuizService: Quiz entity
    QuizService->>+QuizService: gradeAndSaveSubmission(quiz#59; submissionData#59; student)
    QuizService-->>-QuizController: QuizSubmissionData (graded)
    QuizController-->>-User: Graded QuizSubmissionData
```

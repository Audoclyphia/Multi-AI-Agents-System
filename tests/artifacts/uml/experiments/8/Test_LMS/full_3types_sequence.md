<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Client"
        participant User as "User"
    end
    box "Backend Services"
        participant AuthController as "AuthenticationController"
        participant AuthService as "AuthenticationService"
        participant JwtService as "JwtService"
        participant UserService as "UserService"
        participant UserRepo as "UserRepo"
        participant CourseController as "CourseController"
        participant CourseService as "CourseService"
        participant CourseRepo as "CourseRepo"
        participant AssignmentController as "AssignmentController"
        participant AssignmentService as "AssignmentService"
        participant AssignmentRepo as "AssignmentRepo"
        participant InstructorController as "InstructorController"
        participant InstructorService as "InstructorService"
        participant AdminController as "AdminController"
        participant AdminService as "AdminService"
        participant SecurityConfig as "SecurityConfig"
        participant JwtFilter as "JwtAuthenticationFilter"
    end

    %% User Authentication Flow
    User->>AuthController: POST /signin (SignInRequest)
    activate AuthController
    AuthController->>AuthService: authenticate(signInRequest)
    activate AuthService
    AuthService->>UserRepo: findByEmail(request.getEmail())
    activate UserRepo
    UserRepo-->>AuthService: User
    deactivate UserRepo
    AuthService->>JwtService: generateToken(user)
    activate JwtService
    JwtService-->>AuthService: JWT Token
    deactivate JwtService
    AuthService-->>AuthController: JwtAuthenticationResponse
    deactivate AuthService
    AuthController-->>User: 200 OK + Token
    deactivate AuthController

    %% Secured Request: Enroll in Course
    User->>CourseController: POST /course/{id}/enroll<br/>Authorization: Bearer <token>
    activate CourseController
    CourseController->>JwtFilter: validate token
    activate JwtFilter
    JwtFilter->>JwtService: extractUserName(token)
    activate JwtService
    JwtService-->>JwtFilter: email
    deactivate JwtService
    JwtFilter->>UserService: getUserByEmail(email)
    activate UserService
    UserService->>UserRepo: findByEmail(email)
    activate UserRepo
    UserRepo-->>UserService: User
    deactivate UserRepo
    UserService-->>JwtFilter: User principal
    deactivate UserService
    JwtFilter-->>CourseController: proceed if STUDENT
    deactivate JwtFilter
    CourseController->>CourseService: enrollInCourse(userId, courseId)
    activate CourseService
    CourseService->>CourseRepo: findById(courseId)
    activate CourseRepo
    CourseRepo-->>CourseService: Course
    deactivate CourseRepo
    CourseService-->>CourseController: "Enrollment successful"
    deactivate CourseService
    CourseController-->>User: 200 OK
    deactivate CourseController

    %% Admin adds Instructor (admin-only)
    User->>AdminController: POST /admin/addInstructor
    activate AdminController
    AdminController->>AdminService: addInstructor(userData)
    activate AdminService
    AdminService->>UserService: createUser(userData)
    activate UserService
    UserService->>UserRepo: save(newUser)
    activate UserRepo
    UserRepo-->>UserService: saved User
    deactivate UserRepo
    UserService-->>AdminService: UserData
    deactivate UserService
    AdminService-->>AdminController: 201 Created
    deactivate AdminService
    AdminController-->>User: 201 Created
    deactivate AdminController
```

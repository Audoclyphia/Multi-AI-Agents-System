<!-- repo=repo://AbanobEssam19/Test_LMS  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    title Main Execution Flow
    %% Main application startup and service initialization sequence
    
    actor Client as "Client"
    participant LmsApplication as "LmsApplication"
    participant SpringApplication as "SpringApplication"
    
    box "Configuration"
        participant SecurityConfig as "SecurityConfig"
        participant JwtAuthenticationFilter as "JwtAuthenticationFilter"
    end
    
    box "Controllers"
        participant AuthenticationController as "AuthenticationController"
        participant CourseController as "CourseController"
        participant AdminController as "AdminController"
    end
    
    box "Services"
        participant AuthenticationService as "AuthenticationService"
        participant JwtService as "JwtService"
        participant UserService as "UserService"
        participant CourseService as "CourseService"
        participant AdminService as "AdminService"
    end
    
    box "Repositories"
        participant UserRepo as "UserRepository"
        participant CourseRepo as "CourseRepository"
        participant AdminRepo as "AdminRepository"
    end
    
    Note over LmsApplication: Application Startup
    LmsApplication->>+SpringApplication: run(LmsApplication.class#59; args)
    
    SpringApplication->>+SecurityConfig: initialize()
    SecurityConfig->>+JwtAuthenticationFilter: configure(HttpSecurity)
    JwtAuthenticationFilter-->>-SecurityConfig: filterChain
    SecurityConfig-->>-SpringApplication: security configured
    SpringApplication-->>-LmsApplication: application started
    
    Note over Client: Authentication Request
    Client->>+AuthenticationController: POST /auth/signin (SignInRequest)
    AuthenticationController->>+AuthenticationService: signin(SignInRequest)
    AuthenticationService->>+UserRepo: findByEmail(email)
    UserRepo-->>-AuthenticationService: User
    AuthenticationService->>+JwtService: generateToken(User)
    JwtService-->>-AuthenticationService: JWT token
    AuthenticationService-->>-AuthenticationController: JwtAuthenticationResponse
    AuthenticationController-->>-Client: JWT token
    
    Note over Client: Course Creation Request
    Client->>+CourseController: POST /course/create (CourseData#59; JWT)
    CourseController->>+JwtService: extractUserName(token)
    JwtService-->>-CourseController: email
    CourseController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: User
    UserService-->>-CourseController: User
    CourseController->>+CourseService: addCourse(CourseData)
    CourseService->>+CourseRepo: save(Course)
    CourseRepo-->>-CourseService: saved Course
    CourseService-->>-CourseController: Course
    CourseController-->>-Client: Course created
    
    Note over Client: Admin Management Request
    Client->>+AdminController: POST /admin/add (Admin#59; JWT)
    AdminController->>+JwtService: extractUserName(token)
    JwtService-->>-AdminController: email
    AdminController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: User
    UserService-->>-AdminController: User
    AdminController->>+AdminService: addAdmin(Admin)
    AdminService->>+AdminRepo: save(Admin)
    AdminRepo-->>-AdminService: saved Admin
    AdminService-->>-AdminController: Admin
    AdminController-->>-Client: Admin created
```

<!-- repo=repo://AbanobEssam19/Test_LMS  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    participant Client as "Client"
    participant SpringBoot as "Spring Boot"
    participant SecurityConfig as "SecurityConfig"
    participant JwtAuthFilter as "JwtAuthenticationFilter"
    participant AuthController as "AuthenticationController"
    participant AuthService as "AuthenticationService"
    participant JwtService as "JwtService"
    participant UserService as "UserService"
    participant UserRepo as "UserRepo"
    
    note over Client,UserRepo: System Initialisation Sequence
    Client->>+SpringBoot: HTTP Request (e.g., POST /signin)
    SpringBoot->>+SecurityConfig: Initialise Security Filter Chain
    SecurityConfig-->>-SpringBoot: Filter Chain Established
    SpringBoot->>+JwtAuthFilter: Request Intercepted
    JwtAuthFilter->>+JwtService: extractUserName(token)
    JwtService-->>-JwtAuthFilter: email
    JwtAuthFilter->>+UserService: loadUserByUsername(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: User entity
    UserService-->>-JwtAuthFilter: UserDetails
    JwtAuthFilter-->>-SpringBoot: Authentication Set in Context
    
    note over SpringBoot,AuthController: Authentication Flow
    SpringBoot->>+AuthController: Route to signin endpoint
    AuthController->>+AuthService: signin(SignInRequest)
    AuthService->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: findByEmail(email)
    UserRepo-->>-UserService: User entity
    UserService-->>-AuthService: User
    AuthService->>+JwtService: generateToken(User)
    JwtService-->>-AuthService: JWT token
    AuthService-->>-AuthController: JwtAuthenticationResponse
    AuthController-->>-SpringBoot: HTTP Response (JWT)
    SpringBoot-->>-Client: HTTP Response (JWT)
```

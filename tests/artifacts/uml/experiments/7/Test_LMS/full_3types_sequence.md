<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Client"
        participant User as "User"
    end
    box "Authentication"
        participant AuthController as "AuthenticationController"
        participant AuthService as "AuthenticationService"
        participant JwtService as "JwtService"
        participant UserRepo as "UserRepo"
    end
    box "Security"
        participant SecurityConfig as "SecurityConfig"
        participant JwtFilter as "JwtAuthenticationFilter"
    end

    %% User sign-up flow
    User->>AuthController: POST /signup
    AuthController->>AuthService: signUp(SignUpRequest)
    activate AuthService
    AuthService->>UserRepo: findByEmail(email)
    activate UserRepo
    UserRepo-->>AuthService: User (or null)
    deactivate UserRepo
    alt User does not exist
        AuthService->>AuthService: create new User
        AuthService->>UserRepo: save(user)
        activate UserRepo
        UserRepo-->>AuthService: saved User
        deactivate UserRepo
        AuthService->>JwtService: generateToken(user)
        activate JwtService
        JwtService-->>AuthService: token
        deactivate JwtService
        AuthService-->>AuthController: JwtAuthenticationResponse
    end
    AuthController-->>User: 200 OK + Token

    %% User login flow
    User->>AuthController: POST /signin
    AuthController->>AuthService: signIn(SignInRequest)
    activate AuthService
    AuthService->>UserRepo: findByEmail(email)
    activate UserRepo
    UserRepo-->>AuthService: User
    deactivate UserRepo
    AuthService->>AuthService: password matches?
    alt Password valid
        AuthService->>JwtService: generateToken(user)
        activate JwtService
        JwtService-->>AuthService: token
        deactivate JwtService
        AuthService-->>AuthController: JwtAuthenticationResponse
        AuthController-->>User: 200 OK + Token
    else Invalid
        AuthService-->>AuthController: error
        AuthController-->>User: 401 Unauthorized
    end
    deactivate AuthService

    %% Protected request with JWT
    User->>JwtFilter: GET /course/all (with Bearer token)
    activate JwtFilter
    JwtFilter->>JwtService: extractUserName(token)
    activate JwtService
    JwtService-->>JwtFilter: email
    deactivate JwtService
    JwtFilter->>UserRepo: findByEmail(email)
    activate UserRepo
    UserRepo-->>JwtFilter: User
    deactivate UserRepo
    JwtFilter->>SecurityConfig: set authentication
    activate SecurityConfig
    SecurityConfig-->>JwtFilter: granted authorities
    deactivate SecurityConfig
    deactivate JwtFilter
    User->>CourseController: authorized request proceeds
```

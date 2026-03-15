<!-- repo=repo://AbanobEssam19/Test_LMS  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "Spring Boot Application"
        participant App as "LmsApplication"
    end
    box "Core Services"
        participant SpringCtx as "Spring Application Context"
        participant Security as "SecurityConfig"
        participant JwtAuth as "JwtAuthenticationFilter"
    end
    box "Business Services"
        participant AuthSvc as "AuthenticationService"
        participant UserSvc as "UserService"
        participant AdminSvc as "AdminService"
        participant CourseSvc as "CourseService"
    end

    title Main Execution Flow

    %% System Initialization Sequence
    App->>SpringCtx: SpringApplication.run(LmsApplication.class, args)
    activate SpringCtx

    %% Context loads configuration
    SpringCtx->>Security: Initialize SecurityConfig
    activate Security
    Security->>JwtAuth: Register JwtAuthenticationFilter
    activate JwtAuth
    deactivate JwtAuth
    deactivate Security

    %% Service layer initialization (dependency injection setup)
    SpringCtx->>AuthSvc: Initialize AuthenticationService
    activate AuthSvc
    SpringCtx->>UserSvc: Initialize UserService
    activate UserSvc
    SpringCtx->>AdminSvc: Initialize AdminService
    activate AdminSvc
    SpringCtx->>CourseSvc: Initialize CourseService
    activate CourseSvc

    %% Admin and default user setup during startup
    AdminSvc->>UserSvc: createDefaultAdmin()
    activate UserSvc
    UserSvc-->>AdminSvc: return Admin user
    deactivate UserSvc
    deactivate AdminSvc

    %% Context initialization complete
    deactivate AuthSvc
    deactivate CourseSvc
    deactivate SpringCtx

    note over App, SpringCtx: Application context loaded#59; server ready to handle requests
```

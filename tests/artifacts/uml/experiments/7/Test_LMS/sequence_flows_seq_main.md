<!-- repo=repo://AbanobEssam19/Test_LMS  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    actor User as "Developer"
    participant Main as "LmsApplication.main()"
    participant SpringBoot as "SpringApplication.run()"
    participant Config as "Configuration Classes"
    participant SecurityConfig as "SecurityConfig"
    participant JwtFilter as "JwtAuthenticationFilter"
    participant ServiceBeans as "Service Beans"
    participant RepoBeans as "Repository Beans"
    participant ControllerBeans as "REST Controllers"

    box "Spring Boot Application"
        participant ControllerBeans
    end

    User->>Main: Starts Application
    Main->>SpringBoot: SpringApplication.run(LmsApplication.class, args)
    activate SpringBoot

    SpringBoot->>Config: Loads @Configuration classes
    activate Config

    SpringBoot->>SecurityConfig: Initialize Security Configuration
    activate SecurityConfig

    SecurityConfig->>JwtFilter: Register JwtAuthenticationFilter
    activate JwtFilter

    SpringBoot->>RepoBeans: Initialize Repository Beans#59; (e.g., UserRepo, CourseRepo)
    activate RepoBeans

    SpringBoot->>ServiceBeans: Initialize Service Beans#59; (e.g., CourseService, AuthService)
    activate ServiceBeans

    SpringBoot->>ControllerBeans: Initialize REST Controllers#59; (e.g., CourseController, AuthController)
    activate ControllerBeans

    deactivate ControllerBeans
    deactivate ServiceBeans
    deactivate RepoBeans
    deactivate JwtFilter
    deactivate SecurityConfig
    deactivate Config
    deactivate SpringBoot

    note over Main,ControllerBeans: Spring Boot application context#59; fully initialized and ready#59; to handle HTTP requests
```

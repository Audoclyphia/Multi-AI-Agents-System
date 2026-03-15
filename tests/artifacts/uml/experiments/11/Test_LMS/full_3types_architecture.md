<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
architecture-beta
    group user_tier[User Tier]
        service client(internet)[Browser]
    end

    group entry_tier[Entry Point Tier]
        service api_gateway(server)[API Gateway]
    end

    group business_tier[Business Logic Tier]
        service auth_service(server)[Auth Service]
        service course_service(server)[Course Service]
        service assignment_service(server)[Assignment Service]
        service quiz_service(server)[Quiz Service]
        service lesson_service(server)[Lesson Service]
        service user_service(server)[User Service]
        service notification_service(server)[Notification Service]
        service file_service(server)[File Service]
        service admin_service(server)[Admin Service]
        service instructor_service(server)[Instructor Service]
        service student_service(server)[Student Service]
        service question_service(server)[Question Service]
    end

    group data_tier[Data Tier]
        service database(database)[Database]
    end

    %% User to entry point
    client:B --> T:api_gateway

    %% API Gateway to business services
    api_gateway:B --> T:auth_service
    api_gateway:B --> T:course_service
    api_gateway:B --> T:assignment_service
    api_gateway:B --> T:quiz_service
    api_gateway:B --> T:lesson_service
    api_gateway:B --> T:user_service
    api_gateway:B --> T:notification_service
    api_gateway:B --> T:file_service
    api_gateway:B --> T:admin_service
    api_gateway:B --> T:instructor_service
    api_gateway:B --> T:student_service
    api_gateway:B --> T:question_service

    %% Business services to database
    auth_service:B --> T:database
    course_service:B --> T:database
    assignment_service:B --> T:database
    quiz_service:B --> T:database
    lesson_service:B --> T:database
    user_service:B --> T:database
    notification_service:B --> T:database
    file_service:B --> T:database
    admin_service:B --> T:database
    instructor_service:B --> T:database
    student_service:B --> T:database
    question_service:B --> T:database

    %% Lateral connections between business services
    course_service:R --> L:lesson_service
    course_service:R --> L:file_service
    assignment_service:R --> L:quiz_service
    quiz_service:R --> L:question_service
    auth_service:R --> L:user_service
```

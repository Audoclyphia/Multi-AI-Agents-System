<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
architecture-beta
    group client_tier[Client Tier]
        service web_client(internet)[Web Browser / Mobile]
    end

    group api_tier[API Tier]
        service api_gateway(server)[API Gateway]
    end

    group service_tier[Service Tier]
        service auth_service(server)[Auth Service]
        service admin_service(server)[Admin Service]
        service instructor_service(server)[Instructor Service]
        service student_service(server)[Student Service]
        service course_service(server)[Course Service]
        service assignment_service(server)[Assignment Service]
        service quiz_service(server)[Quiz Service]
        service lesson_service(server)[Lesson Service]
        service notification_service(server)[Notification Service]
        service file_service(server)[File Service]
        service question_service(server)[Question Service]
        service user_service(server)[User Service]
    end

    group data_tier[Data Tier]
        service relational_db(database)[PostgreSQL Database]
    end

    %% Client to API Gateway
    web_client:B --> T:api_gateway

    %% API Gateway to Services (primary authentication flow)
    api_gateway:B --> T:auth_service
    
    %% API Gateway to other services (routing after auth)
    api_gateway:R --> L:admin_service
    api_gateway:R --> L:instructor_service
    api_gateway:R --> L:student_service
    api_gateway:R --> L:course_service
    api_gateway:R --> L:assignment_service
    api_gateway:R --> L:quiz_service
    api_gateway:R --> L:lesson_service
    api_gateway:R --> L:notification_service
    api_gateway:R --> L:file_service
    api_gateway:R --> L:question_service
    api_gateway:R --> L:user_service

    %% Service-to-service dependencies (key relationships)
    course_service:R --> L:lesson_service
    course_service:R --> L:assignment_service
    course_service:R --> L:quiz_service
    quiz_service:R --> L:question_service
    assignment_service:R --> L:file_service

    %% Services to Data Tier
    auth_service:B --> T:relational_db
    admin_service:B --> T:relational_db
    instructor_service:B --> T:relational_db
    student_service:B --> T:relational_db
    course_service:B --> T:relational_db
    assignment_service:B --> T:relational_db
    quiz_service:B --> T:relational_db
    lesson_service:B --> T:relational_db
    notification_service:B --> T:relational_db
    file_service:B --> T:relational_db
    question_service:B --> T:relational_db
    user_service:B --> T:relational_db
```

<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
architecture-beta
    %% LMS Architecture - 3-Tier View
    group user_tier[User Tier]
    service student_actor(internet)[Student Browser] in user_tier
    service instructor_actor(internet)[Instructor Browser] in user_tier
    service admin_actor(internet)[Admin Browser] in user_tier

    group api_tier[API Gateway Tier]
    service auth_controller(server)[Authentication Controller] in api_tier
    service security_config(server)[Security Config JWT Filter] in api_tier

    group service_tier[Business Logic Tier]
    service course_service(server)[Course Service] in service_tier
    service assignment_service(server)[Assignment Service] in service_tier
    service quiz_service(server)[Quiz Service] in service_tier
    service lesson_service(server)[Lesson Service] in service_tier
    service user_service(server)[User Admin Service] in service_tier
    service notification_service(server)[Notification Service] in service_tier

    group data_tier[Data Tier]
    service postgres_db(database)[PostgreSQL Database] in data_tier
    service file_storage(disk)[File Storage] in data_tier

    %% User Tier -> API Tier
    student_actor:B --> T:auth_controller
    instructor_actor:B --> T:auth_controller
    admin_actor:B --> T:auth_controller

    %% API Tier -> Service Tier (Authentication flow)
    auth_controller:B --> T:security_config

    %% Security Config protects service endpoints
    security_config:B --> T:course_service
    security_config:B --> T:assignment_service
    security_config:B --> T:quiz_service
    security_config:B --> T:lesson_service
    security_config:B --> T:user_service
    security_config:B --> T:notification_service

    %% Service Tier -> Data Tier
    course_service:B --> T:postgres_db
    course_service:B --> T:file_storage
    assignment_service:B --> T:postgres_db
    assignment_service:B --> T:file_storage
    quiz_service:B --> T:postgres_db
    lesson_service:B --> T:postgres_db
    user_service:B --> T:postgres_db
    notification_service:B --> T:postgres_db

    %% Intra-tier peer connections for layout
    student_actor:R -- L:instructor_actor
    instructor_actor:R -- L:admin_actor
    course_service:R -- L:assignment_service
    assignment_service:R -- L:quiz_service
    quiz_service:R -- L:lesson_service
    lesson_service:R -- L:user_service
    user_service:R -- L:notification_service
```

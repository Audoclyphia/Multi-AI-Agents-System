<!-- Evaluation run: 20260312_190310 -->

architecture-beta
    %% Test_LMS - Full Architecture Diagram
    group user_tier[User Tier]
    service student_user(internet)[Student User] in user_tier
    service instructor_user(internet)[Instructor User] in user_tier
    service admin_user(internet)[Admin User] in user_tier

    group app_tier[Application Tier]
    service api_gateway(server)[API Gateway] in app_tier
    service security_config(server)[Security Config] in app_tier
    service jwt_filter(server)[JWT Filter] in app_tier

    service auth_service(server)[Auth Service] in app_tier
    service course_service(server)[Course Service] in app_tier
    service assignment_service(server)[Assignment Service] in app_tier
    service quiz_service(server)[Quiz Service] in app_tier
    service lesson_service(server)[Lesson Service] in app_tier
    service user_service(server)[User Service] in app_tier
    service notification_service(server)[Notification Service] in app_tier
    service file_service(server)[File Service] in app_tier

    group data_tier[Data Tier]
    service relational_db(database)[Database] in data_tier
    service email_service(cloud)[Email Service] in data_tier

    %% User to Application Tier flows
    student_user:B --> T:api_gateway
    instructor_user:B --> T:api_gateway
    admin_user:B --> T:api_gateway

    %% Security flow within app tier
    api_gateway:R --> L:jwt_filter
    jwt_filter:R --> L:security_config

    %% Service to gateway flow
    security_config:B --> T:auth_service
    security_config:B --> T:course_service
    security_config:B --> T:assignment_service
    security_config:B --> T:quiz_service
    security_config:B --> T:lesson_service
    security_config:B --> T:user_service
    security_config:B --> T:notification_service
    security_config:B --> T:file_service

    %% Peer service connections within app tier
    auth_service:R --> L:course_service
    course_service:R --> L:assignment_service
    assignment_service:R --> L:quiz_service
    quiz_service:R --> L:lesson_service
    lesson_service:R --> L:user_service
    user_service:R --> L:notification_service
    notification_service:R --> L:file_service

    %% Business Logic to Data Tier flows
    auth_service:B --> T:relational_db
    course_service:B --> T:relational_db
    course_service:B --> T:email_service
    assignment_service:B --> T:relational_db
    quiz_service:B --> T:relational_db
    lesson_service:B --> T:relational_db
    user_service:B --> T:relational_db
    notification_service:B --> T:relational_db
    file_service:B --> T:relational_db

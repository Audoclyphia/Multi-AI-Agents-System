<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
architecture-beta
    group user_tier[User Tier]
    service student_client(internet)[Student Client] in user_tier
    service instructor_client(internet)[Instructor Client] in user_tier
    service admin_client(internet)[Admin Client] in user_tier

    group api_tier[API Gateway Tier]
    service security_config(server)[Security Config] in api_tier

    group service_tier[Service Tier]
    service auth_service(server)[Authentication Service] in service_tier
    service course_service(server)[Course Service] in service_tier
    service assignment_service(server)[Assignment Service] in service_tier
    service quiz_service(server)[Quiz Service] in service_tier
    service lesson_service(server)[Lesson Service] in service_tier
    service user_service(server)[User Service] in service_tier

    group data_tier[Data Tier]
    service database(database)[Database] in data_tier

    student_client:B --> T:security_config
    instructor_client:B --> T:security_config
    admin_client:B --> T:security_config

    security_config:B --> T:auth_service
    security_config:B --> T:course_service
    security_config:B --> T:assignment_service
    security_config:B --> T:quiz_service
    security_config:B --> T:lesson_service
    security_config:B --> T:user_service

    auth_service:B --> T:database
    course_service:B --> T:database
    assignment_service:B --> T:database
    quiz_service:B --> T:database
    lesson_service:B --> T:database
    user_service:B --> T:database
```

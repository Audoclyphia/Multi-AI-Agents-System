<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
architecture-beta
    %% Test_LMS Architecture
    group user_tier[User Tier]
    service student(internet)[Student Client] in user_tier
    service instructor(internet)[Instructor Client] in user_tier
    service admin(internet)[Admin Client] in user_tier

    group api_tier[API Gateway Tier]
    service auth_controller(server)[Auth Controller] in api_tier
    service course_controller(server)[Course Controller] in api_tier
    service assignment_controller(server)[Assignment Controller] in api_tier
    service quiz_controller(server)[Quiz Controller] in api_tier
    service lesson_controller(server)[Lesson Controller] in api_tier
    service student_controller(server)[Student Controller] in api_tier
    service instructor_controller(server)[Instructor Controller] in api_tier
    service admin_controller(server)[Admin Controller] in api_tier
    service notification_controller(server)[Notification Controller] in api_tier

    group service_tier[Business Logic Tier]
    service auth_service(server)[Authentication Service] in service_tier
    service course_service(server)[Course Service] in service_tier
    service assignment_service(server)[Assignment Service] in service_tier
    service quiz_service(server)[Quiz Service] in service_tier
    service lesson_service(server)[Lesson Service] in service_tier
    service user_service(server)[User Service] in service_tier
    service notification_service(server)[Notification Service] in service_tier
    service file_service(server)[File Service] in service_tier
    service student_service(server)[Student Service] in service_tier
    service instructor_service(server)[Instructor Service] in service_tier
    service admin_service(server)[Admin Service] in service_tier

    group data_tier[Data Tier]
    service database(database)[PostgreSQL Database] in data_tier
    service security_config(server)[Security Config JWT] in data_tier

    %% Lateral constraints within tiers
    student:R -- L:instructor
    instructor:R -- L:admin

    auth_controller:R -- L:course_controller
    course_controller:R -- L:assignment_controller
    assignment_controller:R -- L:quiz_controller
    quiz_controller:R -- L:lesson_controller
    lesson_controller:R -- L:student_controller
    student_controller:R -- L:instructor_controller
    instructor_controller:R -- L:admin_controller
    admin_controller:R -- L:notification_controller

    auth_service:R -- L:course_service
    course_service:R -- L:assignment_service
    assignment_service:R -- L:quiz_service
    quiz_service:R -- L:lesson_service
    lesson_service:R -- L:user_service
    user_service:R -- L:notification_service
    notification_service:R -- L:file_service
    file_service:R -- L:student_service
    student_service:R -- L:instructor_service
    instructor_service:R -- L:admin_service

    %% Inter-tier connections: User -> API
    student:B --> T:auth_controller
    student:B --> T:course_controller
    student:B --> T:assignment_controller
    student:B --> T:quiz_controller
    student:B --> T:lesson_controller
    student:B --> T:student_controller
    student:B --> T:notification_controller

    instructor:B --> T:auth_controller
    instructor:B --> T:course_controller
    instructor:B --> T:assignment_controller
    instructor:B --> T:quiz_controller
    instructor:B --> T:lesson_controller
    instructor:B --> T:instructor_controller
    instructor:B --> T:notification_controller

    admin:B --> T:auth_controller
    admin:B --> T:course_controller
    admin:B --> T:assignment_controller
    admin:B --> T:quiz_controller
    admin:B --> T:lesson_controller
    admin:B --> T:admin_controller
    admin:B --> T:notification_controller

    %% API -> Business Logic
    auth_controller:B --> T:auth_service
    course_controller:B --> T:course_service
    assignment_controller:B --> T:assignment_service
    quiz_controller:B --> T:quiz_service
    lesson_controller:B --> T:lesson_service
    student_controller:B --> T:student_service
    instructor_controller:B --> T:instructor_service
    admin_controller:B --> T:admin_service
    notification_controller:B --> T:notification_service

    %% Business Logic -> Data / Security
    auth_service:B --> T:database
    auth_service:B --> T:security_config
    course_service:B --> T:database
    assignment_service:B --> T:database
    quiz_service:B --> T:database
    lesson_service:B --> T:database
    user_service:B --> T:database
    notification_service:B --> T:database
    file_service:B --> T:database
    student_service:B --> T:database
    instructor_service:B --> T:database
    admin_service:B --> T:database
```

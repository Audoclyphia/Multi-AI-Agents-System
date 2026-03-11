<!-- repo=repo://AbanobEssam19/Test_LMS  variation=arch_layered -->

```mermaid
architecture-beta
    title System-Level Architecture
    %% 3-Tier layout: User -> Controllers -> Business Logic -> Data
    %% All elements grounded in provided context

    group user_tier[User Tier]
        service student(internet)[Student]
        service instructor(internet)[Instructor]
        service admin(internet)[Administrator]
    end

    group controller_tier[Controller Tier]
        service auth_controller(server)[Auth Controller]
        service course_controller(server)[Course Controller]
        service assignment_controller(server)[Assignment Controller]
        service quiz_controller(server)[Quiz Controller]
        service lesson_controller(server)[Lesson Controller]
        service student_controller(server)[Student Controller]
        service instructor_controller(server)[Instructor Controller]
        service admin_controller(server)[Admin Controller]
        service notification_controller(server)[Notification Controller]
    end

    group business_tier[Business Logic Tier]
        service auth_service(server)[Authentication Service]
        service course_service(server)[Course Service]
        service assignment_service(server)[Assignment Service]
        service quiz_service(server)[Quiz Service]
        service lesson_service(server)[Lesson Service]
        service student_service(server)[Student Service]
        service instructor_service(server)[Instructor Service]
        service admin_service(server)[Admin Service]
        service notification_service(server)[Notification Service]
        service user_service(server)[User Service]
        service jwt_service(server)[JWT Service]
        service file_service(server)[File Service]
        service question_service(server)[Question Service]
    end

    group data_tier[Data Tier]
        service database(database)[Database]
        %% Repository layer is implied
    end

    %% User Tier -> Controller Tier connections
    student:B --> T:auth_controller
    student:B --> T:course_controller
    student:B --> T:assignment_controller
    student:B --> T:quiz_controller
    student:B --> T:lesson_controller
    instructor:B --> T:course_controller
    instructor:B --> T:assignment_controller
    instructor:B --> T:quiz_controller
    instructor:B --> T:lesson_controller
    admin:B --> T:admin_controller
    admin:B --> T:instructor_controller
    admin:B --> T:student_controller

    %% Security flow (config package)
    service security_config(server)[Security Config]
    service jwt_filter(server)[JWT Filter]
    auth_controller:R --> L:security_config
    security_config:R --> L:jwt_filter

    %% Controller Tier -> Business Logic Tier connections
    auth_controller:B --> T:auth_service
    course_controller:B --> T:course_service
    assignment_controller:B --> T:assignment_service
    quiz_controller:B --> T:quiz_service
    lesson_controller:B --> T:lesson_service
    student_controller:B --> T:student_service
    instructor_controller:B --> T:instructor_service
    admin_controller:B --> T:admin_service
    notification_controller:B --> T:notification_service

    %% Business Logic Tier peer connections
    auth_service:R --> L:jwt_service
    jwt_service:R --> L:user_service
    course_service:R --> L:file_service
    file_service:R --> L:question_service
    quiz_service:R --> L:question_service
    lesson_service:R --> L:student_service
    student_service:R --> L:instructor_service
    instructor_service:R --> L:admin_service
    admin_service:R --> L:notification_service

    %% Business Logic -> Data Tier connections
    auth_service:B --> T:database
    course_service:B --> T:database
    assignment_service:B --> T:database
    quiz_service:B --> T:database
    lesson_service:B --> T:database
    student_service:B --> T:database
    instructor_service:B --> T:database
    admin_service:B --> T:database
    notification_service:B --> T:database
    user_service:B --> T:database
    file_service:B --> T:database
    question_service:B --> T:database
```

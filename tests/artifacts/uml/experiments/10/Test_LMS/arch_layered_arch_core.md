<!-- repo=repo://AbanobEssam19/Test_LMS  variation=arch_layered -->

```mermaid
architecture-beta
    title Core Module Architecture

    group user_tier[User Tier]
        service student(internet)[Student]
        service instructor(internet)[Instructor]
        service admin(internet)[Admin]
    end

    group api_tier[API Tier]
        service authentication_controller(server)[Authentication Controller]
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
        service authentication_service(server)[Authentication Service]
        service course_service(server)[Course Service]
        service assignment_service(server)[Assignment Service]
        service quiz_service(server)[Quiz Service]
        service lesson_service(server)[Lesson Service]
        service notification_service(server)[Notification Service]
        service student_service(server)[Student Service]
        service instructor_service(server)[Instructor Service]
        service admin_service(server)[Admin Service]
        service user_service(server)[User Service]
        service file_service(server)[File Service]
        service question_service(server)[Question Service]
        service jwt_service(server)[JWT Service]
    end

    group data_tier[Data Tier]
        service user_repo(database)[User Repository]
        service course_repo(database)[Course Repository]
        service assignment_repo(database)[Assignment Repository]
        service quiz_repo(database)[Quiz Repository]
        service lesson_repo(database)[Lesson Repository]
        service student_repo(database)[Student Repository]
        service instructor_repo(database)[Instructor Repository]
        service admin_repo(database)[Admin Repository]
        service notification_repo(database)[Notification Repository]
        service file_repo(database)[File Repository]
        service question_repo(database)[Question Repository]
        service assignment_submission_repo(database)[Assignment Submission Repository]
        service quiz_submission_repo(database)[Quiz Submission Repository]
    end

    %% User -> API connections
    student:B --> T:authentication_controller
    student:B --> T:course_controller
    student:B --> T:assignment_controller
    student:B --> T:quiz_controller
    student:B --> T:lesson_controller
    student:B --> T:student_controller
    student:B --> T:notification_controller
    
    instructor:B --> T:authentication_controller
    instructor:B --> T:course_controller
    instructor:B --> T:assignment_controller
    instructor:B --> T:quiz_controller
    instructor:B --> T:lesson_controller
    instructor:B --> T:instructor_controller
    instructor:B --> T:notification_controller
    
    admin:B --> T:authentication_controller
    admin:B --> T:course_controller
    admin:B --> T:admin_controller
    admin:B --> T:notification_controller

    %% API -> Business Logic connections
    authentication_controller:B --> T:authentication_service
    course_controller:B --> T:course_service
    assignment_controller:B --> T:assignment_service
    quiz_controller:B --> T:quiz_service
    lesson_controller:B --> T:lesson_service
    notification_controller:B --> T:notification_service
    student_controller:B --> T:student_service
    instructor_controller:B --> T:instructor_service
    admin_controller:B --> T:admin_service

    %% Business Logic -> Data connections
    authentication_service:B --> T:user_repo
    course_service:B --> T:course_repo
    assignment_service:B --> T:assignment_repo
    quiz_service:B --> T:quiz_repo
    lesson_service:B --> T:lesson_repo
    notification_service:B --> T:notification_repo
    student_service:B --> T:student_repo
    instructor_service:B --> T:instructor_repo
    admin_service:B --> T:admin_repo
    file_service:B --> T:file_repo
    question_service:B --> T:question_repo
    assignment_service:B --> T:assignment_submission_repo
    quiz_service:B --> T:quiz_submission_repo

    %% Intra-tier peer connections (Business Logic)
    authentication_service:R --> L:jwt_service
    jwt_service:R --> L:user_service
    user_service:R --> L:course_service
    course_service:R --> L:assignment_service
    assignment_service:R --> L:quiz_service
    quiz_service:R --> L:question_service
    question_service:R --> L:lesson_service
    lesson_service:R --> L:notification_service
    notification_service:R --> L:student_service
    student_service:R --> L:instructor_service
    instructor_service:R --> L:admin_service
    admin_service:R --> L:file_service

    %% Security layer integration
    service security_config(server)[Security Config]
    group security_tier[Security Tier]
        security_config in security_tier
    end
    security_config:B --> T:authentication_service
    security_config:B --> T:jwt_service
```

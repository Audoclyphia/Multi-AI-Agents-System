<!-- repo=repo://AbanobEssam19/Test_LMS  variation=arch_layered -->

```mermaid
architecture-beta
    title Test LMS - System Architecture
    %% 3-Tier layout: User -> Application -> Data
    group user_tier[User Tier]
        service student(internet)[Student]
        service instructor(internet)[Instructor]
        service admin(internet)[Administrator]
    end

    group app_tier[Application Tier]
        service auth_service(server)[Authentication]
        service course_service(server)[Course Mgmt]
        service assignment_service(server)[Assignment Mgmt]
        service quiz_service(server)[Quiz Mgmt]
        service lesson_service(server)[Lesson Mgmt]
        service user_service(server)[User Mgmt]
        service notification_service(server)[Notification]
        service file_service(server)[File Service]
    end

    group data_tier[Data Tier]
        service database(database)[Database]
        service email_service(cloud)[Email Service]
    end

    %% User to Application Tier connections
    student:B --> T:auth_service
    instructor:B --> T:auth_service
    admin:B --> T:auth_service

    %% Application Tier internal peer connections (R->L)
    auth_service:R --> L:user_service
    user_service:R --> L:course_service
    course_service:R --> L:assignment_service
    assignment_service:R --> L:quiz_service
    quiz_service:R --> L:lesson_service
    lesson_service:R --> L:notification_service
    notification_service:R --> L:file_service

    %% Application Tier to Data Tier connections
    auth_service:B --> T:database
    user_service:B --> T:database
    course_service:B --> T:database
    assignment_service:B --> T:database
    quiz_service:B --> T:database
    lesson_service:B --> T:database
    notification_service:B --> T:database
    file_service:B --> T:database
    course_service:B --> T:email_service
```

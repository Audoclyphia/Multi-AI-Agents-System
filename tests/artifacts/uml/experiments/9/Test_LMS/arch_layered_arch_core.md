<!-- repo=repo://AbanobEssam19/Test_LMS  variation=arch_layered -->

```mermaid
architecture-beta
    title Core Module Architecture
    %% LMS Core Processing and Business-Logic Modules
    %% Organised into a 3-tier structure: API Gateway, Business Services, Data Access.

    group api_tier[API Gateway Tier]
        service auth_controller(server)[Auth Controller]
        service course_controller(server)[Course Controller]
        service assignment_controller(server)[Assignment Controller]
        service quiz_controller(server)[Quiz Controller]
        service user_controller(server)[User Controllers]
    end

    group business_tier[Business Logic Tier]
        service auth_service(server)[Auth Service]
        service course_service(server)[Course Service]
        service assignment_service(server)[Assignment Service]
        service quiz_service(server)[Quiz Service]
        service notification_service(server)[Notification Service]
        service file_service(server)[File Service]
    end

    group data_tier[Data Access Tier]
        service user_repos(database)[User Repositories]
        service course_repos(database)[Course Repositories]
        service assignment_repos(database)[Assignment Repositories]
        service quiz_repos(database)[Quiz Repositories]
        service file_repo(database)[File Repository]
    end

    %% API to Business Logic Connections
    auth_controller:B --> T:auth_service
    course_controller:B --> T:course_service
    assignment_controller:B --> T:assignment_service
    quiz_controller:B --> T:quiz_service
    user_controller:B --> T:auth_service

    %% Business Logic to Data Access Connections
    auth_service:B --> T:user_repos
    course_service:B --> T:course_repos
    assignment_service:B --> T:assignment_repos
    quiz_service:B --> T:quiz_repos
    file_service:B --> T:file_repo

    %% Intra-Tier Business Logic Connections (Lateral dependencies)
    course_service:R --> L:notification_service
    assignment_service:R --> L:notification_service
    assignment_service:R --> L:file_service
    course_service:R --> L:file_service
```

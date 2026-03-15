<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
architecture-beta
    %% LMS Architecture
    group client_tier[Client Tier]
    service user(internet)[Browser Mobile] in client_tier

    group api_tier[API Gateway Tier]
    service api(server)[REST Controllers] in api_tier

    group service_tier[Business Logic Tier]
    service auth(server)[Authentication] in service_tier
    service course(server)[Course Management] in service_tier
    service assignment(server)[Assignment Management] in service_tier
    service quiz(server)[Quiz Management] in service_tier
    service lesson(server)[Lesson Management] in service_tier
    service user_mgmt(server)[User Management] in service_tier
    service notification(server)[Notification Service] in service_tier
    service file(server)[File Service] in service_tier

    group data_tier[Data Tier]
    service db(database)[PostgreSQL Database] in data_tier

    %% Inter-tier connections (vertical)
    user:B --> T:api
    api:B --> T:auth
    api:B --> T:course
    api:B --> T:assignment
    api:B --> T:quiz
    api:B --> T:lesson
    api:B --> T:user_mgmt
    api:B --> T:notification
    api:B --> T:file

    %% Service to Data Tier connections
    auth:B --> T:db
    course:B --> T:db
    assignment:B --> T:db
    quiz:B --> T:db
    lesson:B --> T:db
    user_mgmt:B --> T:db
    notification:B --> T:db
    file:B --> T:db

    %% Intra-tier peer dependencies (horizontal)
    course:R --> L:assignment
    course:R --> L:quiz
    course:R --> L:lesson
    course:R --> L:file
    assignment:R --> L:notification
    quiz:R --> L:notification
```

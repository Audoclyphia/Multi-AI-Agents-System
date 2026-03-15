<!-- repo=repo://AbanobEssam19/Test_LMS  variation=arch_layered -->

```mermaid
C4Container
    title Container Diagram for Learning Management System
    Person(student, "Student", "Interacts with courses, submits assignments, takes quizzes")
    Person(instructor, "Instructor", "Creates and manages course content, grades assignments")
    Person(admin, "Administrator", "Manages users, assigns roles, oversees system")

    System_Ext(email_service, "Email Service", "External service for sending emails")
    System_Ext(jwt_service, "JWT Service", "External service for token validation (if applicable)")

    System_Boundary(lms_boundary, "LMS Application") {
        Container(api_gateway, "API Gateway", "Spring Boot", "Handles all incoming HTTP requests and routes them")
        Container(course_mgmt, "Course Management", "Spring Boot", "Manages course creation, updates, and enrollment")
        Container(user_mgmt, "User Management", "Spring Boot", "Handles student, instructor, and admin operations")
        Container(assignment_mgmt, "Assignment Management", "Spring Boot", "Manages assignment lifecycle and submissions")
        Container(quiz_mgmt, "Quiz Management", "Spring Boot", "Handles quiz creation, submission, and grading")
        Container(lesson_mgmt, "Lesson Management", "Spring Boot", "Manages lesson content and attendance tracking")
        Container(notification_svc, "Notification Service", "Spring Boot", "Generates and sends user notifications")
        Container(security_cfg, "Security Configuration", "Spring Security", "Implements authentication and authorization via JWT")
        ContainerDb(database, "Database", "PostgreSQL", "Stores users, courses, submissions, and content")

        Container(auth_service, "Authentication Service", "Spring Boot", "Handles user sign-up and login")
        Container(file_storage, "File Storage", "Spring Boot", "Manages upload and retrieval of course files")
    }

    Rel(student, api_gateway, "Uses", "HTTPS")
    Rel(instructor, api_gateway, "Uses", "HTTPS")
    Rel(admin, api_gateway, "Uses", "HTTPS")

    Rel(api_gateway, auth_service, "Authenticates users", "REST")
    Rel(api_gateway, course_mgmt, "Manages courses", "REST")
    Rel(api_gateway, user_mgmt, "Manages users", "REST")
    Rel(api_gateway, assignment_mgmt, "Handles assignments", "REST")
    Rel(api_gateway, quiz_mgmt, "Handles quizzes", "REST")
    Rel(api_gateway, lesson_mgmt, "Manages lessons", "REST")
    Rel(api_gateway, notification_svc, "Sends notifications", "REST")
    Rel(api_gateway, file_storage, "Uploads/downloads files", "REST")

    Rel(auth_service, security_cfg, "Delegates authentication", "Filter Chain")
    Rel(security_cfg, database, "Reads user credentials", "JPA")
    Rel(security_cfg, jwt_service, "Validates tokens", "REST")

    Rel(course_mgmt, database, "Reads/Writes course data", "JPA")
    Rel(user_mgmt, database, "Reads/Writes user data", "JPA")
    Rel(assignment_mgmt, database, "Stores submissions", "JPA")
    Rel(quiz_mgmt, database, "Stores quiz attempts", "JPA")
    Rel(lesson_mgmt, database, "Stores lesson content", "JPA")
    Rel(notification_svc, database, "Stores notifications", "JPA")
    Rel(file_storage, database, "Stores file metadata", "JPA")

    Rel(notification_svc, email_service, "Sends email alerts", "SMTP")
```

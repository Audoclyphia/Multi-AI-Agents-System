<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
C4Container
    title LMS Architecture Diagram
    Person(student, "Student", "Learner in the system")
    Person(instructor, "Instructor", "Teaches courses")
    Person(admin, "Admin", "Manages users and roles")

    System_Boundary(lms, "LMS System") {
        Container(api_gateway, "API Gateway", "Spring Boot", "Routes requests to services")

        System_Boundary(services, "Core Services") {
            Container(course_service, "Course Service", "Java", "Manages course creation, enrollment")
            Container(lesson_service, "Lesson Service", "Java", "Handles lessons, attendance")
            Container(assignment_service, "Assignment Service", "Java", "Manages assignments and submissions")
            Container(quiz_service, "Quiz Service", "Java", "Handles quizzes, questions, grading")
            Container(user_service, "User Service", "Java", "Manages student, instructor, admin data")
            Container(auth_service, "Auth Service", "Java", "Handles signup, signin, JWT")
            Container(notification_service, "Notification Service", "Java", "Sends and manages notifications")
        }

        Container(security_config, "Security Config", "Spring Security", "JWT filter, auth rules")
        ContainerDb(database, "Database", "PostgreSQL", "Stores all application data")
    }

    Rel_R(student, api_gateway, "Sends requests via", "HTTPS")
    Rel_R(instructor, api_gateway, "Sends requests via", "HTTPS")
    Rel_L(admin, api_gateway, "Sends requests via", "HTTPS")

    Rel_D(api_gateway, course_service, "Delegates course logic", "REST")
    Rel_D(api_gateway, lesson_service, "Delegates lesson logic", "REST")
    Rel_D(api_gateway, assignment_service, "Delegates assignment logic", "REST")
    Rel_D(api_gateway, quiz_service, "Delegates quiz logic", "REST")
    Rel_D(api_gateway, user_service, "Delegates user operations", "REST")
    Rel_D(api_gateway, auth_service, "Delegates authentication", "REST")
    Rel_D(api_gateway, notification_service, "Delegates notifications", "REST")

    Rel_U(security_config, api_gateway, "Secures endpoints using", "JWT Filter")
    Rel_D(auth_service, security_config, "Uses for token generation", "JWT Service")

    Rel_D(course_service, database, "Reads/Writes", "JPA")
    Rel_D(lesson_service, database, "Reads/Writes", "JPA")
    Rel_D(assignment_service, database, "Reads/Writes", "JPA")
    Rel_D(quiz_service, database, "Reads/Writes", "JPA")
    Rel_D(user_service, database, "Reads/Writes", "JPA")
    Rel_D(notification_service, database, "Reads/Writes", "JPA")
    Rel_D(auth_service, database, "Validates credentials", "JPA")
```

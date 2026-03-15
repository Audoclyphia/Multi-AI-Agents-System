<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
C4Container
    title LMS Architecture Diagram
    Person(student, "Student", "End user who enrolls in courses, submits assignments, and takes quizzes")
    Person(instructor, "Instructor", "End user who creates course content, manages lessons, and grades submissions")
    Person(admin, "Admin", "End user who manages users, roles, and system settings")

    System_Boundary(lms, "LMS System") {
        Container(api_gateway, "API Gateway", "Spring Boot", "Routes incoming HTTP requests to appropriate controllers")
        Container(auth_service, "Authentication Service", "Java, Spring Security", "Handles sign-up, sign-in, JWT generation")
        Container(course_service, "Course Service", "Java", "Manages course creation, enrollment, and updates")
        Container(lesson_service, "Lesson Service", "Java", "Handles lesson scheduling, attendance, OTP verification")
        Container(assignment_service, "Assignment Service", "Java", "Manages assignment lifecycle and submissions")
        Container(quiz_service, "Quiz Service", "Java", "Manages quiz creation, submission, and grading")
        Container(notification_service, "Notification Service", "Java", "Sends and stores user notifications")
        Container(file_service, "File Service", "Java", "Handles file uploads and metadata storage")
        ContainerDb(database, "Database", "PostgreSQL", "Stores all application data")
    }

    Rel_R(student, api_gateway, "Sends HTTP requests", "HTTPS")
    Rel_R(instructor, api_gateway, "Sends HTTP requests", "HTTPS")
    Rel_R(admin, api_gateway, "Sends HTTP requests", "HTTPS")

    Rel_L(api_gateway, auth_service, "Delegates auth requests", "Spring MVC")
    Rel_D(api_gateway, course_service, "Delegates course requests", "Spring MVC")
    Rel_D(api_gateway, lesson_service, "Delegates lesson requests", "Spring MVC")
    Rel_R(api_gateway, assignment_service, "Delegates assignment requests", "Spring MVC")
    Rel_L(api_gateway, quiz_service, "Delegates quiz requests", "Spring MVC")
    Rel_R(api_gateway, notification_service, "Delegates notification requests", "Spring MVC")
    Rel_D(api_gateway, file_service, "Delegates file upload requests", "Spring MVC")

    Rel_D(auth_service, database, "Reads/writes user data", "JPA")
    Rel_D(course_service, database, "Reads/writes course data", "JPA")
    Rel_D(lesson_service, database, "Reads/writes lesson data", "JPA")
    Rel_D(assignment_service, database, "Reads/writes assignments and submissions", "JPA")
    Rel_D(quiz_service, database, "Reads/writes quizzes and responses", "JPA")
    Rel_D(notification_service, database, "Reads/writes notifications", "JPA")
    Rel_D(file_service, database, "Stores file metadata", "JPA")
```

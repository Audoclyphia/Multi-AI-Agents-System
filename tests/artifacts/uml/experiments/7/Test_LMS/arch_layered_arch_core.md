<!-- repo=repo://AbanobEssam19/Test_LMS  variation=arch_layered -->

```mermaid
C4Container
    title Core Module Architecture
    Person(student, "Student", "End user who enrolls in courses and submits assignments/quizzes")
    Person(instructor, "Instructor", "End user who creates content and grades submissions")
    Person(admin, "Admin", "End user who manages users and roles")

    System_Boundary(lms_system, "LMS System") {
        Container(api_gateway, "API Gateway", "Spring MVC", "Handles all incoming HTTP requests")
        Container(auth_service, "Authentication Service", "Java, Spring Security", "Manages user signup, signin, and JWT generation")
        Container(course_service, "Course Service", "Java", "Manages course creation, enrollment, and file uploads")
        Container(assignment_service, "Assignment Service", "Java", "Handles assignment lifecycle and submissions")
        Container(quiz_service, "Quiz Service", "Java", "Manages quizzes, questions, and submissions")
        Container(lesson_service, "Lesson Service", "Java", "Manages lesson creation and attendance tracking")
        Container(user_service, "User Service", "Java", "Manages student, instructor, and admin profiles")
        Container(notification_service, "Notification Service", "Java", "Sends notifications to users")
        ContainerDb(database, "Database", "PostgreSQL", "Stores all application data")
    }

    Rel_R(student, api_gateway, "Sends requests via HTTPS", "HTTPS")
    Rel_R(instructor, api_gateway, "Sends requests via HTTPS", "HTTPS")
    Rel_R(admin, api_gateway, "Sends requests via HTTPS", "HTTPS")

    Rel_D(api_gateway, auth_service, "Delegates auth requests", "Spring MVC")
    Rel_D(api_gateway, course_service, "Delegates course requests", "Spring MVC")
    Rel_D(api_gateway, assignment_service, "Delegates assignment requests", "Spring MVC")
    Rel_D(api_gateway, quiz_service, "Delegates quiz requests", "Spring MVC")
    Rel_D(api_gateway, lesson_service, "Delegates lesson requests", "Spring MVC")
    Rel_D(api_gateway, user_service, "Delegates user requests", "Spring MVC")
    Rel_D(api_gateway, notification_service, "Delegates notification requests", "Spring MVC")

    Rel_D(auth_service, database, "Reads/writes user credentials", "JPA")
    Rel_D(course_service, database, "Reads/writes course data", "JPA")
    Rel_D(assignment_service, database, "Reads/writes assignments", "JPA")
    Rel_D(quiz_service, database, "Reads/writes quizzes", "JPA")
    Rel_D(lesson_service, database, "Reads/writes lessons", "JPA")
    Rel_D(user_service, database, "Reads/writes user data", "JPA")
    Rel_D(notification_service, database, "Stores notifications", "JPA")
```

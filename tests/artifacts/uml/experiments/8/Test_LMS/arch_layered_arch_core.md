<!-- repo=repo://AbanobEssam19/Test_LMS  variation=arch_layered -->

```mermaid
C4Container
    title Core Module Architecture
    Person(user, "User", "End user of the LMS system")
    
    System_Boundary(lms, "LMS System") {
        Container(api_gateway, "API Gateway", "Spring MVC", "Entry point for all HTTP requests")
        
        Container(auth_service, "Authentication Service", "Java", "Handles user signup, signin, JWT generation")
        Container(security_config, "Security Configuration", "Spring Security", "Auth rules, JWT filter setup")
        
        Container(course_service, "Course Service", "Java", "Manages course creation, enrollment, updates")
        Container(lesson_service, "Lesson Service", "Java", "Handles lesson management and attendance")
        Container(assignment_service, "Assignment Service", "Java", "Manages assignment lifecycle and submissions")
        Container(quiz_service, "Quiz Service", "Java", "Handles quiz creation, submission, grading")
        Container(user_service, "User Service", "Java", "Manages students, instructors, admins")
        Container(notification_service, "Notification Service", "Java", "Sends and manages user notifications")
        
        ContainerDb(database, "Database", "PostgreSQL", "Stores users, courses, assignments, quizzes, etc.")
    }

    Rel_D(user, api_gateway, "Sends HTTP requests", "HTTPS")
    
    Rel_D(api_gateway, auth_service, "Delegates auth requests", "Spring MVC → Service")
    Rel_D(api_gateway, course_service, "Delegates course requests", "Spring MVC → Service")
    Rel_D(api_gateway, lesson_service, "Delegates lesson requests", "Spring MVC → Service")
    Rel_D(api_gateway, assignment_service, "Delegates assignment requests", "Spring MVC → Service")
    Rel_D(api_gateway, quiz_service, "Delegates quiz requests", "Spring MVC → Service")
    Rel_D(api_gateway, user_service, "Delegates user requests", "Spring MVC → Service")
    Rel_D(api_gateway, notification_service, "Delegates notification requests", "Spring MVC → Service")
    
    Rel_L(auth_service, security_config, "Uses for token validation", "JWT Filter")
    Rel_D(auth_service, database, "Reads/writes user credentials", "JPA")
    
    Rel_D(course_service, database, "Stores/retrieves course data", "JPA")
    Rel_D(lesson_service, database, "Stores/retrieves lesson data", "JPA")
    Rel_D(assignment_service, database, "Stores/retrieves assignments and submissions", "JPA")
    Rel_D(quiz_service, database, "Stores/retrieves quizzes and results", "JPA")
    Rel_D(user_service, database, "Manages user profiles and roles", "JPA")
    Rel_D(notification_service, database, "Stores notifications", "JPA")
    
    Rel_D(security_config, database, "Loads user details for auth", "UserDetailsService")
```

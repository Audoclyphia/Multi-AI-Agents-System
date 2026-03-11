<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
architecture-beta
    title LMS System Architecture
    group user_tier[User Tier]
        service user(internet)[User / Admin]
        service student(internet)[Student]
        service instructor(internet)[Instructor]
    end

    group api_tier[API Tier]
        service auth_controller(server)[Authentication Controller]
        service course_controller(server)[Course Controller]
        service assignment_controller(server)[Assignment Controller]
        service quiz_controller(server)[Quiz Controller]
        service lesson_controller(server)[Lesson Controller]
    end

    group security_tier[Security Tier]
        service security_config(server)[Security Config]
        service jwt_filter(server)[JWT Filter]
        service jwt_service(server)[JWT Service]
    end

    group business_tier[Business Tier]
        service course_service(server)[Course Service]
        service assignment_service(server)[Assignment Service]
        service quiz_service(server)[Quiz Service]
        service lesson_service(server)[Lesson Service
```

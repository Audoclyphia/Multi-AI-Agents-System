<!-- repo=repo://AbanobEssam19/Test_LMS  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "Client"
        participant User as "Instructor (User)"
    end
    box "Backend Services"
        participant CourseController as "CourseController"
        participant CourseService as "CourseService"
        participant CourseRepo as "CourseRepo"
        participant UserService as "UserService"
        participant JwtService as "JwtService"
    end

    User->>CourseController: POST /course/create + CourseData
    activate User
    activate CourseController

    CourseController->>JwtService: extractUserName(token)
    activate JwtService
    JwtService-->>CourseController: return email
    deactivate JwtService

    CourseController->>UserService: getUserByEmail(email)
    activate UserService
    UserService-->>CourseController: return User
    deactivate UserService

    CourseController->>CourseService: addCourse(CourseData, user)
    activate CourseService

    CourseService->>CourseRepo: save(course)
    activate CourseRepo
    CourseRepo-->>CourseService: return saved Course
    deactivate CourseRepo

    CourseService-->>CourseController: return Course
    deactivate CourseService

    CourseController-->>User: 200 OK + Course
    deactivate CourseController
    deactivate User

    note over CourseService: Transforms CourseData into Course entity#59; sets instructorId from user
    note over CourseRepo: Persists course to database
```

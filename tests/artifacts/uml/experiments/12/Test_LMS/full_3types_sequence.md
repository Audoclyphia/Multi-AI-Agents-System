<!-- repo=repo://AbanobEssam19/Test_LMS  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    actor User as "User (Client)"
    participant CourseController as "CourseController"
    participant JwtService as "JwtService"
    participant UserService as "UserService"
    participant CourseService as "CourseService"
    participant CourseRepo as "CourseRepo"
    participant EmailService as "EmailService"

    rect rgb(220, 240, 255)
        Note over User,CourseRepo: Course Creation Flow (INSTRUCTOR)
        User->>+CourseController: POST /course/create (CourseData#59; JWT)
        CourseController->>+JwtService: extractUserName(token)
        JwtService-->>-CourseController: email
        CourseController->>+UserService: getUserByEmail(email)
        UserService-->>-CourseController: User
        alt User not found
            CourseController-->>User: null
        else User found
            CourseController->>CourseService: addCourse(course)
            CourseService->>+CourseRepo: save(course)
            CourseRepo-->>-CourseService: savedCourse
            CourseService-->>CourseController: Course
            CourseController-->>User: Course
        end
    end

    rect rgb(220, 255, 230)
        Note over User,CourseRepo: Course Enrollment Flow (STUDENT)
        User->>+CourseController: POST /course/{courseId}/enroll (JWT)
        CourseController->>+JwtService: extractUserName(token)
        JwtService-->>-CourseController: email
        CourseController->>+UserService: getUserByEmail(email)
        UserService-->>-CourseController: User
        alt User not found
            CourseController-->>User: null
        else User found
            CourseController->>CourseService: enrollInCourse(userId#59; courseId)
            CourseService->>+CourseRepo: findById(courseId)
            CourseRepo-->>-CourseService: Course
            CourseService->>EmailService: sendEmail(...)
            CourseService-->>CourseController: Enrolled successfully
            CourseController-->>User: Enrolled successfully
        end
    end

    rect rgb(255, 245, 220)
        Note over User,CourseRepo: Course Retrieval Flow
        User->>+CourseController: GET /course/{id}
        CourseController->>CourseService: getCourseById(id)
        CourseService->>+CourseRepo: findById(id)
        CourseRepo-->>-CourseService: Course
        CourseService-->>CourseController: Course
        CourseController-->>User: Course
    end

    rect rgb(255, 220, 240)
        Note over User,CourseRepo: Course Update Flow (INSTRUCTOR/ADMIN)
        User->>+CourseController: PATCH /course/{courseId}/update (CourseData)
        CourseController->>CourseService: updateCourse(courseId#59; courseData)
        CourseService->>+CourseRepo: findById(courseId)
        CourseRepo-->>-CourseService: Course
        CourseService->>CourseRepo: save(updatedCourse)
        CourseService-->>CourseController: updatedCourse
        CourseController-->>User: updatedCourse
    end

    rect rgb(240, 220, 255)
        Note over User,CourseRepo: Course Deletion Flow (INSTRUCTOR/ADMIN)
        User->>+CourseController: DELETE /course/{courseId}/delete
        CourseController->>CourseService: deleteCourse(courseId)
        CourseService->>CourseRepo: deleteById(courseId)
        CourseController-->>User: void
    end
```

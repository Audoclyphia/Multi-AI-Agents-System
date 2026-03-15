<!-- repo=repo://AbanobEssam19/Test_LMS  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    title Course Creation and File Upload Flow

    actor Instructor as "Instructor"
    participant CourseController
    participant JwtService
    participant UserService
    participant CourseService
    participant FileService
    participant CourseRepo
    participant FileRepo

    box "Client"
        Instructor
    end
    box "Controller Layer"
        CourseController
    end
    box "Service Layer"
        JwtService
        UserService
        CourseService
        FileService
    end
    box "Repository Layer"
        CourseRepo
        FileRepo
    end

    %% Course Creation Flow
    Instructor->>+CourseController: POST /course/create (CourseData#59; JWT)
    CourseController->>+JwtService: extractUserName(token)
    JwtService-->>-CourseController: email
    CourseController->>+UserService: getUserByEmail(email)
    UserService-->>-CourseController: User
    alt User not found
        CourseController-->>-Instructor: 404 User not found
    else User found
        CourseController->>+CourseService: addCourse(CourseData)
        CourseService->>+CourseRepo: save(Course)
        CourseRepo-->>-CourseService: Course
        CourseService-->>-CourseController: Course
        CourseController-->>-Instructor: 201 Course created
    end

    %% File Upload Flow
    Instructor->>+CourseController: POST /course/{id}/upload_file (file)
    CourseController->>+CourseService: uploadFile(courseId#59; file)
    CourseService->>+FileService: uploadFile(courseId#59; file)
    FileService->>+FileRepo: save(FileEntity)
    FileRepo-->>-FileService: FileEntity
    FileService-->>-CourseService: FileEntity
    CourseService-->>-CourseController: FileEntity
    CourseController-->>-Instructor: 200 File uploaded
```

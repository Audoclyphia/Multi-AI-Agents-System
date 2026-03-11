<!-- repo=repo://AbanobEssam19/Test_LMS  variation=sequence_flows -->

```mermaid
sequenceDiagram
    title Data Processing Flow
    autonumber
    box "Client"
        actor User as "User (Instructor/Student)"
    end
    box "Controller Layer"
        participant CourseController as "CourseController"
        participant AssignmentController as "AssignmentController"
    end
    box "Service Layer"
        participant CourseService as "CourseService"
        participant AssignmentService as "AssignmentService"
        participant UserService as "UserService"
        participant JwtService as "JwtService"
        participant FileService as "FileService"
    end
    box "Repository Layer"
        participant CourseRepo as "CourseRepo"
        participant AssignmentRepo as "AssignmentRepo"
        participant FileRepo as "FileRepo"
        participant UserRepo as "UserRepo"
    end

    %% Course Creation Flow
    note over User,CourseRepo: 1. Course Creation
    User->>+CourseController: POST /course/create (CourseData#59; JWT)
    CourseController->>+JwtService: extractUserName(token)
    JwtService-->>-CourseController: email
    CourseController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: find by email
    UserRepo-->>-UserService: User entity
    UserService-->>-CourseController: User
    CourseController->>+CourseService: addCourse(CourseData)
    CourseService->>+CourseRepo: save(course)
    CourseRepo-->>-CourseService: saved Course
    CourseService-->>-CourseController: Course
    CourseController-->>-User: Course

    %% File Upload Flow
    note over User,FileRepo: 2. File Upload to Course
    User->>+CourseController: POST /course/{id}/upload_file (file#59; JWT)
    CourseController->>+CourseService: uploadFile(courseId#59; file)
    CourseService->>+FileService: process and store file
    FileService->>+FileRepo: save(FileEntity)
    FileRepo-->>-FileService: saved FileEntity
    FileService-->>-CourseService: FileEntity
    CourseService-->>-CourseController: FileEntity
    CourseController-->>-User: FileEntity

    %% Assignment Submission Flow
    note over User,AssignmentRepo: 3. Assignment Submission
    User->>+AssignmentController: POST /assignment/{id}/submit (file#59; JWT)
    AssignmentController->>+JwtService: extractUserName(token)
    JwtService-->>-AssignmentController: email
    AssignmentController->>+UserService: getUserByEmail(email)
    UserService->>+UserRepo: find by email
    UserRepo-->>-UserService: User entity
    UserService-->>-AssignmentController: User
    AssignmentController->>+AssignmentService: submitAssignment(userId#59; assignmentId#59; file)
    AssignmentService->>+AssignmentRepo: find assignment by id
    AssignmentRepo-->>-AssignmentService: Assignment
    AssignmentService->>+FileService: process and store submission file
    FileService->>+FileRepo: save(FileEntity)
    FileRepo-->>-FileService: saved FileEntity
    FileService-->>-AssignmentService: FileEntity
    AssignmentService->>AssignmentRepo: save submission
    AssignmentRepo-->>AssignmentService: saved AssignmentSubmission
    AssignmentService-->>-AssignmentController: SubmissionResponse
    AssignmentController-->>-User: SubmissionResponse

    %% Data Retrieval Flow
    note over User,CourseRepo: 4. Data Retrieval
    User->>+CourseController: GET /course/{id}
    CourseController->>+CourseService: getCourseById(id)
    CourseService->>+CourseRepo: find by id
    CourseRepo-->>-CourseService: Course
    CourseService-->>-CourseController: Course
    CourseController-->>-User: Course
```

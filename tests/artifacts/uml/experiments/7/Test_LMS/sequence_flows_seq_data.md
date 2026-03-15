<!-- repo=repo://AbanobEssam19/Test_LMS  variation=sequence_flows -->

```mermaid
sequenceDiagram
    title Data Processing Flow: Course Management, File Upload, and Student Enrollment

    box "Client"
        participant Client as "Client"
    end
    box "Backend Services"
        participant CourseController as "CourseController"
        participant CourseService as "CourseService"
        participant CourseRepo as "CourseRepo"
        participant FileService as "FileService"
        participant FileRepo as "FileRepo"
    end

    autonumber

    %% Course creation flow
    Client->>CourseController: POST /course/create (CourseData)
    activate CourseController
    CourseController->>CourseService: addCourse(CourseData)
    activate CourseService
    CourseService->>CourseRepo: save(courseEntity)
    activate CourseRepo
    CourseRepo-->>CourseService: return saved Course
    deactivate CourseRepo
    CourseService-->>CourseController: return Course
    deactivate CourseService
    CourseController-->>Client: 200 OK (Course)
    deactivate CourseController

    %% File upload flow
    Client->>CourseController: POST /course/{id}/upload_file (MultipartFile)
    activate CourseController
    CourseController->>FileService: uploadFile(courseId, file)
    activate FileService
    FileService->>FileRepo: save(fileEntity)
    activate FileRepo
    FileRepo-->>FileService: return saved FileEntity
    deactivate FileRepo
    FileService->>CourseService: associateFileWithCourse(fileId, courseId)
    activate CourseService
    CourseService->>CourseRepo: findById(courseId)
    activate CourseRepo
    CourseRepo-->>CourseService: return Course
    deactivate CourseRepo
    CourseService->>Course: addFile(fileEntity)
    CourseService->>CourseRepo: save(updatedCourse)
    activate CourseRepo
    CourseRepo-->>CourseService: return updated Course
    deactivate CourseRepo
    deactivate CourseService
    FileService-->>CourseController: return FileEntity
    deactivate FileService
    CourseController-->>Client: 200 OK (FileEntity)
    deactivate CourseController

    %% Enroll student flow
    Client->>CourseController: POST /course/{courseId}/enroll
    activate CourseController
    CourseController->>CourseService: enrollInCourse(userId, courseId)
    activate CourseService
    CourseService->>CourseRepo: findById(courseId)
    activate CourseRepo
    CourseRepo-->>CourseService: return Course
    deactivate CourseRepo
    CourseService->>Course: addStudent(userId)
    CourseService->>CourseRepo: save(updatedCourse)
    activate CourseRepo
    CourseRepo-->>CourseService: return saved Course
    deactivate CourseRepo
    CourseService-->>CourseController: return success
    deactivate CourseService
    CourseController-->>Client: 200 OK (success message)
    deactivate CourseController
```

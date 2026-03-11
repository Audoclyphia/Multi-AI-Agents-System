<!-- repo=repo://AbanobEssam19/Test_LMS  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace controller {
        class AuthenticationController {
            <<RestController>>
            +signup(SignUpRequest): JwtAuthenticationResponse
            +signin(SignInRequest): JwtAuthenticationResponse
        }
        class CourseController {
            <<RestController>>
            +addCourse(CourseData): ResponseEntity
            +uploadFile(File,Long): ResponseEntity
            +enrollStudent(Long,Long): ResponseEntity
            +getCourses(): List~Course~
        }
        class AdminController {
            <<RestController>>
            +setUserRole(Long,String): ResponseEntity
            +addAdmin(UserData): ResponseEntity
            +deleteAdmin(Long): ResponseEntity
            +getAdmin(Long): ResponseEntity
        }
        class StudentController {
            <<RestController>>
            +addStudent(UserData): ResponseEntity
            +updateStudent(Long,UserData): ResponseEntity
            +deleteStudent(Long): ResponseEntity
            +getStudent(Long): ResponseEntity
        }
        class InstructorController {
            <<RestController>>
            +addInstructor(UserData): ResponseEntity
            +deleteInstructor(Long): ResponseEntity
            +updateInstructor(Long,UserData): ResponseEntity
            +getInstructor(Long): ResponseEntity
        }
    }

    namespace config {
        class SecurityConfig {
            +securityFilterChain(HttpSecurity): SecurityFilterChain
            +passwordEncoder(): PasswordEncoder
            +authenticationProvider(): DaoAuthenticationProvider
            +authenticationManager(AuthenticationConfiguration): AuthenticationManager
        }
        class JwtAuthenticationFilter {
            +doFilterInternal(HttpServletRequest, HttpServletResponse, FilterChain): void
        }
    }

    namespace model_user {
        class User {
            <<Entity>>
            -id: Long
            -firstName: String
            -lastName: String
            -email: String
            -password: String
            -role: Role
        }
        class Student {
            <<Entity>>
            -attendedLessons: List~Lesson~
            -submissions: List~AssignmentSubmission~
        }
        class Admin {
            <<Entity>>
        }
        class Instructor {
            <<Entity>>
            -courses: List~Course~
        }
        class Role {
            <<Enumeration>>
            ADMIN
            INSTRUCTOR
            STUDENT
        }
    }

    namespace dao_request {
        class SignUpRequest {
            -firstName: String
            -lastName: String
            -email: String
            -password: String
            -role: String
        }
        class SignInRequest {
            -email: String
            -password: String
        }
    }

    namespace dao_response {
        class JwtAuthenticationResponse {
            -token: String
            -userId: Long
        }
    }

    namespace dto {
        class CourseData {
            -name: String
            -description: String
        }
        class UserData {
            -firstName: String
            -lastName: String
            -email: String
            -password: String
            -role: String
        }
    }

    namespace service {
        class AuthenticationService {
            <<Interface>>
            +signup(SignUpRequest): JwtAuthenticationResponse
            +signin(SignInRequest): JwtAuthenticationResponse
        }
        class JwtService {
            <<Interface>>
            +extractUserName(String): String
            +generateToken(UserDetails): String
            +isTokenValid(String, UserDetails): boolean
        }
        class UserService {
            <<Interface>>
            +loadUserByUsername(String): UserDetails
        }
    }

    Student --|> User
    Admin --|> User
    Instructor --|> User

    AuthenticationController ..> SignUpRequest
    AuthenticationController ..> SignInRequest
    AuthenticationController ..> JwtAuthenticationResponse
    AuthenticationController ..> AuthenticationService
    CourseController ..> CourseData
    AdminController ..> UserData
    StudentController ..> UserData
    InstructorController ..> UserData
    JwtAuthenticationFilter ..> JwtService
    SecurityConfig ..> UserService

    AuthenticationController ~~~ CourseController
    CourseController ~~~ AdminController
    AdminController ~~~ StudentController
    StudentController ~~~ InstructorController

    Student ~~~ Admin
    Admin ~~~ Instructor

    SignUpRequest ~~~ SignInRequest
    SignInRequest ~~~ JwtAuthenticationResponse

    AuthenticationService ~~~ JwtService
    JwtService ~~~ UserService

    CourseData ~~~ UserData
```

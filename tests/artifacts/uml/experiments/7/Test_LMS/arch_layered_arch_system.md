<!-- repo=repo://AbanobEssam19/Test_LMS  variation=arch_layered -->

```mermaid
C4Container
    title System-Level Architecture
    Person(student, "Student", "Primary user who enrolls in courses#59; submits assignments#59; and takes quizzes")
    Person(instructor, "Instructor", "User who creates and manages course content#59; grades submissions")
    Person(admin, "Administrator", "User who manages system users and roles")
    
    System_Boundary(lms, "Learning Management System (LMS)") {
        Container(lms_system, "LMS Application", "Spring Boot", "Manages courses#59; users#59; assignments#59; quizzes#59; lessons#59; files#59; notifications")
    }
    System_Ext(email_service, "Email Service", "External system for sending notifications (e.g.#59; enrollment confirmations)")

    Rel_R(student, lms_system, "Performs actions via", "HTTPS/REST")
    Rel_R(instructor, lms_system, "Manages content and grades via", "HTTPS/REST")
    Rel_R(admin, lms_system, "Manages users and roles via", "HTTPS/REST")
    Rel_D(lms_system, email_service, "Sends notifications using", "SMTP/Email API")
```

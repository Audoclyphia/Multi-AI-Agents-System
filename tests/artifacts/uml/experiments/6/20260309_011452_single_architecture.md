<!-- Generated: 20260309_011452 -->

```mermaid
C4Context
    title System Overview
    Person(user, "User", "A user of the system")
    System(backend, "Backend Service", "Handles business logic")
    System_Ext(external, "External API", "Third-party service")
    
    Rel(user, backend, "Uses", "HTTPS")
    Rel(backend, external, "Fetches data", "HTTPS")
```

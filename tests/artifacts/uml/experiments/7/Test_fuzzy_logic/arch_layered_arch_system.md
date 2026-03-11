<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=arch_layered -->

```mermaid
C4Container
    title Container Diagram for Fuzzy Logic System
    Person(user, "User", "End user interacting with the depression test application")
    
    System_Ext(madrs_test, "MADRS Depression Test", "Use case application for depression severity assessment")
    Container_Boundary(fuzzy_core_boundary, "Fuzzy Logic Core") {
        Container(fuzzifier, "Fuzzifier", "Java", "Converts crisp inputs to fuzzy membership degrees")
        Container(inference_engine, "Inference Engine", "Java", "Processes fuzzy rules using Mamdani/Sugeno methods")
        Container(defuzzifier, "Defuzzifier", "Java", "Converts fuzzy output to crisp value")
        Container(rule_manager, "Rule Manager", "Java", "Handles fuzzy rule definition and evaluation")
        Container(variable_store, "Fuzzy Variables", "Java", "Stores input/output variables and sets")
    }

    Rel(user, madrs_test, "Takes", "CLI Input")
    Rel(madrs_test, fuzzifier, "Provides Input", "Crisp Values")
    Rel(fuzzifier, rule_manager, "Evaluates Antecedents", "Membership Degrees")
    Rel(rule_manager, inference_engine, "Applies Rules", "Fuzzy Logic Operations")
    Rel(inference_engine, defuzzifier, "Generates Fuzzy Output", "Aggregated Fuzzy Set")
    Rel(defuzzifier, madrs_test, "Returns Result", "Crisp Severity Score")
    Rel(madrs_test, fuzzy_logic_system, "Uses", "Java API") 
    Container(fuzzy_logic_system, "Fuzzy Logic System", "Java", "Core fuzzy logic processing library")
```

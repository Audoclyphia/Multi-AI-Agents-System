<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=arch_layered -->

```mermaid
C4Container
    title Fuzzy Logic System Architecture
    Person(user, "User", "End user interacting with the system")
    System_Boundary(fuzzy_system, "Fuzzy Logic Core") {
        Container(fuzzifier, "Fuzzifier", "Java", "Converts crisp inputs to fuzzy membership degrees")
        Container(inference_engine, "Inference Engine", "Java", "Processes rules using Mamdani/Sugeno methods")
        Container(defuzzifier, "Defuzzifier", "Java", "Converts fuzzy output to crisp value")
        Container(rule_management, "Rule Management", "Java", "Handles rule structure with antecedents and consequents")
        Container(variables, "Fuzzy Variables", "Java", "Manages fuzzy sets and linguistic variables")
        Container(operators, "Fuzzy Operators", "Java", "Implements AND/OR (Min/Max, Product)")
    }
    Container(app, "FuzzyLogicEvaluator", "Java", "Main entry point; orchestrates evaluation")
    ContainerDb(rule_storage, "Rule Storage", "In-memory", "Stores and manages fuzzy rules")

    Rel_D(user, app, "Provides input, receives output", "CLI/API")
    Rel_D(app, fuzzifier, "Sends input values", "crisp data")
    Rel_D(fuzzifier, variables, "Assigns membership degrees", "fuzzy values")
    Rel_D(variables, rule_management, "Provides variable context", "fuzzy sets")
    Rel_D(rule_management, inference_engine, "Supplies rules for evaluation", "antecedents/consequents")
    Rel_L(operators, inference_engine, "Performs logical operations", "AND/OR")
    Rel_D(inference_engine, defuzzifier, "Sends aggregated fuzzy output", "fuzzy result")
    Rel_D(defuzzifier, app, "Returns final crisp output", "result value")
    Rel_R(app, rule_storage, "Reads/Writes rules", "persistence")
    Rel_R(rule_management, rule_storage, "Stores rule definitions", "rule data")
```

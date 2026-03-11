<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
C4Container
    title Architecture Diagram
    Person(user, "User", "End user running the depression test")

    System_Boundary(fuzzy_system, "Fuzzy Logic System") {
        Container(evaluator, "FuzzyLogicEvaluator", "Java", "Main entry point#59; orchestrates rule parsing, variable management, and inference")
        Container(fuzzifier, "Fuzzifier", "Java", "Converts crisp inputs into fuzzy membership degrees")
        Container(inference_engine, "Inference Engine", "Java", "Processes fuzzy rules using Mamdani or Sugeno methods")
        Container(defuzzifier, "Defuzzifier", "Java", "Converts fuzzy output to crisp value via Weighted Avg or Mean Max")
        Container(rules, "Rule Management", "Java", "Handles antecedents, consequences, and rule evaluation")
        Container(data_model, "Fuzzy Data Model", "Java", "Represents variables, sets, and membership functions")
    }

    System_Boundary(usecase_system, "Use Case: MADRS Depression Test") {
        Container(depression_test, "DepressionTest", "Java", "Command-line interface for depression severity assessment")
    }

    Rel_R(user, depression_test, "Runs", "CLI")
    Rel_R(depression_test, evaluator, "Uses", "Direct call")
    Rel_D(evaluator, fuzzifier, "Fuzzifies inputs", "Method call")
    Rel_D(fuzzifier, data_model, "Uses", "FuzzyVariable, FuzzySet")
    Rel_D(evaluator, rules, "Evaluates rules", "Rule objects")
    Rel_D(rules, inference_engine, "Delegates inference", "Mamdani/Sugeno")
    Rel_D(inference_engine, defuzzifier, "Defuzzifies result", "Method call")
    Rel_D(defuzzifier, data_model, "Reads output fuzzy sets", "FuzzyVariable")
```

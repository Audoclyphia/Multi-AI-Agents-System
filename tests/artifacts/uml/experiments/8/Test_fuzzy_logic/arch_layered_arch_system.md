<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=arch_layered -->

```mermaid
C4Container
    title Container Diagram for Fuzzy Logic System
    Person(user, "User", "End user interacting with the depression test")

    System_Boundary(fuzzy_system, "Fuzzy Logic System") {
        Container(evaluator, "FuzzyLogicEvaluator", "Java", "Main entry point; manages rules, variables, and inference orchestration")
        Container(fuzzifier, "Fuzzifier", "Java", "Converts crisp inputs to fuzzy membership degrees")
        ContainerDb(defuzzifier, "Defuzzifier", "Java", "Converts fuzzy output to crisp value using weighted avg or mean max")
        Container(inference_engine, "Inference Engine", "Java", "Processes rules using Mamdani or Sugeno methods")
        Container(rules, "Rule", "Java", "Represents fuzzy rules with antecedents and consequents")
        Container(variables, "FuzzyVariable & FuzzySet", "Java", "Manages fuzzy variables, sets, and membership functions")
        Container(operators, "Fuzzy Operators", "Java", "Implements AND/OR using product or standard t-norms")
    }

    System_Ext(depression_test, "MADRS Depression Test", "CLI use case for depression severity assessment")

    Rel_R(user, depression_test, "Takes test")
    Rel_R(depression_test, evaluator, "Uses", "method call")
    Rel_D(evaluator, fuzzifier, "Sends input values")
    Rel_D(fuzzifier, variables, "Evaluates membership in")
    Rel_D(evaluator, rules, "Applies")
    Rel_D(rules, inference_engine, "Triggers inference")
    Rel_D(inference_engine, operators, "Uses logical operations")
    Rel_D(inference_engine, defuzzifier, "Defuzzifies output")
```

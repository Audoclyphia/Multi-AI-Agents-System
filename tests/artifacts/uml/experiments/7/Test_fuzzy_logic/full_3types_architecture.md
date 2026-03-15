<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
C4Container
    title Architecture Diagram
    Person(user, "User", "End user interacting with the depression test application")

    System_Boundary(fuzzy_system, "Fuzzy Logic System") {
        Container(fuzzy_evaluator, "FuzzyLogicEvaluator", "Java", "Main entry point for fuzzy logic system; orchestrates rule evaluation and variable management")
        Container(fuzzifier, "Fuzzifier", "Java", "Converts crisp inputs into fuzzy membership degrees")
        Container(inference_engine, "Inference Engine", "Java", "Processes fuzzy rules using Mamdani or Sugeno methods")
        Container(defuzzifier, "Defuzzifier", "Java", "Converts fuzzy output into crisp value using WeightedAvg or MeanMax")
        Container(rules, "Rule", "Java", "Represents fuzzy rules with antecedents and consequences")
        Container(consequents, "Consequent", "Java", "Handles rule consequences for Mamdani and Sugeno models")
        Container(fuzzy_data, "FuzzySet & FuzzyVariable", "Java", "Models fuzzy sets and linguistic variables")
        Container(operators, "Fuzzy Operators", "Java", "Implements AND/OR operations using Min/Max or Product/Probabilistic sum")
    }

    System_Boundary(usecase_system, "Use Case: MADRS Depression Test") {
        Container(depression_test, "DepressionTest", "Java", "Command-line interface for MADRS assessment using fuzzy logic")
    }

    Rel_R(user, depression_test, "Provides input to", "CLI")
    Rel_L(fuzzy_evaluator, depression_test, "Exposed to", "Java API")
    Rel_D(fuzzy_evaluator, fuzzifier, "Uses for input processing", "Java")
    Rel_D(fuzzy_evaluator, rules, "Evaluates using", "Rule")
    Rel_D(rules, consequents, "Contains", "Consequent")
    Rel_D(fuzzifier, fuzzy_data, "Operates on", "FuzzySet/FuzzyVariable")
    Rel_D(fuzzy_evaluator, operators, "Uses for fuzzy logic operations", "FuzzyOperators")
    Rel_D(fuzzy_evaluator, inference_engine, "Delegates inference to", "InferenceEngine")
    Rel_D(inference_engine, defuzzifier, "Uses for output processing", "Defuzzifier")
    Rel_U(defuzzifier, fuzzy_evaluator, "Returns crisp result", "double")
```

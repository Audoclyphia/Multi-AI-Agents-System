<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=arch_layered -->

```mermaid
C4Container
    title Core Module Architecture
    Person(user, "User", "End user interacting with the fuzzy logic system")

    System_Boundary(fuzzy_system, "Fuzzy Logic Core") {
        Container(evaluator, "FuzzyLogicEvaluator", "Java", "Main entry point; orchestrates rule evaluation and variable management")
        Container(fuzzifier, "Fuzzifier", "Java", "Converts crisp inputs into fuzzy membership degrees")
        Container(inference_engine, "InferenceEngine", "Java", "Processes rules using Mamdani or Sugeno methods")
        Container(defuzzifier, "Defuzzifier", "Java", "Converts fuzzy output to crisp value via WeightedAvg or MeanMax")
        Container(rules, "Rule", "Java", "Manages antecedents and consequences")
        Container(consequents, "Consequent", "Java", "Represents rule actions (Mamdani/Sugeno)")
        Container(variables, "FuzzyVariable", "Java", "Holds fuzzy sets for a variable")
        Container(sets, "FuzzySet", "Java", "Defines membership functions")
        Container(operators, "FuzzyOperators", "Java", "Implements AND/OR operations (e.g. Product, Standard)")
    }

    Rel_D(user, evaluator, "Provides input and receives results", "API")
    Rel_D(evaluator, fuzzifier, "Converts inputs", "crisp → fuzzy")
    Rel_D(fuzzifier, variables, "Accesses variable", "uses")
    Rel_D(variables, sets, "Contains", "1..*")
    Rel_D(evaluator, rules, "Evaluates", "uses rules")
    Rel_D(rules, consequents, "Has consequence", "1")
    Rel_D(rules, inference_engine, "Evaluated by", "Mamdani/Sugeno")
    Rel_D(inference_engine, defuzzifier, "Produces output via", "fuzzy → crisp")
    Rel_D(defuzzifier, evaluator, "Returns result", "crisp value")
    Rel_D(operators, inference_engine, "Supports evaluation", "AND/OR operations")
```

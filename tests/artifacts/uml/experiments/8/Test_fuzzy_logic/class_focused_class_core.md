<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    %% Namespaces grouping by module
    namespace consequents {
        class Consequent {
            <<Abstract>>
            +String variableName
            +abstract void print()
        }
        class MamdanniConsequent {
        }
        class SugenoConsequent {
        }
    }

    namespace defuzzification {
        class Defuzzifier {
            <<Interface>>
            +double defuzzify(FuzzyVariable outputVariable)
        }
        class MeanMaxDefuzzifier {
        }
        class WeightedAvgDefuzzifier {
        }
    }

    namespace engine {
        class InferenceEngine {
            <<Interface>>
            +double evaluate(java.util.Map~String, Double~ inputs)
        }
        class MamdaniInferenceEngine {
        }
        class SugenoInferenceEngine {
        }
    }

    namespace operators {
        class FuzzyOperators {
            <<Interface>>
            +double and(double a, double b)
            +double or(double a, double b)
        }
        class StandardFuzzyOperators {
        }
        class ProductFuzzyOperators {
        }
    }

    %% Core classes outside submodules
    class FuzzySet {
    }
    class FuzzyVariable {
    }
    class Rule {
    }
    class Antecedent {
        +FuzzyVariable var
        +FuzzySet outSet
        +Operator op
    }
    class Fuzzifier {
        +void Fuzzify(java.util.Map~FuzzyVariable, Double~ inputs)
    }
    class FuzzyLogicEvaluator {
        +void setVariables(java.util.List~FuzzyVariable~ variables)
        +FuzzyVariable getVariable(String name)
        +void evaluate(java.util.Map~String, Double~ inputs)
        +void create(String rule)
        +void createSugeno(String rule)
    }
    class DepressionTest {
    }

    %% Inheritance and implementation relationships (outside namespaces)
    Consequent <|-- MamdanniConsequent
    Consequent <|-- SugenoConsequent

    Defuzzifier <|.. MeanMaxDefuzzifier
    Defuzzifier <|.. WeightedAvgDefuzzifier

    InferenceEngine <|.. MamdaniInferenceEngine
    InferenceEngine <|.. SugenoInferenceEngine

    FuzzyOperators <|.. StandardFuzzyOperators
    FuzzyOperators <|.. ProductFuzzyOperators

    %% Associations and dependencies
    FuzzyLogicEvaluator --> Fuzzifier : uses
    FuzzyLogicEvaluator --> InferenceEngine : delegates
    FuzzyLogicEvaluator --> Rule : manages
    FuzzyLogicEvaluator --> FuzzyVariable : retrieves
    FuzzyLogicEvaluator --> DepressionTest : used by

    Rule *-- Antecedent : "1" *-- "1..*"
    Rule --> Consequent : has

    FuzzyVariable --> FuzzySet : contains
    Fuzzifier --> FuzzySet : calculates membership
    MamdaniInferenceEngine --> Defuzzifier : requires
    SugenoInferenceEngine --> SugenoConsequent : evaluates
```

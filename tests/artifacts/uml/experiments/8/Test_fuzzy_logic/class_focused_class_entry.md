<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    %% Entry point and core evaluator
    namespace usecases {
        class DepressionTest {
            <<Class>>
            +main(String[] args)
            +InputRule()
            +createInput(String name)
            +createOutput(String name, int max)
            +createSet(String name, double[] points)
        }
    }

    namespace fuzzyLogic {
        class FuzzyLogicEvaluator {
            <<Class>>
            +setVariables(List~FuzzyVariable~)
            +getVariable(String name)
            +create(String ruleDef)
            +createSugeno(String ruleDef)
            +edit(int id, String ruleDef)
            +enable(int id)
            +disable(int id)
            +evaluate(Map~FuzzyVariable,Double~)
            +getFuzzySet(String setName, FuzzyVariable var)
        }
    }

    %% Core components
    namespace core {
        class FuzzyVariable {
            <<Class>>
            +getName()
            +getFuzzySets()
        }

        class FuzzySet {
            <<Class>>
            +calcMembership(double x)
        }

        class Rule {
            <<Class>>
            +getAntecedents()
            +getConsequent()
        }

        class Fuzzifier {
            <<Class>>
            +Fuzzify(Map~FuzzyVariable,Double~)
            +calcMembership(FuzzySet, double)
        }

        class InferenceEngine {
            <<Interface>>
        }

        class Defuzzifier {
            <<Interface>>
            +defuzzify(FuzzyVariable)
        }

        class FuzzyOperators {
            <<Interface>>
            +and(double a, double b)
            +or(double a, double b)
        }
    }

    %% Consequents hierarchy
    namespace consequents {
        class Consequent {
            <<Abstract>>
            +print()
        }

        class MamdanniConsequent {
            <<Class>>
            +print()
        }

        class SugenoConsequent {
            <<Class>>
            +print()
        }
    }

    %% Defuzzification implementations
    namespace defuzzification {
        class MeanMaxDefuzzifier {
            <<Class>>
            +defuzzify(FuzzyVariable)
        }

        class WeightedAvgDefuzzifier {
            <<Class>>
            +defuzzify(FuzzyVariable)
        }
    }

    %% Inference engines
    namespace engine {
        class MamdaniInferenceEngine {
            <<Class>>
            +infer(Map~FuzzyVariable,Double~, List~Rule~)
        }

        class SugenoInferenceEngine {
            <<Class>>
            +infer(Map~FuzzyVariable,Double~, List~Rule~)
        }
    }

    %% Operators implementations
    namespace operators {
        class StandardFuzzyOperators {
            <<Class>>
            +and(double a, double b)
            +or(double a, double b)
        }

        class ProductFuzzyOperators {
            <<Class>>
            +and(double a, double b)
            +or(double a, double b)
        }
    }

    %% Relationships (must be outside namespaces)
    DepressionTest ..> FuzzyLogicEvaluator : uses
    FuzzyLogicEvaluator --> Fuzzifier : uses
    FuzzyLogicEvaluator --> InferenceEngine : delegates
    FuzzyLogicEvaluator --> Defuzzifier : uses
    FuzzyLogicEvaluator "1" --> "0..*" Rule : manages
    FuzzyLogicEvaluator "1" --> "0..*" FuzzyVariable : references

    Rule --> Consequent : has

    Fuzzifier --> FuzzySet : calculates membership

    InferenceEngine <|.. MamdaniInferenceEngine
    InferenceEngine <|.. SugenoInferenceEngine

    Defuzzifier <|.. MeanMaxDefuzzifier
    Defuzzifier <|.. WeightedAvgDefuzzifier

    FuzzyOperators <|.. StandardFuzzyOperators
    FuzzyOperators <|.. ProductFuzzyOperators

    Consequent <|-- MamdanniConsequent
    Consequent <|-- SugenoConsequent

    FuzzyVariable --> FuzzySet : contains
```

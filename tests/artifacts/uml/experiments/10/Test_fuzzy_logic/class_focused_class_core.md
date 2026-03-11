<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    %% Core Fuzzy Logic Interfaces
    namespace engine {
        class InferenceEngine {
            <<Interface>>
        }
    }

    namespace operators {
        class FuzzyOperators {
            <<Interface>>
        }
    }

    namespace defuzzification {
        class Defuzzifier {
            <<Interface>>
        }
    }

    namespace consequents {
        class Consequent {
            <<Abstract>>
        }
    }

    %% Core Concrete Classes
    namespace core {
        class FuzzySet {
        }
        class FuzzyVariable {
        }
        class Rule {
        }
        class Fuzzifier {
        }
        class FuzzyLogicEvaluator {
            +create()
            +createSugeno()
            +evaluate()
            +getVariable()
            +getFuzzySet()
            +setVariables()
            +edit()
            +enable()
            +disable()
            +createAllRules()
        }
    }

    %% Inference Engine Implementations
    namespace engine {
        class MamdaniInferenceEngine {
        }
        class SugenoInferenceEngine {
        }
    }

    %% Operator Implementations
    namespace operators {
        class StandardFuzzyOperators {
        }
        class ProductFuzzyOperators {
        }
    }

    %% Defuzzifier Implementations
    namespace defuzzification {
        class WeightedAvgDefuzzifier {
        }
        class MeanMaxDefuzzifier {
        }
    }

    %% Consequent Implementations
    namespace consequents {
        class MamdanniConsequent {
        }
        class SugenoConsequent {
        }
    }

    %% Use Case (Application)
    namespace usecases {
        class DepressionTest {
        }
    }

    %% Inheritance/Implementation Relationships
    InferenceEngine <|.. MamdaniInferenceEngine
    InferenceEngine <|.. SugenoInferenceEngine
    FuzzyOperators <|.. StandardFuzzyOperators
    FuzzyOperators <|.. ProductFuzzyOperators
    Defuzzifier <|.. WeightedAvgDefuzzifier
    Defuzzifier <|.. MeanMaxDefuzzifier
    Consequent <|-- MamdanniConsequent
    Consequent <|-- SugenoConsequent

    %% Usage Dependencies
    MamdaniInferenceEngine ..> StandardFuzzyOperators
    MamdaniInferenceEngine ..> FuzzyOperators
    SugenoInferenceEngine ..> StandardFuzzyOperators
    SugenoInferenceEngine ..> FuzzyOperators
    MamdanniConsequent ..> FuzzySet
    MamdanniConsequent ..> FuzzyVariable
    WeightedAvgDefuzzifier ..> FuzzyVariable
    MeanMaxDefuzzifier ..> FuzzyVariable

    %% Application dependency on core evaluator
    DepressionTest ..> FuzzyLogicEvaluator

    %% Force peer implementations onto same rows
    MamdaniInferenceEngine ~~ SugenoInferenceEngine
    StandardFuzzyOperators ~~ ProductFuzzyOperators
    WeightedAvgDefuzzifier ~~ MeanMaxDefuzzifier
    MamdanniConsequent ~~ SugenoConsequent
```

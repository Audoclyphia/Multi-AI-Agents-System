<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace fuzzyLogic {
        class FuzzyLogicEvaluator {
            +FuzzyLogicEvaluator()
            +evaluateRules() Map~String, Double~
            +getVariable() FuzzyVariable
            +getRule() Rule
            +addRule() void
            +removeRule() void
        }
    }

    namespace core {
        class FuzzySet {
            <<Abstract>>
            +getName() String
            +getMembership() Double
        }
        
        class FuzzyVariable {
            +getName() String
            +getFuzzySets() List~FuzzySet~
            +addFuzzySet() void
        }

        class Fuzzifier {
            +fuzzify() Map~FuzzySet, Double~
        }

        class Rule {
            +getAntecedents() List
            +getConsequent() Consequent
            +evaluate() Double
        }
    }

    namespace consequents {
        class Consequent {
            <<Interface>>
            +getOutput() Double
        }

        class MamdanniConsequent {
            +MamdanniConsequent()
            +getOutput() Double
        }

        class SugenoConsequent {
            +SugenoConsequent()
            +getOutput() Double
        }
    }

    namespace engine {
        class InferenceEngine {
            <<Interface>>
            +infer() Map~FuzzyVariable, Double~
        }

        class MamdaniInferenceEngine {
            +MamdaniInferenceEngine()
            +infer() Map~FuzzyVariable, Double~
        }

        class SugenoInferenceEngine {
            +SugenoInferenceEngine()
            +infer() Map~FuzzyVariable, Double~
        }
    }

    namespace operators {
        class FuzzyOperators {
            <<Interface>>
            +and() Double
            +or() Double
            +not() Double
            +imply() Double
        }

        class StandardFuzzyOperators {
            +StandardFuzzyOperators()
            +and() Double
            +or() Double
            +not() Double
            +imply() Double
        }

        class ProductFuzzyOperators {
            +ProductFuzzyOperators()
            +and() Double
            +or() Double
            +not() Double
            +imply() Double
        }
    }

    namespace defuzzification {
        class Defuzzifier {
            <<Interface>>
            +defuzzify() Double
        }

        class WeightedAvgDefuzzifier {
            +WeightedAvgDefuzzifier()
            +defuzzify() Double
        }

        class MeanMaxDefuzzifier {
            +MeanMaxDefuzzifier()
            +defuzzify() Double
        }
    }

    class DepressionTest {
        +DepressionTest()
        +runTest() void
    }

    FuzzyLogicEvaluator --> Rule : uses
    FuzzyLogicEvaluator --> FuzzyVariable : manages
    FuzzyLogicEvaluator --> InferenceEngine : delegates to
    Rule --> Consequent : has
    Rule --> FuzzyOperators : uses
    Consequent <|-- MamdanniConsequent
    Consequent <|-- SugenoConsequent
    InferenceEngine <|-- MamdaniInferenceEngine
    InferenceEngine <|-- SugenoInferenceEngine
    FuzzyOperators <|-- StandardFuzzyOperators
    FuzzyOperators <|-- ProductFuzzyOperators
    Defuzzifier <|-- WeightedAvgDefuzzifier
    Defuzzifier <|-- MeanMaxDefuzzifier
    MamdaniInferenceEngine --> Defuzzifier : uses
    SugenoInferenceEngine --> SugenoConsequent : uses
    Fuzzifier --> FuzzySet : operates on
    DepressionTest --> FuzzyLogicEvaluator : uses
```

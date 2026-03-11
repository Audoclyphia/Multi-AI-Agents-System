<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=class_focused -->

```mermaid
classDiagram
    direction TB
    
    namespace evaluator {
        class FuzzyLogicEvaluator {
            +create()$
            +createSugeno()$
            +edit()
            +enable()
            +disable()
            +setVariables()
            +evaluate()
            +getVariable()
            +getFuzzySet()
            +createAllRules()$
        }
    }

    namespace engine {
        class InferenceEngine {
            <<Interface>>
        }
        class MamdaniInferenceEngine {
            +evaluate()
        }
        class SugenoInferenceEngine {
            +evaluate()
        }
    }

    namespace operators {
        class FuzzyOperators {
            <<Interface>>
        }
        class StandardFuzzyOperators {
            +and()
            +or()
        }
        class ProductFuzzyOperators {
            +and()
            +or()
        }
    }

    namespace defuzzification {
        class Defuzzifier {
            <<Interface>>
            +defuzzify()
        }
        class WeightedAvgDefuzzifier {
            +defuzzify()
        }
        class MeanMaxDefuzzifier {
            +defuzzify()
        }
    }

    namespace core {
        class FuzzySet {
            +getMembership()
            +getName()
        }
        class FuzzyVariable {
            +getName()
            +getFuzzySets()
            +getSetByName()
        }
        class Rule {
            +evaluate()
            +getAntecedents()
            +getConsequents()
        }
        class Consequent {
            <<Abstract>>
            +getVariable()
            +getSet()
            +getValue()
        }
        class MamdaniConsequent {
            +getVariable()
            +getSet()
            +getValue()
        }
        class SugenoConsequent {
            +getVariable()
            +getValue()
            +getCoefficients()
        }
        class Fuzzifier {
            +fuzzify()
        }
        class Antecedent {
            +getVariable()
            +getSet()
            +getOperator()
        }
        class Operator {
            <<Enumeration>>
            AND
            OR
            NONE
        }
    }

    namespace usecase {
        class DepressionTest {
            +runTest()
            +getInputVariables()
            +getOutputVariables()
        }
    }

    %% Inheritance and implementation relationships
    InferenceEngine <|.. MamdaniInferenceEngine
    InferenceEngine <|.. SugenoInferenceEngine
    FuzzyOperators <|.. StandardFuzzyOperators
    FuzzyOperators <|.. ProductFuzzyOperators
    Defuzzifier <|.. WeightedAvgDefuzzifier
    Defuzzifier <|.. MeanMaxDefuzzifier
    Consequent <|-- MamdaniConsequent
    Consequent <|-- SugenoConsequent

    %% Dependencies
    MamdaniInferenceEngine ..> StandardFuzzyOperators
    MamdaniInferenceEngine ..> FuzzyOperators
    SugenoInferenceEngine ..> StandardFuzzyOperators
    SugenoInferenceEngine ..> FuzzyOperators
    MamdaniConsequent ..> FuzzySet
    MamdaniConsequent ..> FuzzyVariable
    WeightedAvgDefuzzifier ..> FuzzyVariable
    MeanMaxDefuzzifier ..> FuzzyVariable
    Rule *-- Antecedent
    Rule *-- Consequent
    Antecedent --> FuzzyVariable
    Antecedent --> FuzzySet
    Antecedent --> Operator
    Fuzzifier ..> FuzzySet
    FuzzyVariable *-- FuzzySet
    DepressionTest ..> FuzzyLogicEvaluator

    %% Invisible links for layout
    MamdaniInferenceEngine ~~ SugenoInferenceEngine
    StandardFuzzyOperators ~~ ProductFuzzyOperators
    WeightedAvgDefuzzifier ~~ MeanMaxDefuzzifier
    MamdaniConsequent ~~ SugenoConsequent
    FuzzySet ~~ FuzzyVariable ~~ Fuzzifier
```

<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    %% Core fuzzy logic classes
    namespace core {
        class FuzzySet {
            +membershipFunction()
        }
        class FuzzyVariable {
            +name: String
            +fuzzySets: List~FuzzySet~
        }
        class Fuzzifier {
            +fuzzify()
        }
        class Rule {
            +antecedents: List~Antecedent~
            +consequents: List~Consequent~
        }
        class Antecedent {
            +variable: FuzzyVariable
            +fuzzySet: FuzzySet
            +operator: Operator
        }
        class Operator {
            <<Enumeration>>
            +AND
            +OR
            +NONE
        }
    }

    %% Consequents hierarchy
    namespace consequents {
        class Consequent {
            <<Abstract>>
            +evaluate()
        }
        class MamdanniConsequent {
            +variable: FuzzyVariable
            +fuzzySet: FuzzySet
        }
        class SugenoConsequent {
            +coefficients: List~Double~
        }
    }

    %% Operators hierarchy
    namespace operators {
        class FuzzyOperators {
            <<Interface>>
            +and()
            +or()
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

    %% Inference engine hierarchy
    namespace engine {
        class InferenceEngine {
            <<Interface>>
            +evaluate()
        }
        class MamdaniInferenceEngine {
            +evaluate()
        }
        class SugenoInferenceEngine {
            +evaluate()
        }
    }

    %% Defuzzification hierarchy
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

    %% Main controller and use case
    namespace main {
        class FuzzyLogicEvaluator {
            +create()
            +createSugeno()
            +edit()
            +enable()
            +disable()
            +setVariables()
            +createAllRules()
            +evaluate()
            +getVariable()
            +getFuzzySet()
        }
        class DepressionTest {
        }
    }

    %% Inheritance relationships
    Consequent <|-- MamdanniConsequent
    Consequent <|-- SugenoConsequent
    FuzzyOperators <|.. StandardFuzzyOperators
    FuzzyOperators <|.. ProductFuzzyOperators
    InferenceEngine <|.. MamdaniInferenceEngine
    InferenceEngine <|.. SugenoInferenceEngine
    Defuzzifier <|.. WeightedAvgDefuzzifier
    Defuzzifier <|.. MeanMaxDefuzzifier

    %% Usage dependencies
    MamdanniConsequent ..> FuzzyVariable : uses
    MamdanniConsequent ..> FuzzySet : uses
    WeightedAvgDefuzzifier ..> FuzzyVariable : uses
    MeanMaxDefuzzifier ..> FuzzyVariable : uses
    MamdaniInferenceEngine ..> StandardFuzzyOperators : uses
    MamdaniInferenceEngine ..> FuzzyOperators : uses
    SugenoInferenceEngine ..> StandardFuzzyOperators : uses
    SugenoInferenceEngine ..> FuzzyOperators : uses

    %% Association relationships
    FuzzyVariable "1" *-- "*" FuzzySet : contains
    Rule "1" *-- "*" Antecedent : has
    Rule "1" *-- "*" Consequent : has
    Antecedent "1" -- "1" FuzzyVariable : references
    Antecedent "1" -- "1" FuzzySet : references
    Antecedent "1" -- "1" Operator : uses
```

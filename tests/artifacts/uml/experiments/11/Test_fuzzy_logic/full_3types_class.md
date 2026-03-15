<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace core {
        class FuzzySet {
            +getMembershipValue(x: double): double
            +getShape(): String
        }
        class FuzzyVariable {
            +getFuzzySetByName(name: String): FuzzySet
            +getFuzzySets(): List~FuzzySet~
        }
        class Fuzzifier {
            +fuzzify(inputs: Map~String, Double~): Map~String, Map~String, Double~~
        }
        class Rule {
            -antecedents: List~Antecedent~
            -consequent: Consequent
            +evaluate(...): double
        }
        class Antecedent {
            -variable: String
            -fuzzySet: String
            -operator: Operator
        }
        class Operator {
            <<Enumeration>>
            AND
            OR
            NONE
        }
    }

    namespace consequents {
        class Consequent {
            <<Abstract>>
            +calculate(...): double
        }
        class MamdanniConsequent {
            -outputVariable: FuzzyVariable
            -outputSet: FuzzySet
        }
        class SugenoConsequent {
            -coefficients: List~Double~
        }
    }

    namespace engine {
        class InferenceEngine {
            <<Interface>>
            +evaluate(rules: List~Rule~, inputs: Map~String, Double~): Map~String, Double~
        }
        class MamdaniInferenceEngine {
            -operators: FuzzyOperators
        }
        class SugenoInferenceEngine {
            -operators: FuzzyOperators
        }
    }

    namespace operators {
        class FuzzyOperators {
            <<Interface>>
            +and(a: double, b: double): double
            +or(a: double, b: double): double
        }
        class StandardFuzzyOperators {
            +and(a: double, b: double): double
            +or(a: double, b: double): double
        }
        class ProductFuzzyOperators {
            +and(a: double, b: double): double
            +or(a: double, b: double): double
        }
    }

    namespace defuzzification {
        class Defuzzifier {
            <<Interface>>
            +defuzzify(variable: FuzzyVariable, aggregatedSet: Map~String, Double~): double
        }
        class WeightedAvgDefuzzifier {
            +defuzzify(variable: FuzzyVariable, aggregatedSet: Map~String, Double~): double
        }
        class MeanMaxDefuzzifier {
            +defuzzify(variable: FuzzyVariable, aggregatedSet: Map~String, Double~): double
        }
    }

    namespace app {
        class FuzzyLogicEvaluator {
            -variables: Map~String, FuzzyVariable~
            -rules: List~Rule~
            +setVariables(variables: List~FuzzyVariable~): void
            +create(ruleDefinition: String): void
            +createSugeno(ruleDefinition: String): void
            +evaluate(inputs: Map~String, Double~): Map~String, Double~
            +edit(ruleId: int, newDefinition: String): void
            +enable(ruleId: int): void
            +disable(ruleId: int): void
        }
        class DepressionTest {
            +run(): void
        }
    }

    %% Inheritance/Implementation Relationships
    Consequent <|-- MamdanniConsequent
    Consequent <|-- SugenoConsequent
    InferenceEngine <|.. MamdaniInferenceEngine
    InferenceEngine <|.. SugenoInferenceEngine
    FuzzyOperators <|.. StandardFuzzyOperators
    FuzzyOperators <|.. ProductFuzzyOperators
    Defuzzifier <|.. WeightedAvgDefuzzifier
    Defuzzifier <|.. MeanMaxDefuzzifier

    %% Composition/Aggregation Relationships
    Rule "1" *-- "1..*" Antecedent : contains
    Rule "1" *-- "1" Consequent : has
    Antecedent "1" --> "1" Operator : uses

    %% Usage Dependencies
    MamdanniConsequent ..> FuzzyVariable : uses
    MamdanniConsequent ..> FuzzySet : uses
    MamdaniInferenceEngine ..> FuzzyOperators : uses
    SugenoInferenceEngine ..> FuzzyOperators : uses
    WeightedAvgDefuzzifier ..> FuzzyVariable : uses
    MeanMaxDefuzzifier ..> FuzzyVariable : uses
    FuzzyLogicEvaluator ..> Rule : manages
    FuzzyLogicEvaluator ..> FuzzyVariable : manages
```

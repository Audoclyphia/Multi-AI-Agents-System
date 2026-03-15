<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace core {
        class FuzzySet {
            +getMembership(double x) double
        }
        class FuzzyVariable {
            +getFuzzySet(String name) FuzzySet
        }
        class Fuzzifier {
            +fuzzify(Map~String, Double~ inputs) Map~String, Map~String, Double~~
        }
        class Rule {
            +antecedents: List~Antecedent~
            +consequent: Consequent
        }
        class Antecedent {
            +variable: String
            +fuzzySet: String
            +operator: Operator
        }
        class Operator {
            <<Enumeration>>
        }
    }

    namespace consequents {
        class Consequent {
            <<Abstract>>
            +getOutput() double
        }
        class MamdanniConsequent {
            +variable: FuzzyVariable
            +set: FuzzySet
        }
        class SugenoConsequent {
            +coefficients: double[]
        }
    }

    namespace defuzzification {
        class Defuzzifier {
            <<Interface>>
            +defuzzify(FuzzyVariable var) double
        }
        class WeightedAvgDefuzzifier {
            +defuzzify(FuzzyVariable var) double
        }
        class MeanMaxDefuzzifier {
            +defuzzify(FuzzyVariable var) double
        }
    }

    namespace operators {
        class FuzzyOperators {
            <<Interface>>
            +and(double a, double b) double
            +or(double a, double b) double
        }
        class StandardFuzzyOperators {
            +and(double a, double b) double
            +or(double a, double b) double
        }
        class ProductFuzzyOperators {
            +and(double a, double b) double
            +or(double a, double b) double
        }
    }

    namespace engine {
        class InferenceEngine {
            <<Interface>>
            +evaluate(List~Rule~ rules, Map~String, Double~ inputs) double
        }
        class MamdaniInferenceEngine {
            +evaluate(List~Rule~ rules, Map~String, Double~ inputs) double
        }
        class SugenoInferenceEngine {
            +evaluate(List~Rule~ rules, Map~String, Double~ inputs) double
        }
    }

    namespace usecases {
        class DepressionTest {
            +run() void
        }
    }

    class FuzzyLogicEvaluator {
        +create(String ruleString) Rule
        +createSugeno(String ruleString) Rule
        +edit(int ruleId, String newRule) void
        +enable(int ruleId) void
        +disable(int ruleId) void
        +setVariables(List~FuzzyVariable~ vars) void
        +createAllRules(String filename) List~Rule~
        +evaluate(Map~String, Double~ inputs) double
        +getVariable(String name) FuzzyVariable
        +getFuzzySet(String varName, String setName) FuzzySet
    }

    %% Inheritance/Implementation Relationships
    Consequent <|-- MamdanniConsequent
    Consequent <|-- SugenoConsequent
    Defuzzifier <|.. WeightedAvgDefuzzifier
    Defuzzifier <|.. MeanMaxDefuzzifier
    FuzzyOperators <|.. StandardFuzzyOperators
    FuzzyOperators <|.. ProductFuzzyOperators
    InferenceEngine <|.. MamdaniInferenceEngine
    InferenceEngine <|.. SugenoInferenceEngine

    %% Usage Dependencies
    MamdanniConsequent ..> FuzzyVariable : uses
    MamdanniConsequent ..> FuzzySet : uses
    WeightedAvgDefuzzifier ..> FuzzyVariable : uses
    MeanMaxDefuzzifier ..> FuzzyVariable : uses
    MamdaniInferenceEngine ..> StandardFuzzyOperators : uses
    MamdaniInferenceEngine ..> FuzzyOperators : uses
    SugenoInferenceEngine ..> StandardFuzzyOperators : uses
    SugenoInferenceEngine ..> FuzzyOperators : uses
    FuzzyLogicEvaluator ..> Rule : manages
    FuzzyLogicEvaluator ..> FuzzyVariable : manages
    FuzzyLogicEvaluator ..> FuzzySet : queries
    DepressionTest ..> FuzzyLogicEvaluator : uses

    %% Composition/Aggregation
    Rule "1" *-- "0..*" Antecedent : contains
    Rule "1" *-- "1" Consequent : contains
```

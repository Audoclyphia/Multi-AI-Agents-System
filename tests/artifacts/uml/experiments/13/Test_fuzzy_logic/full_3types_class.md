<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    %% Core fuzzy logic entities
    namespace core {
        class FuzzySet {
            -String name
            -double a
            -double b
            -double c
            -double d
            +getMembershipDegree(double x) double
            +getCentroid() double
        }

        class FuzzyVariable {
            -String name
            -double min
            -double max
            -List~FuzzySet~ fuzzySets
            +getFuzzySet(String name) FuzzySet
        }

        class Fuzzifier {
            +fuzzify(List~FuzzyVariable~ inputs, Map~String, Double~ crispInputs) Map~String, Map~String, Double~~
        }

        class Rule {
            -List~Antecedent~ antecedents
            -Consequent consequent
            -boolean enabled
            +evaluate(Map~String, Map~String, Double~~ fuzzifiedInputs) double
        }

        class Antecedent {
            -String variableName
            -String fuzzySetName
            -Operator operator
        }

        class Operator {
            <<Enumeration>>
            AND
            OR
            NONE
        }
    }

    %% Inference engine and operators
    namespace engine {
        class InferenceEngine {
            <<Interface>>
            +evaluate(List~Rule~ rules, Map~String, Map~String, Double~~ fuzzifiedInputs) Map~String, Double~
        }

        class MamdaniInferenceEngine {
            -FuzzyOperators operators
            +evaluate(List~Rule~ rules, Map~String, Map~String, Double~~ fuzzifiedInputs) Map~String, Double~
        }

        class SugenoInferenceEngine {
            -FuzzyOperators operators
            +evaluate(List~Rule~ rules, Map~String, Map~String, Double~~ fuzzifiedInputs) Map~String, Double~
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

    %% Consequents
    namespace consequents {
        class Consequent {
            <<Abstract>>
            -String outputVariableName
            +getCrispOutput(Map~String, Double~ inputs) double*
        }

        class MamdanniConsequent {
            -FuzzyVariable outputVariable
            -FuzzySet outputFuzzySet
            +getCrispOutput(Map~String, Double~ inputs) double
        }

        class SugenoConsequent {
            -Map~String, Double~ coefficients
            +getCrispOutput(Map~String, Double~ inputs) double
        }
    }

    %% Defuzzification
    namespace defuzzification {
        class Defuzzifier {
            <<Interface>>
            +defuzzify(FuzzyVariable outputVariable, Map~String, Double~ aggregatedOutput) double
        }

        class WeightedAvgDefuzzifier {
            +defuzzify(FuzzyVariable outputVariable, Map~String, Double~ aggregatedOutput) double
        }

        class MeanMaxDefuzzifier {
            +defuzzify(FuzzyVariable outputVariable, Map~String, Double~ aggregatedOutput) double
        }
    }

    %% Main controller and application
    namespace main {
        class FuzzyLogicEvaluator {
            -Map~String, FuzzyVariable~ variables
            -List~Rule~ rules
            +setVariables(List~FuzzyVariable~ variables) void
            +create(String ruleString) void
            +createSugeno(String ruleString) void
            +evaluate(Map~String, Double~ inputs) Map~String, Double~
            +getVariable(String name) FuzzyVariable
        }

        class DepressionTest {
            +run() void
        }
    }

    %% Inheritance relationships
    Consequent <|-- MamdanniConsequent
    Consequent <|-- SugenoConsequent
    InferenceEngine <|.. MamdaniInferenceEngine
    InferenceEngine <|.. SugenoInferenceEngine
    FuzzyOperators <|.. StandardFuzzyOperators
    FuzzyOperators <|.. ProductFuzzyOperators
    Defuzzifier <|.. WeightedAvgDefuzzifier
    Defuzzifier <|.. MeanMaxDefuzzifier

    %% Composition and usage relationships
    Rule "1" *-- "*" Antecedent : contains
    Rule "1" *-- "1" Consequent : has
    FuzzyVariable "1" *-- "*" FuzzySet : contains
    MamdanniConsequent --> FuzzyVariable : uses
    MamdanniConsequent --> FuzzySet : uses
    WeightedAvgDefuzzifier --> FuzzyVariable : uses
    MeanMaxDefuzzifier --> FuzzyVariable : uses
    MamdaniInferenceEngine --> FuzzyOperators : uses
    SugenoInferenceEngine --> FuzzyOperators : uses
    DepressionTest ..> FuzzyLogicEvaluator : uses
```

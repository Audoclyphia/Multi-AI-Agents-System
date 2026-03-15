<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace consequents {
        class Consequent {
            <<Abstract>>
            +getCrispOutput() double
        }
        class MamdanniConsequent {
            -outputVariable: FuzzyVariable
            -outputSet: FuzzySet
            +getCrispOutput() double
        }
        class SugenoConsequent {
            -coefficients: List~Double~
            +getCrispOutput(Map~String, Double~) double
        }
    }

    namespace defuzzification {
        class Defuzzifier {
            <<Interface>>
            +defuzzify(FuzzyVariable) double
        }
        class MeanMaxDefuzzifier {
            +defuzzify(FuzzyVariable) double
        }
        class WeightedAvgDefuzzifier {
            +defuzzify(FuzzyVariable) double
        }
    }

    namespace engine {
        class InferenceEngine {
            <<Interface>>
            +evaluate(List~Rule~, Map~String, Double~) Map~String, Double~
        }
        class MamdaniInferenceEngine {
            -operators: FuzzyOperators
            +evaluate(List~Rule~, Map~String, Double~) Map~String, Double~
        }
        class SugenoInferenceEngine {
            -operators: FuzzyOperators
            +evaluate(List~Rule~, Map~String, Double~) Map~String, Double~
        }
    }

    namespace operators {
        class FuzzyOperators {
            <<Interface>>
            +and(double, double) double
            +or(double, double) double
        }
        class StandardFuzzyOperators {
            +and(double, double) double
            +or(double, double) double
        }
        class ProductFuzzyOperators {
            +and(double, double) double
            +or(double, double) double
        }
    }

    namespace core {
        class FuzzySet {
            +getName() String
        }
        class FuzzyVariable {
            +getName() String
            +getFuzzySet(String) FuzzySet
        }
        class Fuzzifier {
            +fuzzify(Map~String, Double~, List~FuzzyVariable~) Map~String, Map~String, Double~~
        }
        class Rule {
            -antecedents: List~Antecedent~
            -consequents: List~Consequent~
            +evaluate(Map~String, Map~String, Double~~, FuzzyOperators) double
        }
        class Antecedent {
            -variableName: String
            -fuzzySetName: String
            -operator: Operator
        }
        class Operator {
            <<Enumeration>>
            AND
            OR
            NONE
        }
    }

    namespace application {
        class FuzzyLogicEvaluator {
            -variables: Map~String, FuzzyVariable~
            +setVariables(List~FuzzyVariable~) void
            +create(String) Rule
            +createSugeno(String) Rule
            +evaluate() Map~String, Double~
            +getVariable(String) FuzzyVariable
            +getFuzzySet(String, String) FuzzySet
        }
        class DepressionTest {
            +runTest() void
        }
    }

    MamdanniConsequent --|> Consequent
    SugenoConsequent --|> Consequent
    MeanMaxDefuzzifier ..|> Defuzzifier
    WeightedAvgDefuzzifier ..|> Defuzzifier
    MamdaniInferenceEngine ..|> InferenceEngine
    SugenoInferenceEngine ..|> InferenceEngine
    StandardFuzzyOperators ..|> FuzzyOperators
    ProductFuzzyOperators ..|> FuzzyOperators

    MamdaniInferenceEngine ..> FuzzyOperators
    SugenoInferenceEngine ..> FuzzyOperators
    MamdanniConsequent --> FuzzySet
    MamdanniConsequent --> FuzzyVariable
    MeanMaxDefuzzifier --> FuzzyVariable
    WeightedAvgDefuzzifier --> FuzzyVariable
    Rule --> Antecedent
    Rule --> Consequent
    Fuzzifier --> FuzzyVariable
    FuzzyLogicEvaluator --> FuzzyVariable
    FuzzyLogicEvaluator --> Rule
    DepressionTest --> FuzzyLogicEvaluator
```

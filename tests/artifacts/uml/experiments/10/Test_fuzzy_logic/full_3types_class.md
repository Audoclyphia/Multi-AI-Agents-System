<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    %% Core fuzzy logic components
    namespace core {
        class FuzzySet {
            <<Abstract>>
            +getMembership(x#58; double)#58; double
        }
        class FuzzyVariable {
            +addFuzzySet(fuzzySet#58; FuzzySet)#58; void
        }
        class Rule {
            -antecedents#58; List~Antecedent~
            -consequents#58; List~Consequent~
        }
        class Antecedent {
            +variable#58; FuzzyVariable
            +fuzzySet#58; FuzzySet
        }
        class Operator {
            <<Enumeration>>
            AND
            OR
            NONE
        }
        class Fuzzifier {
            +fuzzify(inputs#58; Map~String,Double~)#58; Map~FuzzyVariable,Map~FuzzySet,Double~~
        }
    }

    %% Rule consequents hierarchy
    namespace consequents {
        class Consequent {
            <<Abstract>>
            +getCrispValue(inputs#58; Map~String,Double~)#58; double
        }
        class MamdaniConsequent {
            +variable#58; FuzzyVariable
            +fuzzySet#58; FuzzySet
        }
        class SugenoConsequent {
            +coefficients#58; Map~String,Double~
        }
    }

    %% Inference engines
    namespace engine {
        class InferenceEngine {
            <<Interface>>
            +evaluate(rules#58; List~Rule~, inputs#58; Map~String,Double~)#58; Map~String,Double~
        }
        class MamdaniInferenceEngine {
            +evaluate(rules#58; List~Rule~, inputs#58; Map~String,Double~)#58; Map~String,Double~
        }
        class SugenoInferenceEngine {
            +evaluate(rules#58; List~Rule~, inputs#58; Map~String,Double~)#58; Map~String,Double~
        }
    }

    %% Fuzzy operators
    namespace operators {
        class FuzzyOperators {
            <<Interface>>
            +and(a#58; double, b#58; double)#58; double
            +or(a#58; double, b#58; double)#58; double
        }
        class StandardFuzzyOperators {
            +and(a#58; double, b#58; double)#58; double
            +or(a#58; double, b#58; double)#58; double
        }
        class ProductFuzzyOperators {
            +and(a#58; double, b#58; double)#58; double
            +or(a#58; double, b#58; double)#58; double
        }
    }

    %% Defuzzification
    namespace defuzzification {
        class Defuzzifier {
            <<Interface>>
            +defuzzify(variable#58; FuzzyVariable, aggregatedSets#58; Map~FuzzySet,Double~)#58; double
        }
        class WeightedAvgDefuzzifier {
            +defuzzify(variable#58; FuzzyVariable, aggregatedSets#58; Map~FuzzySet,Double~)#58; double
        }
        class MeanMaxDefuzzifier {
            +defuzzify(variable#58; FuzzyVariable, aggregatedSets#58; Map~FuzzySet,Double~)#58; double
        }
    }

    %% Main controller
    namespace evaluator {
        class FuzzyLogicEvaluator {
            +create(rules#58; String)#58; void
            +createSugeno(rules#58; String)#58; void
            +edit(ruleId#58; int, newRule#58; String)#58; void
            +enable(ruleId#58; int)#58; void
            +disable(ruleId#58; int)#58; void
            +setVariables(variables#58; List~FuzzyVariable~)#58; void
            +evaluate(inputs#58; Map~String,Double~)#58; Map~String,Double~
            +getVariable(name#58; String)#58; FuzzyVariable
            +getFuzzySet(variable#58; String, setName#58; String)#58; FuzzySet
        }
    }

    %% Use case application
    namespace usecases {
        class DepressionTest {
            +runTest()#58; void
        }
    }

    %% Inheritance relationships
    Consequent <|-- MamdaniConsequent
    Consequent <|-- SugenoConsequent
    InferenceEngine <|.. MamdaniInferenceEngine
    InferenceEngine <|.. SugenoInferenceEngine
    FuzzyOperators <|.. StandardFuzzyOperators
    FuzzyOperators <|.. ProductFuzzyOperators
    Defuzzifier <|.. WeightedAvgDefuzzifier
    Defuzzifier <|.. MeanMaxDefuzzifier

    %% Association relationships
    Rule "1" *-- "0..*" Antecedent : contains
    Rule "1" *-- "0..*" Consequent : contains
    Antecedent --> FuzzyVariable : references
    Antecedent --> FuzzySet : references
    MamdaniConsequent --> FuzzyVariable : references
    MamdaniConsequent --> FuzzySet : references
    MamdaniInferenceEngine ..> StandardFuzzyOperators : uses
    SugenoInferenceEngine ..> StandardFuzzyOperators : uses
    WeightedAvgDefuzzifier ..> FuzzyVariable : uses
    MeanMaxDefuzzifier ..> FuzzyVariable : uses
    FuzzyLogicEvaluator ..> FuzzyVariable : manages
    FuzzyLogicEvaluator ..> Rule : manages
    DepressionTest ..> FuzzyLogicEvaluator : uses

    %% Force peer implementations onto same rows
    MamdaniConsequent ~~ SugenoConsequent
    MamdaniInferenceEngine ~~ SugenoInferenceEngine
    StandardFuzzyOperators ~~ ProductFuzzyOperators
    WeightedAvgDefuzzifier ~~ MeanMaxDefuzzifier
```

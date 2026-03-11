<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace fcai_sclibrary_fuzzyLogic {
        class FuzzyLogicEvaluator {
            <<Class>>
            +create(rule: String): Rule
            +createSugeno(rule: String): Rule
            +edit(ruleId: int, newRule: String): void
            +getFuzzyVariable(name: String): FuzzyVariable
            +evaluate(inputs: Map~FuzzyVariable,Double~): Map~String,Double~
        }
    }

    namespace fcai_sclibrary_fuzzyLogic_core {
        class Rule {
            <<Class>>
            +antecedents: List~Antecedent~
            +consequent: Consequent
            +evaluate(): double
        }
        class FuzzyVariable {
            <<Class>>
            +name: String
            +fuzzySets: List~FuzzySet~
            +addFuzzySet(set: FuzzySet): void
        }
        class FuzzySet {
            <<Class>>
            +name: String
            +indices: List~Double~
            +value: double
            +setIndices(points: List~Double~): void
        }
        class Fuzzifier {
            <<Class>>
            +fuzzify(inputs: Map~FuzzyVariable,Double~): Map~FuzzyVariable,Double~
            +calcMembership(fuzzySet: FuzzySet, x: double): double
        }
    }

    namespace fcai_sclibrary_fuzzyLogic_core_consequents {
        class Consequent {
            <<Abstract>>
            +variableName: String
            +print()
        }
        class MamdanniConsequent {
            <<Class>>
            +outputVariable: FuzzyVariable
            +outputSet: FuzzySet
            +print()
        }
        class SugenoConsequent {
            <<Class>>
            +coefficients: List~Double~
            +constant: double
            +print()
        }
    }

    namespace fcai_sclibrary_fuzzyLogic_core_defuzzification {
        class Defuzzifier {
            <<Interface>>
            +defuzzify(outputVariable: FuzzyVariable): double
        }
        class MeanMaxDefuzzifier {
            <<Class>>
            +defuzzify(outputVariable: FuzzyVariable): double
        }
        class WeightedAvgDefuzzifier {
            <<Class>>
            +defuzzify(outputVariable: FuzzyVariable): double
        }
    }

    namespace fcai_sclibrary_fuzzyLogic_core_engine {
        class InferenceEngine {
            <<Interface>>
            +addRule(rule: Rule): void
            +setDefuzzifier(defuzzifier: Defuzzifier): void
            +infer(inputs: Map~FuzzyVariable,Double~): Map~String,Double~
        }
        class MamdaniInferenceEngine {
            <<Class>>
            +addRule(rule: Rule): void
            +setDefuzzifier(defuzzifier: Defuzzifier): void
            +infer(inputs: Map~FuzzyVariable,Double~): Map~String,Double~
        }
        class SugenoInferenceEngine {
            <<Class>>
            +addRule(rule: Rule): void
            +setDefuzzifier(defuzzifier: Defuzzifier): void
            +infer(inputs: Map~FuzzyVariable,Double~): Map~String,Double~
        }
    }

    namespace fcai_sclibrary_fuzzyLogic_core_operators {
        class FuzzyOperators {
            <<Interface>>
            +and(a: double, b: double): double
            +or(a: double, b: double): double
        }
        class StandardFuzzyOperators {
            <<Class>>
            +and(a: double, b: double): double
            +or(a: double, b: double): double
        }
        class ProductFuzzyOperators {
            <<Class>>
            +and(a: double, b: double): double
            +or(a: double, b: double): double
        }
    }

    namespace fcai_sclibrary_usecases_MADRSdepressionTest {
        class DepressionTest {
            <<Class>>
            +main(args: String[]): void
            +createInput(name: String): FuzzyVariable
            +createOutput(name: String, range: int): FuzzyVariable
            +createSet(name: String, points: List~Double~): FuzzySet
            +inputRule(): String
        }
    }

    %% Relationships - Outside namespaces
    FuzzyLogicEvaluator --> Fuzzifier : uses
    FuzzyLogicEvaluator --> InferenceEngine : delegates
    FuzzyLogicEvaluator --> Rule : creates
    FuzzyLogicEvaluator --> FuzzyVariable : manages

    Rule --> Antecedent : contains
    Rule --> Consequent : has
    Rule --> FuzzyVariable : references
    Rule --> FuzzySet : references

    Fuzzifier --> FuzzySet : calculates membership for
    Fuzzifier --> FuzzyVariable : processes

    Consequent <|-- MamdanniConsequent
    Consequent <|-- SugenoConsequent

    Defuzzifier <|.. MeanMaxDefuzzifier
    Defuzzifier <|.. WeightedAvgDefuzzifier

    InferenceEngine <|.. MamdaniInferenceEngine
    InferenceEngine <|.. SugenoInferenceEngine

    FuzzyOperators <|.. StandardFuzzyOperators
    FuzzyOperators <|.. ProductFuzzyOperators

    MamdaniInferenceEngine --> Defuzzifier : requires
    SugenoInferenceEngine --> Defuzzifier : requires

    DepressionTest --> FuzzyLogicEvaluator : uses
    DepressionTest --> FuzzyVariable : creates
    DepressionTest --> FuzzySet : creates
    DepressionTest --> Rule : provides input to
```

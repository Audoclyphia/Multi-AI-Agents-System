<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    %% Entry-point and core orchestration classes
    namespace fcai_sclibrary_fuzzyLogic {
        class FuzzyLogicEvaluator {
            <<Class>>
            +create(ruleStr: String): Rule
            +createSugeno(ruleStr: String): Rule
            +edit(oldRule: String, newRule: String): void
            +evaluate(inputs: Map<FuzzyVariable,Double>): Map<String,Double>
            +getVariable(name: String): FuzzyVariable
            +setInferenceEngine(engine: InferenceEngine): void
        }
    }

    namespace fcai_sclibrary_usecases_MADRSdepressionTest {
        class DepressionTest {
            <<Class>>
            +main(args: String[]): void
            +InputRule(): String
            +createInput(name: String): FuzzyVariable
            +createOutput(name: String, max: int): FuzzyVariable
            +createSet(var: FuzzyVariable, name: String, a: double, b: double, c: double, d: double): void
        }
    }

    %% Inference engines and core interfaces
    namespace fcai_sclibrary_fuzzyLogic_core_engine {
        class InferenceEngine {
            <<Interface>>
            +evaluate(rules: List<Rule>, inputs: Map<FuzzyVariable,Double>): Map<String,Double>
        }

        class MamdaniInferenceEngine {
            <<Class>>
            +evaluate(rules: List<Rule>, inputs: Map<FuzzyVariable,Double>): Map<String,Double>
        }

        class SugenoInferenceEngine {
            <<Class>>
            +evaluate(rules: List<Rule>, inputs: Map<FuzzyVariable,Double>): Map<String,Double>
        }
    }

    %% Defuzzification components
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

    %% Rule and consequent hierarchy
    namespace fcai_sclibrary_fuzzyLogic_core_consequents {
        class Consequent {
            <<Abstract>>
            -variableName: String
            +getVariableName(): String
            +setVariableName(name: String): void
            +print(): void
        }

        class MamdanniConsequent {
            <<Class>>
            +print(): void
        }

        class SugenoConsequent {
            <<Class>>
            +print(): void
        }
    }

    %% Core data structures
    namespace fcai_sclibrary_fuzzyLogic_core {
        class Rule {
            <<Class>>
            -antecedents: List<Antecedent>
            -consequent: Consequent
            +getAntecedents(): List<Antecedent>
            +getConsequent(): Consequent
        }

        class FuzzyVariable {
            <<Class>>
            -name: String
            -fuzzySets: List<FuzzySet>
            +getName(): String
            +getFuzzySets(): List<FuzzySet>
        }

        class FuzzySet {
            <<Class>>
            -name: String
            -indices: List<Double>
            -value: double
            +getName(): String
            +getValue(): double
            +setValue(val: double): void
            +getIndices(): List<Double>
        }

        class Fuzzifier {
            <<Class>>
            +Fuzzify(inputs: Map<FuzzyVariable,Double>): void
            +calcMembership(fuzzySet: FuzzySet, x: double): double
        }

        class FuzzyOperators {
            <<Interface>>
            +and(a: double, b: double): double
            +or(a: double, b: double): double
        }

        class Antecedent {
            <<Class>>
            +getFuzzySet(): FuzzySet
            +getVariable(): FuzzyVariable
        }
    }

    namespace fcai_sclibrary_fuzzyLogic_core_operators {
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

    %% Relationships - outside namespaces
    FuzzyLogicEvaluator --> Fuzzifier : uses
    FuzzyLogicEvaluator --> InferenceEngine : delegates
    FuzzyLogicEvaluator --> Rule : creates/manages
    FuzzyLogicEvaluator --> FuzzyVariable : retrieves

    DepressionTest --> FuzzyLogicEvaluator : initializes/uses
    DepressionTest --> FuzzyVariable : creates
    DepressionTest --> FuzzySet : creates

    InferenceEngine <|.. MamdaniInferenceEngine
    InferenceEngine <|.. SugenoInferenceEngine

    Defuzzifier <|.. MeanMaxDefuzzifier
    Defuzzifier <|.. WeightedAvgDefuzzifier

    Consequent <|-- MamdanniConsequent
    Consequent <|-- SugenoConsequent

    FuzzyOperators <|.. StandardFuzzyOperators
    FuzzyOperators <|.. ProductFuzzyOperators

    Rule --> Antecedent : contains
    Rule --> Consequent : contains
    FuzzyVariable --> FuzzySet : contains
    MamdaniInferenceEngine --> Defuzzifier : uses
    SugenoInferenceEngine --> Defuzzifier : uses
```

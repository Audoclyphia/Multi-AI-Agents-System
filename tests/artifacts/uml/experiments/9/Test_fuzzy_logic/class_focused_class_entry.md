<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace evaluator {
        class FuzzyLogicEvaluator {
            -rules: List~Rule~
            -variables: List~FuzzyVariable~
            -variableMap: Map~String,FuzzyVariable~
            -operators: FuzzyOperators
            -fuzzifier: Fuzzifier
            -inferenceEngine: InferenceEngine
            -defuzzifier: Defuzzifier
            +create(rule: String): void
            +createSugeno(rule: String): void
            +edit(id: int, rule: String): void
            +enable(id: int): void
            +disable(id: int): void
            +setVariables(variables: List~FuzzyVariable~): void
            +createAllRules(filePath: String): void
            +evaluate(inputs: Map~FuzzyVariable,Double~): Map~String,Double~
            +getVariable(name: String): FuzzyVariable
            +getFuzzySet(varName: String, setName: String): FuzzySet
        }
    }

    namespace engine {
        class InferenceEngine {
            <<Interface>>
            +evaluate(levelsOfMembership: List~FuzzyVariable~): Object
            +setRules(rules: List~Rule~): void
            +setFuzzyOperators(fuzzyOperators: FuzzyOperators): void
        }

        class MamdaniInferenceEngine {
            -fuzzyOperators: FuzzyOperators
            -rules: List~Rule~
            +evaluate(levelsOfMembership: List~FuzzyVariable~): List~FuzzyVariable~
        }

        class SugenoInferenceEngine {
            +evaluate(levelsOfMembership: List~FuzzyVariable~): Object
        }
    }

    namespace core {
        class FuzzyVariable {
            -fuzzySets: List~FuzzySet~
            -name: String
        }

        class FuzzySet {
            -type: String
            -name: String
            -indices: List~Double~
            -value: Double
        }

        class Rule {
            <<Generic>>
            ~T extends Consequent~
            -string: String
            -antecedents: List~Antecedent~
            -consequences: List~T~
            -enabled: boolean
            +Rule(antecedents: List~Antecedent~, consequences: List~T~)
        }

        class Antecedent {
            -var: FuzzyVariable
            -outSet: FuzzySet
            -op: Operator
        }

        class Operator {
            <<Enumeration>>
            AND
            OR
            NONE
        }

        class Fuzzifier {
            +Fuzzifier()
            +Fuzzify(inputs: Map~FuzzyVariable,Double~): void
            -calcMembership(fuzzySet: FuzzySet, x: double): double
        }
    }

    namespace consequents {
        class Consequent {
            <<Abstract>>
            -variableName: String
            +print()*
        }

        class MamdaniConsequent {
            -var: FuzzyVariable
            -outSet: FuzzySet
            +MamdaniConsequent(var: FuzzyVariable, outSet: FuzzySet)
            +print(): void
        }

        class SugenoConsequent {
            -coefficients: Map~String,Double~
            -constant: Double
            +SugenoConsequent(variableName: String, coefficients: Map~String,Double~, constant: Double)
            +calculateZ(crispInputs: Map~String,Double~): double
            +print(): void
        }
    }

    namespace operators {
        class FuzzyOperators {
            <<Interface>>
            +AND(a: double, b: double): double
            +OR(a: double, b: double): double
        }

        class StandardFuzzyOperators {
            +AND(a: double, b: double): double
            +OR(a: double, b: double): double
        }

        class ProductFuzzyOperators {
            +AND(a: double, b: double): double
            +OR(a: double, b: double): double
        }
    }

    namespace defuzzification {
        class Defuzzifier {
            <<Interface>>
            +defuzzify(outputVariable: FuzzyVariable): double
        }

        class WeightedAvgDefuzzifier {
            +defuzzify(outputVariable: FuzzyVariable): double
        }

        class MeanMaxDefuzzifier {
            +defuzzify(outputVariable: FuzzyVariable): double
        }
    }

    namespace usecase {
        class DepressionTest {
            +main(args: String[]): void
            +InputRule(): String
            +createInput(name: String): FuzzyVariable
            +createOutput(name: String, range: int): FuzzyVariable
            +createSet(name: String, type: String, points: List~Double~): FuzzySet
        }
    }

    MamdaniInferenceEngine ..|> InferenceEngine
    SugenoInferenceEngine ..|> InferenceEngine

    MamdaniConsequent --|> Consequent
    SugenoConsequent --|> Consequent

    StandardFuzzyOperators ..|> FuzzyOperators
    ProductFuzzyOperators ..|> FuzzyOperators

    WeightedAvgDefuzzifier ..|> Defuzzifier
    MeanMaxDefuzzifier ..|> Defuzzifier

    FuzzyLogicEvaluator --> InferenceEngine
    FuzzyLogicEvaluator --> FuzzyOperators
    FuzzyLogicEvaluator --> Fuzzifier
    FuzzyLogicEvaluator --> Defuzzifier
    FuzzyLogicEvaluator --> Rule
    FuzzyLogicEvaluator --> FuzzyVariable

    Rule --> Antecedent
    Rule --> Consequent
    Antecedent --> FuzzyVariable
    Antecedent --> FuzzySet
    Antecedent --> Operator

    MamdaniConsequent --> FuzzyVariable
    MamdaniConsequent --> FuzzySet

    DepressionTest --> FuzzyLogicEvaluator
    DepressionTest --> FuzzyVariable

    MamdaniInferenceEngine ~~ SugenoInferenceEngine
    MamdaniConsequent ~~ SugenoConsequent
    StandardFuzzyOperators ~~ ProductFuzzyOperators
    WeightedAvgDefuzzifier ~~ MeanMaxDefuzzifier
```

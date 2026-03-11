<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace core {
        class FuzzySet {
            -String type
            -String name
            -List~Double~ indices
            -Double value
        }
        class FuzzyVariable {
            -List~FuzzySet~ fuzzySets
            -String name
        }
        class Rule {
            -String string
            -List~Antecedent~ antecedents
            -List~Consequent~ consequences
            -boolean enabled
            +Rule(List~Antecedent~, List~Consequent~)
        }
        class Fuzzifier {
            +Fuzzify(Map~FuzzyVariable, Double~)
            +calcMembership(FuzzySet, double) : double
        }
        class Antecedent {
            -FuzzyVariable var
            -FuzzySet outSet
            -Operator op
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
            -String variableName
            +print()*
        }
        class MamdanniConsequent {
            -FuzzyVariable var
            -FuzzySet outSet
            +MamdanniConsequent(FuzzyVariable, FuzzySet)
            +print()
        }
        class SugenoConsequent {
            -Map~String, Double~ coefficients
            -Double constant
            +SugenoConsequent(String, Map~String, Double~, Double)
            +calculateZ(Map~String, Double~) : double
            +print()
        }
    }

    namespace operators {
        class FuzzyOperators {
            <<Interface>>
            +AND(double, double) : double
            +OR(double, double) : double
        }
        class StandardFuzzyOperators {
            +AND(double, double) : double
            +OR(double, double) : double
        }
        class ProductFuzzyOperators {
            +AND(double, double) : double
            +OR(double, double) : double
        }
    }

    namespace engine {
        class InferenceEngine {
            <<Interface>>
            +evaluate(List~FuzzyVariable~) : Object
            +setRules(List~Rule~)
            +setFuzzyOperators(FuzzyOperators)
        }
        class MamdaniInferenceEngine {
            -FuzzyOperators fuzzyOperators
            -List~Rule~ rules
            +evaluate(List~FuzzyVariable~) : List~FuzzyVariable~
        }
        class SugenoInferenceEngine {
            +evaluate(List~FuzzyVariable~) : List~Double~
        }
    }

    namespace defuzzification {
        class Defuzzifier {
            <<Interface>>
            +defuzzify(FuzzyVariable) : double
        }
        class WeightedAvgDefuzzifier {
            +defuzzify(FuzzyVariable) : double
        }
        class MeanMaxDefuzzifier {
            +defuzzify(FuzzyVariable) : double
        }
    }

    class FuzzyLogicEvaluator {
        -List~Rule~ rules
        -List~FuzzyVariable~ variables
        -Map~String, FuzzyVariable~ variableMap
        -FuzzyOperators operators
        -Fuzzifier fuzzifier
        -InferenceEngine inferenceEngine
        -Defuzzifier defuzzifier
        +create(String)
        +evaluate()
        +getVariable(String) : FuzzyVariable
    }

    MamdanniConsequent --|> Consequent
    SugenoConsequent --|> Consequent
    StandardFuzzyOperators ..|> FuzzyOperators
    ProductFuzzyOperators ..|> FuzzyOperators
    MamdaniInferenceEngine ..|> InferenceEngine
    SugenoInferenceEngine ..|> InferenceEngine
    WeightedAvgDefuzzifier ..|> Defuzzifier
    MeanMaxDefuzzifier ..|> Defuzzifier

    FuzzyLogicEvaluator --> Fuzzifier
    FuzzyLogicEvaluator --> InferenceEngine
    FuzzyLogicEvaluator --> Defuzzifier
    FuzzyLogicEvaluator --> FuzzyOperators
    FuzzyLogicEvaluator --> Rule
    FuzzyLogicEvaluator --> FuzzyVariable
    Rule "1" *-- "1..*" Antecedent
    Rule "1" *-- "1..*" Consequent
    Antecedent --> FuzzyVariable
    Antecedent --> FuzzySet
    FuzzyVariable "1" *-- "1..*" FuzzySet
    MamdanniConsequent --> FuzzyVariable
    MamdanniConsequent --> FuzzySet
    MamdaniInferenceEngine --> FuzzyOperators
    MamdaniInferenceEngine --> Rule

    MamdanniConsequent ~~ SugenoConsequent
    StandardFuzzyOperators ~~ ProductFuzzyOperators
    MamdaniInferenceEngine ~~ SugenoInferenceEngine
    WeightedAvgDefuzzifier ~~ MeanMaxDefuzzifier
```

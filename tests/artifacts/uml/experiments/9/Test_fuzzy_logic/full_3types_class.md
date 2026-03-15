<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
classDiagram
direction TB

%% Core fuzzy logic entities
namespace core {
    class FuzzyVariable {
        -List~FuzzySet~ fuzzySets
        -String name
    }
    class FuzzySet {
        -String type
        -String name
        -List~Double~ indices
        -Double value
    }
    class Fuzzifier {
        +Fuzzifier()
        +Fuzzify(Map~FuzzyVariable, Double~ inputs)
        -calcMembership(FuzzySet fuzzySet, double x) double
    }
    class Rule {
        <<Generic~T extends Consequent~>>
        -List~Antecedent~ antecedents
        -List~T~ consequences
        -boolean enabled
        +Rule(List~Antecedent~ antecedents, List~T~ consequences)
    }
    class Antecedent {
        -FuzzyVariable var
        -FuzzySet outSet
        -Operator op
    }
    class Operator {
        <<Enumeration>>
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
        +MamdanniConsequent(FuzzyVariable var, FuzzySet outSet)
        +print()
    }
    class SugenoConsequent {
        -Map~String, Double~ coefficients
        -Double constant
        +SugenoConsequent(String variableName, Map~String, Double~ coefficients, Double constant)
        +calculateZ(Map~String, Double~ crispInputs) double
        +print()
    }
}

namespace operators {
    class FuzzyOperators {
        <<Interface>>
        +AND(double a, double b) double
        +OR(double a, double b) double
    }
    class StandardFuzzyOperators {
        +AND(double a, double b) double
        +OR(double a, double b) double
    }
    class ProductFuzzyOperators {
        +AND(double a, double b) double
        +OR(double a, double b) double
    }
}

namespace engine {
    class InferenceEngine {
        <<Interface>>
        +evaluate(List~FuzzyVariable~ levelsOfMembership) Object
        +setRules(List~Rule~ rules) void
        +setFuzzyOperators(FuzzyOperators fuzzyOperators) void
    }
    class MamdaniInferenceEngine {
        -FuzzyOperators fuzzyOperators
        -List~Rule~ rules
        +evaluate(List~FuzzyVariable~ levelsOfMembership) List~FuzzyVariable~
    }
    class SugenoInferenceEngine {
        +evaluate(List~FuzzyVariable~ levelsOfMembership) Object
    }
}

namespace defuzzification {
    class Defuzzifier {
        <<Interface>>
        +defuzzify(FuzzyVariable outputVariable) double
    }
    class WeightedAvgDefuzzifier {
        +defuzzify(FuzzyVariable outputVariable) double
    }
    class MeanMaxDefuzzifier {
        +defuzzify(FuzzyVariable outputVariable) double
    }
}

namespace evaluator {
    class FuzzyLogicEvaluator {
        -List~Rule~ rules
        -List~FuzzyVariable~ variables
        -Map~String, FuzzyVariable~ variableMap
        -FuzzyOperators operators
        -Fuzzifier fuzzifier
        -InferenceEngine inferenceEngine
        -Defuzzifier defuzzifier
        +create(String rule) void
        +createSugeno(String rule) void
        +edit(String oldRule, String newRule) void
        +enable(String ruleId) void
        +disable(String ruleId) void
        +setVariables(List~FuzzyVariable~ variables) void
        +createAllRules(String filePath) void
        +evaluate() Object
        +getVariable(String name) FuzzyVariable
        +getFuzzySet(String variableName, String setName) FuzzySet
    }
}

namespace usecase {
    class DepressionTest {
        +main(String[] args) void
        +InputRule() void
        +createInput(String name) FuzzyVariable
        +createOutput(String name, int scale) FuzzyVariable
        +createSet(String name, double centroid) FuzzySet
    }
}

%% Inheritance/Implementation relationships
Consequent <|-- MamdanniConsequent
Consequent <|-- SugenoConsequent
FuzzyOperators <|.. StandardFuzzyOperators
FuzzyOperators <|.. ProductFuzzyOperators
InferenceEngine <|.. MamdaniInferenceEngine
InferenceEngine <|.. SugenoInferenceEngine
Defuzzifier <|.. WeightedAvgDefuzzifier
Defuzzifier <|.. MeanMaxDefuzzifier

%% Composition/Aggregation relationships
Rule "1" o-- "0..*" Antecedent : contains
Rule "1" o-- "0..*" Consequent : contains
Antecedent --> FuzzyVariable : references
Antecedent --> FuzzySet : references
MamdanniConsequent --> FuzzyVariable : references
MamdanniConsequent --> FuzzySet : references
FuzzyVariable "1" *-- "0..*" FuzzySet : contains

%% Dependency/Usage relationships
FuzzyLogicEvaluator --> Fuzzifier : uses
FuzzyLogicEvaluator --> InferenceEngine : uses
FuzzyLogicEvaluator --> Defuzzifier : uses
FuzzyLogicEvaluator --> FuzzyOperators : uses
MamdaniInferenceEngine --> FuzzyOperators : uses
DepressionTest --> FuzzyLogicEvaluator : uses
DepressionTest --> FuzzyVariable : creates

%% Invisible links to enforce row alignment
StandardFuzzyOperators ~~~ ProductFuzzyOperators
MamdanniConsequent ~~~ SugenoConsequent
MamdaniInferenceEngine ~~~ SugenoInferenceEngine
WeightedAvgDefuzzifier ~~~ MeanMaxDefuzzifier
```

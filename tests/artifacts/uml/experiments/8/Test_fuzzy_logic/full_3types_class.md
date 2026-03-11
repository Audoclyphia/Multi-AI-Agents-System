<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace fcai_sclibrary_fuzzyLogic_core_consequents {
        class Consequent {
            <<Abstract>>
            -String variableName
            +void print()
        }
        class MamdanniConsequent {
        }
        class SugenoConsequent {
        }
    }

    namespace fcai_sclibrary_fuzzyLogic_core_defuzzification {
        class Defuzzifier {
            <<Interface>>
            +double defuzzify(FuzzyVariable outputVariable)
        }
        class MeanMaxDefuzzifier {
        }
        class WeightedAvgDefuzzifier {
        }
    }

    namespace fcai_sclibrary_fuzzyLogic_core_engine {
        class InferenceEngine {
            <<Interface>>
            +Object evaluate(List~FuzzyVariable~ levelsOfMembership)
            +void setRules(List~Rule~ rules)
            +void setFuzzyOperators(FuzzyOperators fuzzyOperators)
        }
        class MamdaniInferenceEngine {
        }
        class SugenoInferenceEngine {
        }
    }

    namespace fcai_sclibrary_fuzzyLogic_core_operators {
        class FuzzyOperators {
            <<Interface>>
        }
        class StandardFuzzyOperators {
        }
        class ProductFuzzyOperators {
        }
    }

    namespace fcai_sclibrary_fuzzyLogic_core {
        class FuzzySet {
            -String type
            -String name
            -List~Double~ indices
            -Double value
        }
        class FuzzyVariable {
        }
        class Fuzzifier {
            +void Fuzzify(Map~FuzzyVariable,Double~ inputs)
            +double calcMembership(FuzzySet fuzzySet, double x)
        }
        class Rule~T~ {
            -String string
            -List~Antecedent~ antecedents
            -List~T~ consequences
            -boolean enabled
            +Rule(List~Antecedent~ antecedents, List~T~ consequences)
        }
        class Rule_Antecedent {
            -FuzzyVariable var
            -FuzzySet outSet
            -Operator op
        }
    }

    namespace fcai_sclibrary_fuzzyLogic {
        class FuzzyLogicEvaluator {
            +void setVariables(List~FuzzyVariable~ variables)
            +FuzzyVariable getVariable(String name)
            +Rule create(String ruleString)
            +Rule createSugeno(String ruleString)
            +void edit(int id, String newRule)
            +void enable(int id)
            +void disable(int id)
            +Object evaluate(Map~FuzzyVariable,Double~ inputs)
        }
    }

    namespace fcai_sclibrary_usecases_MADRSdepressionTest {
        class DepressionTest {
            +static void main(String[] args)
            +void InputRule()
            +FuzzyVariable createInput(String name)
            +FuzzyVariable createOutput(String name, double range)
            +FuzzySet createSet(String name, double... points)
        }
    }

    Consequent <|-- MamdanniConsequent
    Consequent <|-- SugenoConsequent
    Defuzzifier <|.. MeanMaxDefuzzifier
    Defuzzifier <|.. WeightedAvgDefuzzifier
    InferenceEngine <|.. MamdaniInferenceEngine
    InferenceEngine <|.. SugenoInferenceEngine
    FuzzyOperators <|.. StandardFuzzyOperators
    FuzzyOperators <|.. ProductFuzzyOperators

    FuzzyLogicEvaluator --> FuzzyVariable : manages
    FuzzyLogicEvaluator --> Rule~T~ : creates, edits, evaluates
    FuzzyLogicEvaluator --> InferenceEngine : uses
    FuzzyLogicEvaluator --> Fuzzifier : uses
    Fuzzifier --> FuzzySet : sets membership
    Fuzzifier --> FuzzyVariable : reads inputs
    Rule~T~ --> Rule_Antecedent : contains "0..*"
    Rule~T~ --> Consequent : contains "0..*"
    InferenceEngine --> Rule~T~ : processes "0..*"
    InferenceEngine --> FuzzyOperators : applies
    DepressionTest --> FuzzyLogicEvaluator : uses
    DepressionTest --> FuzzyVariable : defines
    DepressionTest --> FuzzySet : creates
    DepressionTest --> Rule~T~ : inputs
```

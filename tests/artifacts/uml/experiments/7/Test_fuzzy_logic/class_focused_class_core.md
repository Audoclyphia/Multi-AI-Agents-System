<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace core {
        class Consequent {
            <<Abstract>>
            -String variableName
            +void print()
        }

        class FuzzySet {
            +List<Double> indices
            +FuzzyVariable variable
            +double value
        }

        class FuzzyVariable {
            +String name
            +List<FuzzySet> fuzzySets
        }

        class Rule {
            +List<Antecedent> antecedents
            +Consequent consequent
        }

        class Defuzzifier {
            <<Interface>>
            +double defuzzify(FuzzyVariable outputVariable)
        }

        class Fuzzifier {
            +void Fuzzify(Map<FuzzyVariable, Double> inputs)
            +double calcMembership(FuzzySet fuzzySet, double x)
        }
    }

    namespace consequents {
        class MamdanniConsequent {
            +FuzzySet outSet
            +void print()
        }

        class SugenoConsequent {
            +double[] coefficients
            +void print()
        }
    }

    namespace defuzzification {
        class MeanMaxDefuzzifier {
            +double defuzzify(FuzzyVariable outputVariable)
        }

        class WeightedAvgDefuzzifier {
            +double defuzzify(FuzzyVariable outputVariable)
        }
    }

    namespace engine {
        class InferenceEngine {
            <<Interface>>
            +void evaluate(Rule rule)
            +void setDefuzzifier(Defuzzifier defuzzifier)
        }

        class MamdaniInferenceEngine {
            +void evaluate(Rule rule)
            +void setDefuzzifier(Defuzzifier defuzzifier)
        }

        class SugenoInferenceEngine {
            +void evaluate(Rule rule)
            +void setDefuzzifier(Defuzzifier defuzzifier)
        }
    }

    namespace operators {
        class FuzzyOperators {
            <<Interface>>
            +double and(double a, double b)
            +double or(double a, double b)
        }

        class ProductFuzzyOperators {
            +double and(double a, double b)
            +double or(double a, double b)
        }

        class StandardFuzzyOperators {
            +double and(double a, double b)
            +double or(double a, double b)
        }
    }

    class FuzzyLogicEvaluator {
        +static FuzzyLogicEvaluator create(List<Rule> rules)
        +static FuzzyLogicEvaluator createSugeno(List<Rule> rules)
        +void edit(Rule oldRule, Rule newRule)
        +double evaluate(Map<FuzzyVariable, Double> inputs)
    }

    class DepressionTest {
        +static void main(String[] args)
        +static FuzzyVariable createInput(String name)
        +static FuzzyVariable createOutput(String name, double maxRange)
        +static FuzzySet createSet(String name, double a, double b, double c, double d)
    }

    %% Inheritance relationships
    MamdanniConsequent --|> Consequent : "<|--"
    SugenoConsequent --|> Consequent : "<|--"

    %% Implementation relationships
    MeanMaxDefuzzifier ..|> Defuzzifier
    WeightedAvgDefuzzifier ..|> Defuzzifier
    MamdaniInferenceEngine ..|> InferenceEngine
    SugenoInferenceEngine ..|> InferenceEngine
    ProductFuzzyOperators ..|> FuzzyOperators
    StandardFuzzyOperators ..|> FuzzyOperators

    %% Associations and dependencies
    FuzzyLogicEvaluator --> Rule : "uses"
    FuzzyLogicEvaluator --> Fuzzifier : "uses"
    FuzzyLogicEvaluator --> InferenceEngine : "uses"
    FuzzyLogicEvaluator --> Defuzzifier : "uses"
    Fuzzifier --> FuzzySet : "fuzzifies"
    Rule --> Antecedent : "contains"
    Rule --> Consequent : "has"
    FuzzyVariable --> FuzzySet : "contains"
    InferenceEngine --> Rule : "evaluates"
    DepressionTest --> FuzzyLogicEvaluator : "creates"
    DepressionTest --> FuzzyVariable : "defines"
    DepressionTest --> FuzzySet : "creates"
```

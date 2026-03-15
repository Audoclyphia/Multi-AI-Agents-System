<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Usecase: Depression Test"
        participant User
        participant DepressionTest as "DepressionTest (Main)"
    end
    box "Fuzzy Logic Core"
        participant FuzzyLogicEvaluator as "FuzzyLogicEvaluator"
        participant Fuzzifier as "Fuzzifier"
        participant InferenceEngine as "InferenceEngine"
        participant Defuzzifier as "Defuzzifier"
    end

    User->>DepressionTest: Start Depression Test
    DepressionTest->>DepressionTest: createInput() // Define input variables
    DepressionTest->>DepressionTest: createOutput() // Define output variables
    DepressionTest->>DepressionTest: inputRule() // Read rule from user
    DepressionTest->>FuzzyLogicEvaluator: create(rule) // Parse and store rule
    activate FuzzyLogicEvaluator
    FuzzyLogicEvaluator-->>FuzzyLogicEvaluator: Parse rule string
    FuzzyLogicEvaluator-->>FuzzyLogicEvaluator: Build Rule object with antecedents and consequents
    FuzzyLogicEvaluator-->>DepressionTest: Acknowledge rule creation
    deactivate FuzzyLogicEvaluator

    loop For each input value
        DepressionTest->>Fuzzifier: fuzzify(inputVar, value)
        activate Fuzzifier
        Fuzzifier-->>DepressionTest: membership degrees
        deactivate Fuzzifier
    end

    DepressionTest->>InferenceEngine: evaluate(rules, variables)
    activate InferenceEngine
    InferenceEngine->>InferenceEngine: Apply fuzzy operators (AND/OR)
    InferenceEngine->>InferenceEngine: Aggregate rule outputs
    InferenceEngine-->>DepressionTest: fuzzy output sets
    deactivate InferenceEngine

    DepressionTest->>Defuzzifier: defuzzify(outputVariable, fuzzySets)
    activate Defuzzifier
    Defuzzifier-->>DepressionTest: crisp output value
    deactivate Defuzzifier

    DepressionTest-->>User: Display depression severity level
```

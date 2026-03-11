<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    actor User as "User"
    participant FuzzyLogicEvaluator
    box "Fuzzy Logic Core"
        participant Fuzzifier
        participant InferenceEngine
        participant Defuzzifier
    end

    User->>+FuzzyLogicEvaluator: evaluate(inputs#59; inferenceType)
    FuzzyLogicEvaluator->>+Fuzzifier: fuzzify(inputs)
    Fuzzifier-->>-FuzzyLogicEvaluator: membership degrees
    FuzzyLogicEvaluator->>+InferenceEngine: evaluate(variables)
    alt inferenceType == "Mamdani"
        InferenceEngine-->>-FuzzyLogicEvaluator: inferenceOutput
        FuzzyLogicEvaluator->>+Defuzzifier: defuzzify(inferenceOutput)
        Defuzzifier-->>-FuzzyLogicEvaluator: crisp value
    else inferenceType == "Sugeno"
        InferenceEngine-->>-FuzzyLogicEvaluator: crisp value
    end
    FuzzyLogicEvaluator-->>-User: result
```

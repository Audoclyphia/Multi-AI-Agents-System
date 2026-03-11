<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Client"
        actor User
        participant DepressionTest as "DepressionTest"
    end
    box "Fuzzy Logic Core"
        participant FuzzyLogicEvaluator
        participant Fuzzifier
        participant InferenceEngine
        participant Defuzzifier
    end

    note over User,Defuzzifier: MADRS Depression Test Scenario

    User->>+DepressionTest: runTest(inputValues)
    DepressionTest->>+FuzzyLogicEvaluator: evaluate(inputs#59; "Mamdani")
    
    alt Mamdani Inference
        FuzzyLogicEvaluator->>Fuzzifier: Fuzzify(inputs)
        Fuzzifier-->>FuzzyLogicEvaluator: fuzzified values
        
        FuzzyLogicEvaluator->>+InferenceEngine: evaluate(variables)
        InferenceEngine-->>-FuzzyLogicEvaluator: inferenceOutput
        
        FuzzyLogicEvaluator->>+Defuzzifier: defuzzify(inferenceOutput)
        Defuzzifier-->>-FuzzyLogicEvaluator: crisp output
    else Sugeno Inference
        FuzzyLogicEvaluator->>Fuzzifier: Fuzzify(inputs)
        Fuzzifier-->>FuzzyLogicEvaluator: fuzzified values
        
        FuzzyLogicEvaluator->>+InferenceEngine: evaluate(variables)
        InferenceEngine-->>-FuzzyLogicEvaluator: crisp output directly
    end
    
    FuzzyLogicEvaluator-->>-DepressionTest: result
    DepressionTest-->>-User: severityScore
```

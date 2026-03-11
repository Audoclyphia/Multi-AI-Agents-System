<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "Client Interaction"
        actor User as "User"
        participant DT as "DepressionTest"
    end
    box "Fuzzy Logic System"
        participant FLE as "FuzzyLogicEvaluator"
        participant Fuzzifier as "Fuzzifier"
        participant InferenceEngine as "InferenceEngine"
        participant Defuzzifier as "Defuzzifier"
    end

    User->>DT: Start Application
    note over DT: Initializing MADRS Depression Test...
    
    loop For each input symptom
        DT->>DT: createInput(label)
        note over DT: Adds input variable e.g., Sadness, Concentration
    end
    
    loop For each output category
        DT->>DT: createOutput(name, maxScore)
        note over DT: Creates output variables#59; AffectiveScore, CognitiveScore, DepressionSeverity
    end
    
    DT->>DT: createSet(variable, points)
    note over DT: Constructs fuzzy sets with centroid calculation
    
    DT->>FLE: new FuzzyLogicEvaluator(variables)
    note over FLE: Configures with default operators#59; fuzzifier#59; defuzzifier
    
    DT->>DT: InputRule()
    note over DT: Parses user-defined fuzzy rules from input
    
    DT->>FLE: create(ruleString)
    note over FLE: Parses rule syntax#59; builds antecedents and consequents
    
    DT->>FLE: evaluate(inputValues)
    activate FLE
    FLE->>Fuzzifier: fuzzify(inputValues)
    activate Fuzzifier
    Fuzzifier-->>FLE: membership degrees
    deactivate Fuzzifier
    
    FLE->>InferenceEngine: infer(fuzzyInputs)
    activate InferenceEngine
    InferenceEngine-->>FLE: aggregated fuzzy output
    deactivate InferenceEngine
    
    FLE->>Defuzzifier: defuzzify(fuzzyOutput)
    activate Defuzzifier
    Defuzzifier-->>FLE: crisp output value
    deactivate Defuzzifier
    
    FLE-->>DT: return evaluation result
    deactivate FLE
    
    DT->>User: Display Depression Severity Result
```

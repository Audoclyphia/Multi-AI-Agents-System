<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=sequence_flows -->

```mermaid
%% Data Processing Flow - Sequence Diagram
%% Based on FuzzyLogicEvaluator.java as the entry point for data ingestion, transformation, and persistence in fuzzy logic evaluation

sequenceDiagram
    autonumber
    actor User
    participant FLE as "FuzzyLogicEvaluator"
    participant Fuzzifier
    participant Engine as "InferenceEngine"
    participant Defuzzifier

    box "Fuzzy Logic Core"
        participant FuzzyVariable
        participant Rule
    end

    User->>FLE: evaluate(rules, inputs)
    activate FLE

    loop For each input variable
        User->>FLE: provideInput(name, value)
        FLE->>Fuzzifier: fuzzify(variable, value)
        activate Fuzzifier
        Fuzzifier-->>FLE: Map<FuzzySet, Double>
        deactivate Fuzzifier
    end

    FLE->>FLE: buildWorkingMemory(inputs)
    
    FLE->>Engine: infer(rules, membershipDegrees)
    activate Engine
    loop For each rule
        Engine->>Rule: evaluateAntecedents()
        Engine->>Engine: aggregateUsingOperators()
    end
    Engine-->>FLE: firingStrengths & outputs
    deactivate Engine

    alt Mamdani or Sugeno
        FLE->>Defuzzifier: defuzzify(outputVariable, aggregatedOutput)
        activate Defuzzifier
        Defuzzifier-->>FLE: crisp output value
        deactivate Defuzzifier
    end

    FLE-->>User: finalResult
    deactivate FLE

    %% Note: All components and flows derived from FuzzyLogicEvaluator structure and dependencies
```

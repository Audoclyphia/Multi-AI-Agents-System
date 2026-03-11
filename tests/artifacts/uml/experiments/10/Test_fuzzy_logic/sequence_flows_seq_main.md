<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    participant Client as "Client/User"
    participant FLE as "FuzzyLogicEvaluator"
    participant Fuzzifier as "Fuzzifier"
    participant InferenceEngine as "InferenceEngine"
    participant SugenoEngine as "SugenoInferenceEngine"
    participant Defuzzifier as "Defuzzifier"

    box "Main Execution & Initialisation"
        participant FLE_Box
        participant Fuzzifier_Box
        participant InferenceEngine_Box
        participant Defuzzifier_Box
    end

    Note over Client,FLE: System Initialisation
    Client->>+FLE: new FuzzyLogicEvaluator() / Builder
    FLE-->>-Client: Evaluator Instance

    Note over Client,FLE: Configuration Phase
    Client->>+FLE: setVariables(variables)
    FLE->>FLE: Build variableMap from list
    FLE-->>-Client: void

    Client->>+FLE: createAllRules(filePath#59; ruleType)
    alt ruleType is "Mamdani"
        FLE->>FLE: this.create(ruleString)
    else ruleType is "Sugeno"
        FLE->>FLE: this.createSugeno(ruleString)
    end
    FLE->>InferenceEngine: setRules(this.rules)
    FLE->>InferenceEngine: setFuzzyOperators(this.operators)
    FLE-->>-Client: void

    Note over Client,FLE: Evaluation Phase
    Client->>+FLE: evaluate(inputs#59; inferenceType)
    FLE->>FLE: Reset all variable set values
    FLE->>+Fuzzifier: Fuzzify(inputs)
    Fuzzifier-->>-FLE: void (fuzzified values set)

    alt inferenceType is "Mamdani"
        FLE->>+InferenceEngine: evaluate(variables)
        InferenceEngine-->>-FLE: inferenceOutput (List<FuzzyVariable>)
        FLE->>+Defuzzifier: defuzzify(inferenceOutput.getLast())
        Defuzzifier-->>-FLE: crispOutput (double)
        FLE-->>-Client: crispOutput
    else inferenceType is "Sugeno"
        FLE->>FLE: Build crispInputs Map
        FLE->>InferenceEngine: Cast to SugenoInferenceEngine
        FLE->>+SugenoEngine: setCrispInputValues(crispInputs)
        FLE->>SugenoEngine: evaluate(variables)
        SugenoEngine-->>-FLE: crispOutput (double)
        FLE-->>-Client: crispOutput
    end
```

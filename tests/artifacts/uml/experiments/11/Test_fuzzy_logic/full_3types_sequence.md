<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Fuzzy Logic System"
        participant Evaluator as FuzzyLogicEvaluator
        participant Fuzzifier as Fuzzifier
        participant Engine as InferenceEngine
        participant Defuzzifier as Defuzzifier
    end
    box "External"
        actor User as User
    end

    Note over User,Defuzzifier: Initialization Phase
    User->>Evaluator: setVariables(FuzzyVariables)
    User->>Evaluator: createAllRules(filePath, ruleType)
    Evaluator->>Engine: setRules(rules)
    Evaluator->>Engine: setFuzzyOperators(operators)

    Note over User,Defuzzifier: Evaluation Phase (Mamdani)
    User->>Evaluator: evaluate(inputs, "Mamdani")
    Evaluator->>Evaluator: Reset variable values
    Evaluator->>+Fuzzifier: fuzzify(inputs)
    Fuzzifier-->>-Evaluator: Membership degrees
    Evaluator->>+Engine: evaluate(variables)
    Engine-->>-Evaluator: inferenceOutput
    Evaluator->>+Defuzzifier: defuzzify(outputVariable)
    Defuzzifier-->>-Evaluator: crispOutput
    Evaluator-->>User: return crispOutput

    alt Sugeno Inference
        Note over User,Defuzzifier: Evaluation Phase (Sugeno)
        User->>Evaluator: evaluate(inputs, "Sugeno")
        Evaluator->>Evaluator: Reset variable values
        Evaluator->>+Fuzzifier: fuzzify(inputs)
        Fuzzifier-->>-Evaluator: Membership degrees
        Evaluator->>Engine: setCrispInputValues(crispInputs)
        Evaluator->>+Engine: evaluate(variables)
        Engine-->>-Evaluator: crispOutput
        Evaluator-->>User: return crispOutput
    end
```

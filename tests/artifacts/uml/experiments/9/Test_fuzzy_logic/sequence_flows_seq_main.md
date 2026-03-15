<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "Client"
        actor User as "User"
    end
    box "Fuzzy Logic System"
        participant FLE as "FuzzyLogicEvaluator"
        participant Fuzzifier as "Fuzzifier"
        participant InferenceEngine as "InferenceEngine"
        participant Defuzzifier as "Defuzzifier"
    end

    Note over User,FLE: System Initialisation
    User->>FLE: createAllRules(filePath#59; ruleType)
    FLE->>FLE: parse rule file lines
    loop For each rule in file
        alt ruleType == "Mamdani"
            FLE->>FLE: create(ruleString)
        else ruleType == "Sugeno"
            FLE->>FLE: createSugeno(ruleString)
        end
    end
    FLE->>InferenceEngine: setRules(rules)
    FLE->>InferenceEngine: setFuzzyOperators(operators)

    Note over User,FLE: Rule Evaluation
    User->>FLE: evaluate(inputs#59; inferenceType)
    FLE->>Fuzzifier: fuzzify(inputs)
    Fuzzifier-->>FLE: fuzzified sets
    alt inferenceType == "Mamdani"
        FLE->>InferenceEngine: evaluate(variables)
        InferenceEngine-->>FLE: inferenceOutput (List<FuzzyVariable>)
        FLE->>Defuzzifier: defuzzify(outputVariable)
        Defuzzifier-->>FLE: crispOutput
        FLE-->>User: crispOutput
    else inferenceType == "Sugeno"
        FLE->>InferenceEngine: evaluate(variables)
        InferenceEngine-->>FLE: crispOutput
        FLE-->>User: crispOutput
    end
```

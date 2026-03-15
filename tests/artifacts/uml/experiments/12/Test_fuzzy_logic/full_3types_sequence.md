<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
sequenceDiagram
    box "Client"
        actor User
    end
    box "Fuzzy Logic System"
        participant Evaluator as FuzzyLogicEvaluator
        participant Fuzzifier as Fuzzifier
        participant Engine as InferenceEngine
        participant Defuzzifier as Defuzzifier
        participant Rules as List<Rule>
    end

    autonumber
    User->>Evaluator: setVariables(List<FuzzyVariable>)
    activate Evaluator
    Evaluator->>Evaluator: Build variableMap
    deactivate Evaluator

    User->>Evaluator: createAllRules(filePath, ruleType)
    activate Evaluator
    loop For each rule line in file
        Evaluator->>Evaluator: Parse rule line
        alt ruleType == "Mamdani"
            Evaluator->>Evaluator: create(ruleString)
        else ruleType == "Sugeno"
            Evaluator->>Evaluator: createSugeno(ruleString)
        end
        Evaluator->>Rules: add(parsedRule)
    end
    Evaluator->>Engine: setRules(rules)
    Evaluator->>Engine: setFuzzyOperators(operators)
    deactivate Evaluator

    User->>Evaluator: evaluate(inputs, inferenceType)
    activate Evaluator
    Note over Evaluator: Reset all variable values
    Evaluator->>Fuzzifier: Fuzzify(inputs)
    activate Fuzzifier
    Fuzzifier-->>Evaluator: Fuzzified values
    deactivate Fuzzifier

    alt inferenceType == "Mamdani"
        Evaluator->>Engine: evaluate(variables)
        activate Engine
        Engine->>Rules: Process antecedents/consequents
        Engine-->>Evaluator: List<FuzzyVariable>
        deactivate Engine
        Evaluator->>Defuzzifier: defuzzify(outputVariable)
        activate Defuzzifier
        Defuzzifier-->>Evaluator: crispOutput
        deactivate Defuzzifier
    else inferenceType == "Sugeno"
        Note over Evaluator: Cast to SugenoInferenceEngine
        Evaluator->>Engine: setCrispInputValues(inputMap)
        Evaluator->>Engine: evaluate(variables)
        activate Engine
        Engine-->>Evaluator: crispOutput
        deactivate Engine
    end
    Evaluator-->>User: result
    deactivate Evaluator
```

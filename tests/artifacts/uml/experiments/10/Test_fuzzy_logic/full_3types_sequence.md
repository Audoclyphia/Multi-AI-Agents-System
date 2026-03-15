<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Client"
        actor User as "User"
    end
    box "Fuzzy Logic Core"
        participant Evaluator as "FuzzyLogicEvaluator"
        participant Fuzzifier as "Fuzzifier"
        participant Engine as "InferenceEngine"
        participant Defuzzifier as "Defuzzifier"
    end

    %% Setup Phase
    User->>+Evaluator: setVariables(variables)
    Evaluator-->>-User: OK
    User->>+Evaluator: createAllRules(filePath, ruleType)
    loop For each rule in file
        alt ruleType == "Mamdani"
            Evaluator->>Evaluator: create(rule)
        else ruleType == "Sugeno"
            Evaluator->>Evaluator: createSugeno(rule)
        end
    end
    Evaluator->>Engine: setRules(rules)
    Evaluator->>Engine: setFuzzyOperators(operators)
    Evaluator-->>-User: Rules created

    %% Evaluation Phase
    User->>+Evaluator: evaluate(inputs, inferenceType)
    loop For each variable
        Evaluator->>Evaluator: Reset fuzzy set values
    end
    Evaluator->>+Fuzzifier: Fuzzify(inputs)
    Fuzzifier-->>-Evaluator: Fuzzified sets
    alt inferenceType == "Mamdani"
        Evaluator->>+Engine: evaluate(variables)
        Engine-->>-Evaluator: inferenceOutput
        Evaluator->>+Defuzzifier: defuzzify(outputVariable)
        Defuzzifier-->>-Evaluator: crispOutput
    else inferenceType == "Sugeno"
        Evaluator->>Evaluator: Convert inputs to crisp map
        Evaluator->>+Engine: evaluate(variables)
        Engine-->>-Evaluator: crispOutput
    end
    Evaluator-->>-User: crispOutput
```

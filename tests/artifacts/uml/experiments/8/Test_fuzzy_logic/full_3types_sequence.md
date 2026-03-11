<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "User Interface"
        actor User as "User"
        participant DT as "DepressionTest"
    end
    box "Fuzzy Logic Engine"
        participant FLE as "FuzzyLogicEvaluator"
        participant Fuzz as "Fuzzifier"
        participant IE as "InferenceEngine"
        participant Defuz as "Defuzzifier"
    end

    User->>DT: Starts depression test
    DT->>DT: createInput() #59; define input variables
    DT->>DT: createOutput() #59; define output variables
    loop For each rule
        DT->>DT: InputRule() #59; get user rule input
        DT->>FLE: create(rule) #59; parse and store rule
    end
    DT->>FLE: evaluate(inputValues)
    activate FLE
    FLE->>Fuzz: fuzzify(inputValues)
    activate Fuzz
    Fuzz-->>FLE: membership degrees
    deactivate Fuzz
    FLE->>IE: infer(fuzzyInputs, rules)
    activate IE
    IE-->>FLE: aggregated fuzzy output
    deactivate IE
    FLE->>Defuz: defuzzify(outputVariable)
    activate Defuz
    Defuz-->>FLE: crisp output value
    deactivate Defuz
    FLE-->>DT: return result
    deactivate FLE
    DT-->>User: Display depression severity
```

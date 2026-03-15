<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "Client"
        actor User
        participant Evaluator as FuzzyLogicEvaluator
    end
    box "Core Processing"
        participant Fuzzifier as Fuzzifier
        participant Engine as InferenceEngine
        participant Defuzzifier as Defuzzifier
    end
    box "Data"
        participant Variables as FuzzyVariable
        participant Rules as Rule
    end

    Note over User,Defuzzifier: Data Ingestion Phase
    User->>Evaluator: createAllRules(filePath, ruleType)
    activate Evaluator
    Evaluator->>Rules: parse #38#59 create rules from file
    activate Rules
    Rules-->>Evaluator: List<Rule>
    deactivate Rules
    Evaluator->>Engine: setRules(rules)
    activate Engine
    Engine-->>Evaluator: ack
    deactivate Engine
    Evaluator-->>User: rules loaded
    deactivate Evaluator

    Note over User,Defuzzifier: Evaluation Phase
    User->>Evaluator: evaluate(inputs, inferenceType)
    activate Evaluator
    Evaluator->>Variables: reset all set values
    activate Variables
    Variables-->>Evaluator: ack
    deactivate Variables
    Evaluator->>Fuzzifier: fuzzify(inputs)
    activate Fuzzifier
    Fuzzifier->>Variables: calculate membership degrees
    activate Variables
    Variables-->>Fuzzifier: updated FuzzySets
    deactivate Variables
    Fuzzifier-->>Evaluator: ack
    deactivate Fuzzifier

    alt inferenceType == "Mamdani"
        Evaluator->>Engine: evaluate(variables)
        activate Engine
        Engine->>Rules: process antecedents #38 consequents
        activate Rules
        Rules-->>Engine: activated output sets
        deactivate Rules
        Engine-->>Evaluator: List<FuzzyVariable>
        deactivate Engine
        Evaluator->>Defuzzifier: defuzzify(outputVariable)
        activate Defuzzifier
        Defuzzifier-->>Evaluator: crisp output value
        deactivate Defuzzifier
    else inferenceType == "Sugeno"
        Evaluator->>Engine: evaluate(variables)
        activate Engine
        Note over Engine: Uses crisp inputs #38 linear consequents
        Engine-->>Evaluator: crisp output value
        deactivate Engine
    end
    Evaluator-->>User: result
    deactivate Evaluator
```

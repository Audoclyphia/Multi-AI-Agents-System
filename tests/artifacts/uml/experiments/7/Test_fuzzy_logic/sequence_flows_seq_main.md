<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    title Main Execution Flow

    actor User as "User"
    participant DT as "DepressionTest"
    participant FLE as "FuzzyLogicEvaluator"
    participant Fuzz as "Fuzzifier"
    participant IE as "InferenceEngine"
    participant Defuzz as "Defuzzifier"

    box "Usecase: MADRS Depression Test"
        participant DT
    end
    box "Fuzzy Logic Core"
        participant FLE
        participant Fuzz
        participant IE
        participant Defuzz
    end

    User->>DT: Start Application
    activate DT

    DT->>DT: createInput()
    note right of DT: Define input variables (e.g., symptoms)

    DT->>DT: createOutput()
    note right of DT: Define output variable (depression severity)

    DT->>DT: inputRule()
    note right of DT: Read fuzzy rules from user input

    DT->>FLE: FuzzyLogicEvaluator.builder().build()
    activate FLE

    FLE->>Fuzz: new Fuzzifier()
    activate Fuzz

    FLE->>IE: new MamdaniInferenceEngine()
    activate IE

    FLE->>Defuzz: new WeightedAvgDefuzzifier()
    activate Defuzz

    DT->>FLE: evaluate(inputValues)
    note over DT,FLE: Begin fuzzy inference

    FLE->>Fuzz: fuzzify(inputValues)
    Fuzz-->>FLE: membership degrees
    deactivate Fuzz

    FLE->>IE: infer(fuzzyInputs, rules)
    IE-->>FLE: aggregated fuzzy output
    deactivate IE

    FLE->>Defuzz: defuzzify(aggregatedOutput)
    Defuzz-->>FLE: crisp output value
    deactivate Defuzz

    FLE-->>DT: return result
    deactivate FLE

    DT-->>User: Display depression severity
    deactivate DT

    destroy Fuzz
    destroy IE
    destroy Defuzz
```

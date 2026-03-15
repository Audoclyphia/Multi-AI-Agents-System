<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    actor User as "User"
    participant FLE as "FuzzyLogicEvaluator"
    participant Fuzz as "Fuzzifier"
    participant IE as "InferenceEngine"
    participant Defuz as "Defuzzifier"

    box "Fuzzy Logic Core"
        participant R as "Rule"
        participant FV as "FuzzyVariable"
        participant FS as "FuzzySet"
    end

    User->>FLE: evaluate(inputValues)
    activate FLE

    FLE->>Fuzz: fuzzify(variable, value)
    activate Fuzz
    Fuzz-->>FLE: membership degrees
    deactivate Fuzz

    FLE->>IE: infer(rules, memberships)
    activate IE
    IE->>R: evaluateAntecedent(memberships)
    activate R
    R-->>IE: truthDegree
    deactivate R
    IE-->>FLE: aggregatedOutput
    deactivate IE

    FLE->>Defuz: defuzzify(outputVariable, fuzzyOutput)
    activate Defuz
    Defuz-->>FLE: crispOutput
    deactivate Defuz

    FLE-->>User: return crispOutput
    deactivate FLE

    note over FLE: Rules parsed during setup#59; not part of runtime flow
```

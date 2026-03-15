<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "Client"
        actor User as "User"
    end
    box "Core Fuzzy Logic"
        participant FLE as "FuzzyLogicEvaluator"
        participant Fuzz as "Fuzzifier"
        participant InfEng as "InferenceEngine"
        participant Defuzz as "Defuzzifier"
    end
    box "Data Sources"
        participant FileSys as "File System"
    end

    note over User,FLE: 1. Rule Creation #38#59; Setup
    User->>+FLE: createAllRules(filePath#44#59; ruleType)
    FLE->>+FileSys: Files.lines(Paths.get(filePath))
    FileSys-->>-FLE: Stream<String> lines
    loop For each rule line
        FLE->>FLE: parseRule(line)
        alt ruleType == "Mamdani"
            FLE->>FLE: create(ruleString)
        else ruleType == "Sugeno"
            FLE->>FLE: createSugeno(ruleString)
        end
    end
    FLE->>InfEng: setRules(rules)
    FLE->>InfEng: setFuzzyOperators(operators)
    FLE-->>-User: Rules loaded

    note over User,FLE: 2. Evaluation Request
    User->>+FLE: evaluate(inputs#44#59; inferenceType)
    FLE->>FLE: Reset variable values

    note over FLE,Fuzz: 3. Fuzzification
    FLE->>+Fuzz: Fuzzify(inputs)
    Fuzz-->>-FLE: Membership degrees set

    note over FLE,InfEng: 4. Inference
    alt inferenceType == "Mamdani"
        FLE->>+InfEng: evaluate(variables)
        InfEng-->>-FLE: List<FuzzyVariable> inferenceOutput
        FLE->>+Defuzz: defuzzify(outputVariable)
        Defuzz-->>-FLE: double crispOutput
    else inferenceType == "Sugeno"
        FLE->>FLE: Prepare crispInputs map
        FLE->>InfEng: setCrispInputValues(crispInputs)
        FLE->>+InfEng: evaluate(variables)
        InfEng-->>-FLE: double crispOutput (direct)
    end

    note over FLE,User: 5. Result
    FLE-->>-User: double result
```

<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
sequenceDiagram
    box "User"
        actor User as "User"
    end
    box "DepressionTest Application"
        participant DepressionTest as "DepressionTest"
        participant FuzzyLogicEvaluator as "FuzzyLogicEvaluator"
        participant Fuzzifier as "Fuzzifier"
        participant InferenceEngine as "InferenceEngine"
        participant Defuzzifier as "Defuzzifier"
    end
    box "Fuzzy Logic Core"
        participant FuzzyVariable as "FuzzyVariable"
        participant FuzzySet as "FuzzySet"
        participant Rule as "Rule"
    end

    autonumber

    User->>DepressionTest: Run program
    DepressionTest->>FuzzyLogicEvaluator: Builder()
    note over FuzzyLogicEvaluator: Initialize with default components

    DepressionTest->>DepressionTest: createInput()
    DepressionTest->>FuzzyVariable: new()
    DepressionTest->>DepressionTest: createSet()
    DepressionTest->>FuzzySet: new()
    DepressionTest->>FuzzyLogicEvaluator: setVariables(inputVars)

    DepressionTest->>DepressionTest: createOutput()
    DepressionTest->>FuzzyVariable: new()
    DepressionTest->>DepressionTest: createSet()
    DepressionTest->>FuzzySet: new()
    DepressionTest->>FuzzyLogicEvaluator: setVariables(outputVars)

    alt User provides rule file
        DepressionTest->>FuzzyLogicEvaluator: createAllRules(filePath)
        FuzzyLogicEvaluator->>FuzzyLogicEvaluator: create(ruleString)
        FuzzyLogicEvaluator->>Rule: new()
        FuzzyLogicEvaluator->>Rule: setAntecedents()
        FuzzyLogicEvaluator->>Rule: setConsequences()
        FuzzyLogicEvaluator->>FuzzyLogicEvaluator: rules.add(rule)
        FuzzyLogicEvaluator->>InferenceEngine: setRules(rules)
        FuzzyLogicEvaluator->>InferenceEngine: setFuzzyOperators(operators)
    else User inputs rule manually
        DepressionTest->>DepressionTest: InputRule()
        DepressionTest->>FuzzyLogicEvaluator: create(ruleString)
        FuzzyLogicEvaluator->>Rule: new()
        FuzzyLogicEvaluator->>Rule: setAntecedents()
        FuzzyLogicEvaluator->>Rule: setConsequences()
        FuzzyLogicEvaluator->>FuzzyLogicEvaluator: rules.add(rule)
    end

    DepressionTest->>User: Collect crisp inputs
    User-->>DepressionTest: Provide input values

    DepressionTest->>FuzzyLogicEvaluator: evaluate(inputsMap)
    FuzzyLogicEvaluator->>Fuzzifier: fuzzify(inputs)
    Fuzzifier->>FuzzySet: setValue()
    Fuzzifier-->>FuzzyLogicEvaluator: fuzzifiedValues
    FuzzyLogicEvaluator->>InferenceEngine: evaluate(variables)
    InferenceEngine->>Rule: getAntecedents()
    InferenceEngine->>FuzzySet: getValue()
    InferenceEngine-->>FuzzyLogicEvaluator: inferenceOutput
    FuzzyLogicEvaluator->>Defuzzifier: defuzzify(outputVariable)
    Defuzzifier-->>FuzzyLogicEvaluator: crispOutput
    FuzzyLogicEvaluator-->>DepressionTest: result
    DepressionTest-->>User: Display depression severity result
```

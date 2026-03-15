<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=arch_layered -->

```mermaid
architecture-beta
    title Fuzzy Logic System Architecture
    %% 3-tier layout: Entry -> Core Logic -> Data/Output

    group entry_tier[Entry Point]
        service evaluator(server)[FuzzyLogicEvaluator]
    end

    group logic_tier[Core Logic]
        service fuzzifier(server)[Fuzzifier]
        service inference_engine(server)[Inference Engine]
        service operators(server)[Fuzzy Operators]
    end

    group data_tier[Data & Output]
        service rule_model(disk)[Rule & Variable Model]
        service defuzzifier(database)[Defuzzifier]
        service consequents(cloud)[Consequents]
    end

    %% Core orchestration flow
    evaluator:B --> T:fuzzifier
    evaluator:B --> T:inference_engine
    evaluator:B --> T:operators

    %% Logic tier internal flows
    fuzzifier:R --> L:inference_engine
    operators:R --> L:inference_engine

    %% Logic -> Data/Output flows
    inference_engine:B --> T:rule_model
    inference_engine:B --> T:defuzzifier
    inference_engine:B --> T:consequents
```

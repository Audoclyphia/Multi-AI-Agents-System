<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=arch_layered -->

```mermaid
architecture-beta
    title Core Module Architecture
    %% 3-tier layout for fuzzy logic system architecture
    group user_tier[User Tier]
        service depression_test_app(internet)[Depression Test App]
    end

    group entry_tier[Entry Point Tier]
        service fuzzy_logic_evaluator(server)[Fuzzy Logic Evaluator]
    end

    group logic_tier[Business Logic Tier]
        service inference_engine(server)[Inference Engine]
        service operators(server)[Fuzzy Operators]
        service fuzzifier(server)[Fuzzifier]
        service defuzzifier(server)[Defuzzifier]
    end

    group data_tier[Data Tier]
        service rule_model(disk)[Rule & Variable Model]
    end

    %% Data flows between tiers
    depression_test_app:B --> T:fuzzy_logic_evaluator
    fuzzy_logic_evaluator:B --> T:inference_engine
    fuzzy_logic_evaluator:B --> T:fuzzifier
    fuzzy_logic_evaluator:B --> T:defuzzifier
    inference_engine:B --> T:defuzzifier
    
    %% Lateral connections within logic tier
    inference_engine:R --> L:operators
    fuzzifier:R --> L:defuzzifier
    
    %% Access to data tier
    inference_engine:B --> T:rule_model
    fuzzifier:B --> T:rule_model
    defuzzifier:B --> T:rule_model
```

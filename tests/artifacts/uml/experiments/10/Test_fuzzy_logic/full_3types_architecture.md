<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
architecture-beta
    title Fuzzy Logic Library Architecture
    
    %% User Tier - Application Interface
    group user_tier[User Tier]
        service depression_test_app(server)[Depression Test App]
    end

    %% Orchestration Tier - System Entry Point
    group orchestration_tier[Orchestration Tier]
        service fuzzy_evaluator(server)[Fuzzy Logic Evaluator]
    end

    %% Inference Tier - Core Processing
    group inference_tier[Inference Tier]
        service inference_engine(server)[Inference Engine]
        service fuzzifier(server)[Fuzzifier]
        service defuzzifier(server)[Defuzzifier]
    end

    %% Data Tier - Rule and Variable Definitions
    group data_tier[Data Tier]
        service rule_engine(disk)[Rule Engine]
        service fuzzy_operators(disk)[Fuzzy Operators]
        service fuzzy_variables(disk)[Fuzzy Variables]
        service consequents(disk)[Consequents]
    end

    %% Inter-tier connections (vertical flow)
    depression_test_app:B --> T:fuzzy_evaluator
    fuzzy_evaluator:B --> T:inference_engine
    inference_engine:B --> T:defuzzifier
    fuzzifier:B --> T:fuzzy_variables
    defuzzifier:B --> T:consequents

    %% Intra-tier connections (horizontal coordination)
    inference_engine:R --> L:fuzzifier
    inference_engine:L --> R:rule_engine
    rule_engine:R --> L:fuzzy_operators
    fuzzy_variables:R --> L:consequents
```

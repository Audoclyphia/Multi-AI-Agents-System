<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
architecture-beta
    %% Fuzzy Logic System Architecture
    group user_tier[User Tier]
    service depression_test(internet)[MADRS Depression Test] in user_tier

    group entry_tier[Entry Tier]
    service fuzzy_evaluator(server)[FuzzyLogic Evaluator] in entry_tier

    group inference_tier[Inference Tier]
    service inference_engine(server)[Inference Engine] in inference_tier
    service fuzzifier(server)[Fuzzifier] in inference_tier
    service rule_engine(server)[Rule Engine] in inference_tier

    group data_tier[Data Tier]
    service fuzzy_data(disk)[Fuzzy Data Model] in data_tier
    service operators(disk)[Fuzzy Operators] in data_tier
    service defuzzifier(disk)[Defuzzifier] in data_tier

    %% Data Flows
    depression_test:B --> T:fuzzy_evaluator
    fuzzy_evaluator:B --> T:inference_engine
    fuzzy_evaluator:B --> T:rule_engine
    inference_engine:R --> L:fuzzifier
    inference_engine:R --> L:rule_engine
    fuzzifier:B --> T:fuzzy_data
    rule_engine:B --> T:fuzzy_data
    inference_engine:B --> T:operators
    inference_engine:B --> T:defuzzifier
```

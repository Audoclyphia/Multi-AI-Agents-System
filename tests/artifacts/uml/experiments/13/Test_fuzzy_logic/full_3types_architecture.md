<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
architecture-beta
    %% Fuzzy Logic System Architecture
    group user_tier[User Tier]
    service user_app(server)[Depression Test CLI] in user_tier

    group logic_tier[Logic Tier]
    service evaluator(server)[Fuzzy Logic Evaluator] in logic_tier
    service inference_engine(server)[Inference Engine] in logic_tier
    service fuzzifier(server)[Fuzzifier] in logic_tier
    service defuzzifier(server)[Defuzzifier] in logic_tier

    group data_tier[Data Tier]
    service rules(database)[Rules] in data_tier
    service variables(database)[Fuzzy Variables] in data_tier
    service operators(database)[Fuzzy Operators] in data_tier

    %% Data Flow
    user_app:B --> T:evaluator
    evaluator:B --> T:fuzzifier
    fuzzifier:B --> T:inference_engine
    inference_engine:B --> T:defuzzifier
    defuzzifier:B --> T:evaluator

    %% Internal Dependencies
    evaluator:R --> L:rules
    evaluator:R --> L:variables
    inference_engine:R --> L:operators
```

<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
architecture-beta
    %% Fuzzy Logic System Architecture
    group user_tier[User Tier]
    service user_cli(internet)[CLI User] in user_tier

    group entry_tier[Entry Tier]
    service evaluator(server)[FuzzyLogicEvaluator] in entry_tier
    service usecase_app(server)[DepressionTest App] in entry_tier

    group logic_tier[Logic Tier]
    service inference_engine(server)[Inference Engine] in logic_tier
    service fuzzifier(server)[Fuzzifier] in logic_tier
    service defuzzifier(server)[Defuzzifier] in logic_tier
    service operators(server)[Fuzzy Operators] in logic_tier

    group data_tier[Data Tier]
    service rule_data(database)[Rule Data] in data_tier
    service variable_data(database)[Fuzzy Variable Data] in data_tier
    service set_data(database)[Fuzzy Set Data] in data_tier
    service consequent_data(database)[Consequent Data] in data_tier

    %% Lateral constraints within tiers
    evaluator:R -- L:usecase_app
    inference_engine:R -- L:fuzzifier
    fuzzifier:R -- L:defuzzifier
    defuzzifier:R -- L:operators
    rule_data:R -- L:variable_data
    variable_data:R -- L:set_data
    set_data:R -- L:consequent_data

    %% Vertical data flows
    user_cli:B --> T:usecase_app
    usecase_app:B --> T:evaluator
    evaluator:B --> T:inference_engine
    evaluator:B --> T:fuzzifier
    inference_engine:B --> T:defuzzifier
    inference_engine:B --> T:operators
    fuzzifier:B --> T:variable_data
    fuzzifier:B --> T:set_data
    inference_engine:B --> T:rule_data
    inference_engine:B --> T:consequent_data
```

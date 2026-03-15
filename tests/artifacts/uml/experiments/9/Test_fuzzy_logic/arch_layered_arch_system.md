<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=arch_layered -->

```mermaid
architecture-beta
    title Fuzzy Logic System Architecture
    %% User Tier
    group user_tier[User Tier]
        service user_cli(internet)[User CLI]
    end

    %% Application Tier
    group app_tier[Application Tier]
        service fuzzy_evaluator(server)[FuzzyLogicEvaluator]
        service depression_app(server)[DepressionTest]
    end

    %% Core Logic Tier
    group core_logic_tier[Core Logic Tier]
        service inference_engine(server)[Inference Engine]
        service fuzzifier(server)[Fuzzifier]
        service defuzzifier(server)[Defuzzifier]
        service fuzzy_operators(server)[Fuzzy Operators]
    end

    %% Data Model Tier
    group data_model_tier[Data Model Tier]
        service fuzzy_sets(disk)[FuzzySet]
        service fuzzy_variables(disk)[FuzzyVariable]
        service fuzzy_rules(disk)[Rule]
        service rule_consequents(disk)[Consequents]
    end

    %% User to Application connections
    user_cli:B --> T:depression_app

    %% Application to Core Logic connections
    depression_app:B --> T:fuzzy_evaluator
    fuzzy_evaluator:B --> T:inference_engine
    fuzzy_evaluator:R --> L:fuzzifier
    fuzzy_evaluator:R --> L:defuzzifier
    fuzzy_evaluator:R --> L:fuzzy_operators

    %% Core Logic to Data Model connections
    fuzzifier:B --> T:fuzzy_sets
    fuzzifier:R --> L:fuzzy_variables
    inference_engine:B --> T:fuzzy_rules
    defuzzifier:B --> T:fuzzy_variables
    fuzzy_operators:B --> T:fuzzy_rules
    inference_engine:R --> L:rule_consequents
```

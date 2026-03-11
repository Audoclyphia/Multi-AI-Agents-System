<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
architecture-beta
    title Fuzzy Logic System Architecture
    %% 3-Tier Layout: User → Entry Point → Core Logic → Data Model
    group user_tier[User Tier]
        service cli_user(internet)[CLI User]
    end

    group entry_tier[Application Entry Point]
        service evaluator(server)[FuzzyLogicEvaluator]
        service usecase(server)[DepressionTest]
    end

    group core_tier[Fuzzy Logic Core]
        service fuzzifier(server)[Fuzzifier]
        service inference_engine(server)[Inference Engine]
        service defuzzifier(server)[Defuzzifier]
        service operators(server)[Fuzzy Operators]
    end

    group data_tier[Data Model]
        service rule_model(disk)[Rule & Consequents]
        service variable_model(disk)[Fuzzy Variables & Sets]
    end

    %% User interactions
    cli_user:B --> T:usecase
    cli_user:B --> T:evaluator

    %% Entry point to core logic
    usecase:B --> T:fuzzifier
    evaluator:B --> T:inference_engine

    %% Intra-core connections
    inference_engine:L --> R:fuzzifier
    inference_engine:R --> L:operators
    inference_engine:B --> T:defuzzifier

    %% Core logic to data model
    fuzzifier:B --> T:variable_model
    inference_engine:B --> T:rule_model
    defuzzifier:B --> T:variable_model
```

<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=arch_layered -->

```mermaid
architecture-beta
    title Fuzzy Logic System Architecture
    %% 3-tier architecture for a fuzzy logic library with a depression test application.

    group user_tier[User Tier]
        service cli_app(server)[CLI Application]
    end

    group app_tier[Application Tier]
        service evaluator(server)[FuzzyLogic Evaluator]
        service use_case(server)[Depression Test]
    end

    group core_tier[Core Logic Tier]
        service inference_engine(server)[Inference Engine]
        service fuzzifier(server)[Fuzzifier]
        service rule_model(server)[Rule & Variable Model]
        service operators(server)[Fuzzy Operators]
        service defuzzifier(server)[Defuzzifier]
        service consequents(server)[Consequents]
    end

    cli_app:B --> T:use_case
    use_case:B --> T:evaluator
    evaluator:B --> T:fuzzifier
    evaluator:R --> L:inference_engine
    evaluator:R --> L:rule_model
    inference_engine:B --> T:operators
    inference_engine:B --> T:consequents
    inference_engine:B --> T:defuzzifier
    fuzzifier:B --> T:inference_engine
```

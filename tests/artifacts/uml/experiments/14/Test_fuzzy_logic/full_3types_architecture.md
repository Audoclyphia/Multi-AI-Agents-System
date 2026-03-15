<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
architecture-beta
    %% Fuzzy Logic Library Architecture
    %% 3-tier layout: Application -> Core Engine -> Data & Logic Components

    group application_tier[Application Tier]
        service evaluator(server)[FuzzyLogicEvaluator] in application_tier
        service usecase(server)[MADRS DepressionTest] in application_tier

    group engine_tier[Inference Engine Tier]
        service mamdani_engine(server)[Mamdani Engine] in engine_tier
        service sugeno_engine(server)[Sugeno Engine] in engine_tier

    group core_components_tier[Core Components Tier]
        service fuzzifier(server)[Fuzzifier] in core_components_tier
        service operators(server)[Fuzzy Operators] in core_components_tier
        service defuzzifier(server)[Defuzzifier] in core_components_tier
        service data_model(server)[Data Model] in core_components_tier
        service rule_engine(server)[Rule Engine] in core_components_tier

    %% Lateral constraints within tiers
    evaluator:R -- L:usecase
    mamdani_engine:R -- L:sugeno_engine
    fuzzifier:R -- L:operators
    operators:R -- L:defuzzifier
    defuzzifier:R -- L:data_model
    data_model:R -- L:rule_engine

    %% Vertical data flows (Application -> Engine -> Components)
    usecase:B --> T:evaluator
    evaluator:B --> T:mamdani_engine
    evaluator:B --> T:sugeno_engine
    mamdani_engine:B --> T:fuzzifier
    mamdani_engine:B --> T:operators
    mamdani_engine:B --> T:defuzzifier
    mamdani_engine:B --> T:data_model
    mamdani_engine:B --> T:rule_engine
    sugeno_engine:B --> T:fuzzifier
    sugeno_engine:B --> T:operators
    sugeno_engine:B --> T:data_model
    sugeno_engine:B --> T:rule_engine
```

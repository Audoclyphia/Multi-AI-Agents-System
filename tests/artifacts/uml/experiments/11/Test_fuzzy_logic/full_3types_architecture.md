<!-- repo=repo://AbanobEssam19/Test_fuzzy_logic  variation=full_3types -->

```mermaid
architecture-beta
    %% Fuzzy Logic Library - Architecture Diagram
    %% 3-Tier Layout: Use Case -> Core Orchestrator -> Inference & Data Components

    group use_case_tier[Use Case Tier]
        service depression_test(server)[MADRS Depression Test]
    end

    group orchestrator_tier[Orchestrator Tier]
        service evaluator(server)[Fuzzy Logic Evaluator]
    end

    group core_logic_tier[Core Logic Tier]
        service fuzzifier(server)[Fuzzifier]
        service defuzzifier(server)[Defuzzifier]
        service operators(server)[Fuzzy Operators]
        service inference_engines(server)[Inference Engines]
    end

    group data_structures_tier[Data Structures Tier]
        service fuzzy_variable(disk)[Fuzzy Variable]
        service fuzzy_set(disk)[Fuzzy Set]
        service rule(disk)[Fuzzy Rule]
        service consequent(disk)[Rule Consequent]
    end

    %% Data Flows - Use Case to Orchestrator
    depression_test:B --> T:evaluator

    %% Orchestrator to Core Logic
    evaluator:B --> T:fuzzifier
    evaluator:B --> T:defuzzifier
    evaluator:B --> T:operators
    evaluator:B --> T:inference_engines

    %% Core Logic to Data Structures
    fuzzifier:B --> T:fuzzy_set
    defuzzifier:B --> T:fuzzy_variable
    operators:B --> T:inference_engines
    inference_engines:B --> T:consequent

    %% Data Structures Relationships
    rule:B --> T:consequent
    fuzzy_set:R --> L:fuzzy_variable
```

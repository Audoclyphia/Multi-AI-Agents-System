<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=arch_layered -->

```mermaid
architecture-beta
    title Core Module Architecture
    %% Core processing and business-logic modules of the genetic algorithm library.
    %% Organised into 3 tiers: Configuration, Core Engine, and Genetic Operators.

    group config_tier[Configuration Tier]
        service config(cloud)[GA Configuration]
        service chromosome_defs(server)[Chromosome Definitions]
    end

    group engine_tier[Engine Tier]
        service engine(server)[GA Engine]
    end

    group operators_tier[Operators Tier]
        service selection(server)[Selection]
        service crossover(server)[Crossover]
        service mutation(server)[Mutation]
        service replacement(server)[Replacement]
    end

    %% Configuration flow into the engine
    config:B --> T:engine
    chromosome_defs:B --> T:engine

    %% Engine orchestrates the operator lifecycle
    engine:B --> T:selection
    engine:B --> T:crossover
    engine:B --> T:mutation
    engine:B --> T:replacement

    %% Operators are peers within the same tier
    selection:R --> L:crossover
    crossover:R --> L:mutation
    mutation:R --> L:replacement
```

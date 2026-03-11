<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=arch_layered -->

```mermaid
architecture-beta
    title Genetic Algorithm Library Architecture

    group user_tier[User Tier]
        service user_interface(internet)[User Interface]
    end

    group application_tier[Application Tier]
        service ga_engine(server)[GA Engine]
        service ga_config(server)[GA Configuration]
        service chromosome_core(server)[Chromosome Core]
        service artistic_ui(server)[Artistic UI]
        service selection_ops(server)[Selection Operators]
        service crossover_ops(server)[Crossover Operators]
        service mutation_ops(server)[Mutation Operators]
        service replacement_ops(server)[Replacement Operators]
    end

    group data_tier[Data Tier]
        service chromosome_factories(disk)[Chromosome Factories]
        service operator_factories(disk)[Operator Factories]
    end

    %% User interaction
    user_interface:B --> T:artistic_ui

    %% Use case to core engine
    artistic_ui:B --> T:ga_engine

    %% Configuration to engine
    ga_config:B --> T:ga_engine

    %% Engine orchestration
    ga_engine:B --> T:chromosome_core
    ga_engine:R --> L:selection_ops
    selection_ops:R --> L:crossover_ops
    crossover_ops:R --> L:mutation_ops
    mutation_ops:R --> L:replacement_ops

    %% Operators work with chromosomes
    selection_ops:B --> T:chromosome_core
    crossover_ops:B --> T:chromosome_core
    mutation_ops:B --> T:chromosome_core
    replacement_ops:B --> T:chromosome_core

    %% Factories provide implementations
    chromosome_factories:T --> B:chromosome_core
    operator_factories:T --> B:selection_ops
    operator_factories:T --> B:crossover_ops
    operator_factories:T --> B:mutation_ops
    operator_factories:T --> B:replacement_ops
```

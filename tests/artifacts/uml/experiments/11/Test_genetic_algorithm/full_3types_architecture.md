<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
architecture-beta
    group user_tier[User Tier]
        service artistic_ui(server)[Artistic Approximation UI]
    end

    group core_tier[Core GA Engine]
        service ga_engine(server)[GA Engine]
        service selection(server)[Selection Operators]
        service crossover(server)[Crossover Operators]
        service mutation(server)[Mutation Operators]
        service replacement(server)[Replacement Operators]
    end

    group data_tier[Data Models]
        service chromosomes(database)[Chromosome Models]
        service factories(disk)[Chromosome Factories]
        service config(database)[GA Configuration]
    end

    artistic_ui:B --> T:ga_engine

    ga_engine:R --> L:selection
    ga_engine:R --> L:crossover
    ga_engine:R --> L:mutation
    ga_engine:R --> L:replacement

    ga_engine:B --> T:config
    selection:B --> T:chromosomes
    crossover:B --> T:chromosomes
    mutation:B --> T:chromosomes
    factories:B --> T:chromosomes
```

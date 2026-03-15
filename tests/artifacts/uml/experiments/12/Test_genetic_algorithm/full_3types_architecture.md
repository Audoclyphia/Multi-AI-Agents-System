<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
architecture-beta
    %% Genetic Algorithm Library Architecture
    group client_tier[Client Tier]
    service user_app(internet)[User Application] in client_tier

    group engine_tier[Engine Tier]
    service ga_engine(server)[GA Engine] in engine_tier

    group operator_tier[Operator Tier]
    service selection(server)[Selection] in operator_tier
    service crossover(server)[Crossover] in operator_tier
    service mutation(server)[Mutation] in operator_tier
    service replacement(server)[Replacement] in operator_tier

    group representation_tier[Representation Tier]
    service chromosome(server)[Chromosome] in representation_tier
    service factory(server)[Factory] in representation_tier

    %% Client uses the engine
    user_app:B --> T:ga_engine

    %% Engine orchestrates operators
    ga_engine:B --> T:selection
    ga_engine:B --> T:crossover
    ga_engine:B --> T:mutation
    ga_engine:B --> T:replacement

    %% Operators work on representations
    selection:B --> T:chromosome
    crossover:B --> T:chromosome
    mutation:B --> T:chromosome
    replacement:B --> T:chromosome

    %% Factories create chromosomes
    factory:B --> T:chromosome
```

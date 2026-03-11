<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
architecture-beta
    %% Genetic Algorithm Library Architecture
    group user_tier[User Tier]
    service user_app(internet)[User Application] in user_tier

    group core_engine_tier[Core Engine Tier]
    service engine(server)[GA Engine] in core_engine_tier
    service config(server)[Configuration] in core_engine_tier

    group operators_tier[Operators Tier]
    service selection(server)[Selection] in operators_tier
    service crossover(server)[Crossover] in operators_tier
    service mutation(server)[Mutation] in operators_tier
    service replacement(server)[Replacement] in operators_tier

    group representation_tier[Representation Tier]
    service chromosomes(server)[Chromosomes] in representation_tier
    service factories(server)[Factories] in representation_tier

    group usecase_tier[Use Case Tier]
    service image_approx(server)[Image Approximation] in usecase_tier

    %% Data Flows
    user_app:B --> T:engine
    engine:B --> T:config
    engine:B --> T:selection
    engine:B --> T:crossover
    engine:B --> T:mutation
    engine:B --> T:replacement
    selection:B --> T:chromosomes
    crossover:B --> T:chromosomes
    mutation:B --> T:chromosomes
    replacement:B --> T:chromosomes
    chromosomes:R --> L:factories
    engine:B --> T:image_approx
```

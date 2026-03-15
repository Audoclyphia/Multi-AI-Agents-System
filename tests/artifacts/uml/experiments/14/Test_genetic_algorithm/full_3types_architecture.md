<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
architecture-beta
    %% Genetic Algorithm Library Architecture
    group user_tier[User Tier]
    service artistic_ui(server)[Artistic UI] in user_tier

    group core_tier[Core GA Tier]
    service engine(server)[GA Engine] in core_tier
    service config(server)[Configuration] in core_tier
    service chromosomes(server)[Chromosomes] in core_tier
    service operators(server)[Operators] in core_tier

    group support_tier[Support Tier]
    service fitness_func(cloud)[Fitness Functions] in support_tier
    service factories(cloud)[Factories] in support_tier

    %% Vertical data flows
    artistic_ui:B --> T:engine
    engine:B --> T:fitness_func
    engine:B --> T:factories
    config:B --> T:engine
    chromosomes:B --> T:engine
    operators:B --> T:engine

    %% Lateral constraints within tiers
    engine:R -- L:config
    config:R -- L:chromosomes
    chromosomes:R -- L:operators
    fitness_func:R -- L:factories
```

<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
architecture-beta
    title Genetic Algorithm Library Architecture
    
    %% Client/User Tier
    group client_tier[Client Tier]
        service user_app(internet)[User Application]
    end

    %% Core GA Engine Tier
    group engine_tier[GA Engine Tier]
        service ga_engine(server)[GA Engine]
        service config(server)[GA Configuration]
    end

    %% Operators Tier
    group operators_tier[Operators Tier]
        service selection(server)[Selection]
        service crossover(server)[Crossover]
        service mutation(server)[Mutation]
        service replacement(server)[Replacement]
    end

    %% Representation Tier
    group representation_tier[Representation Tier]
        service chromosome(disk)[Chromosome]
        service factory(disk)[Factory]
    end

    %% Use Case Tier
    group usecase_tier[Use Case Tier]
        service artistic_image(disk)[Artistic Image Approximation]
    end

    %% Data Flows
    %% User to Engine
    user_app:B --> T:ga_engine
    
    %% Engine to Configuration
    ga_engine:R --> L:config
    
    %% Engine to Operators
    ga_engine:B --> T:selection
    ga_engine:B --> T:crossover
    ga_engine:B --> T:mutation
    ga_engine:B --> T:replacement
    
    %% Operators to Representation
    selection:B --> T:chromosome
    crossover:B --> T:chromosome
    mutation:B --> T:chromosome
    replacement:B --> T:chromosome
    
    %% Factory to Chromosome
    factory:B --> T:chromosome
    
    %% Use Case to Representation
    artistic_image:B --> T:chromosome
    artistic_image:R --> L:factory
    
    %% Operators coordination (peer connections)
    selection:R --> L:crossover
    crossover:R --> L:mutation
    mutation:R --> L:replacement
```

<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
architecture-beta
    title Genetic Algorithm Framework Architecture
    group user_tier[User Tier]
        service user_ui(internet)[User / UI]
    end

    group entry_tier[Application Tier]
        service ga_engine(server)[GA Engine]
        service artistic_ui(server)[Artistic UI]
    end

    group core_logic_tier[Core Logic Tier]
        service chromosome_models(server)[Chromosome Models]
        service operators(server)[Genetic Operators]
        service factories(server)[Factories]
    end

    group data_tier[Data Tier]
        service config(disk)[Configuration]
    end

    user_ui:B --> T:artistic_ui
    artistic_ui:B --> T:ga_engine
    ga_engine:B --> T:chromosome_models
    ga_engine:B --> T:operators
    ga_engine:B --> T:factories
    chromosome_models:B --> T:config
    operators:B --> T:config
    factories:R --> L:chromosome_models
    factories:R --> L:operators
```

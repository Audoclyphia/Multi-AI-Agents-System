<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
architecture-beta
    %% Genetic Algorithm Library Architecture
    group client_tier[Client Tier]
    service user_ui(internet)[User UI] in client_tier

    group application_tier[Application Tier]
    service ga_engine(server)[GA Engine] in application_tier
    service operators(server)[Operators] in application_tier
    service chromosome_core(server)[Chromosome Core] in application_tier

    group data_tier[Data Tier]
    service config(disk)[Configuration] in data_tier
    service usecase_data(disk)[Use Case Data] in data_tier

    %% Connections
    user_ui:B --> T:ga_engine
    ga_engine:B --> T:operators
    ga_engine:B --> T:chromosome_core
    ga_engine:B --> T:config
    operators:R --> L:chromosome_core
```

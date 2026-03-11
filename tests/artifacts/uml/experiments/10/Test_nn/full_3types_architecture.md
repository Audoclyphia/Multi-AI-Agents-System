<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
architecture-beta
    title Neural Network Library Architecture
    group user_tier[User Tier]
        service user_app(internet)[User Application]
    end

    group app_tier[Application Tier]
        service neural_network(server)[Neural Network Core]
        service use_case_main(server)[Housing Prediction]
    end

    group data_tier[Data Tier]
        service data_loader(disk)[Data Loader]
        service preprocessor(disk)[Preprocessor]
        service dataset_models(disk)[Dataset Models]
    end

    %% User interacts with the prediction use case
    user_app:B --> T:use_case_main

    %% Use case loads data and uses neural network
    use_case_main:B --> T:data_loader
    use_case_main:B --> T:preprocessor
    use_case_main:R --> L:neural_network

    %% Data flow from raw data to processing
    data_loader:R --> L:dataset_models
    dataset_models:B --> T:preprocessor
```

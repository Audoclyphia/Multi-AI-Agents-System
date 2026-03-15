<!-- repo=repo://AbanobEssam19/Test_nn  variation=arch_layered -->

```mermaid
architecture-beta
    title Neural Network Library System Architecture
    %% User Tier - Contains the application user
    group user_tier[User Tier]
        service user(internet)[User]
    end

    %% Application Tier - Core neural network library and use case application
    group app_tier[Application Tier]
        service housing_app(server)[Housing Prediction App]
        service nn_core(server)[Neural Network Core]
        service nn_layers(server)[Layer & Activation]
        service nn_optimizers(server)[Optimizer]
    end

    %% Data Tier - Data handling and preprocessing modules
    group data_tier[Data Tier]
        service data_loader(disk)[Data Loader]
        service preprocessor(disk)[Preprocessor]
        service dataset_manager(disk)[Dataset Manager]
    end

    %% Data flows: User interacts with the application
    user:B --> T:housing_app

    %% Data flows: Application orchestrates neural network training
    housing_app:B --> T:nn_core
    housing_app:B --> T:data_loader
    housing_app:B --> T:preprocessor

    %% Data flows: Neural network core uses its components
    nn_core:B --> T:nn_layers
    nn_core:B --> T:nn_optimizers

    %% Data flows: Data processing pipeline
    data_loader:R --> L:preprocessor
    preprocessor:R --> L:dataset_manager

    %% Data flows: Application consumes processed data
    dataset_manager:T --> B:housing_app
```

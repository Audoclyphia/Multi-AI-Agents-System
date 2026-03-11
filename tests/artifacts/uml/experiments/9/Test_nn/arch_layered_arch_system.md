<!-- repo=repo://AbanobEssam19/Test_nn  variation=arch_layered -->

```mermaid
architecture-beta
    title System-Level Architecture
    %% User/Client Tier - External actor interacts with the use case application.
    group user_tier[User Tier]
        service user(internet)[User]
    end

    %% Entry-Point Tier - Main application that orchestrates data loading, preprocessing, and neural network training.
    group entry_tier[Entry Point Tier]
        service main_app(server)[Main Application]
    end

    %% Business Logic Tier - Core neural network components grouped by function.
    group business_tier[Business Logic Tier]
        %% Data Pipeline: Loads and prepares the dataset.
        group data_pipeline[Data Pipeline]
            service data_loader(server)[DataLoader]
            service preprocessor(server)[Preprocessor]
        end

        %% Neural Network Core: Manages the network lifecycle.
        service neural_network(server)[NeuralNetwork]

        %% ML Components: Activation functions, loss, and optimization.
        group ml_components[ML Components]
            service activations(server)[Activations]
            service loss_functions(server)[Loss Functions]
            service optimizer(server)[Optimizer]
        end

        %% Network Building Blocks: Layers and configuration.
        group network_building[Network Building]
            service layers(server)[Layers]
            service config(server)[Network Config]
        end
    end

    %% Data Tier - Stores raw and processed data.
    group data_tier[Data Tier]
        service raw_dataset(database)[Raw Dataset]
        service processed_data(database)[Processed Dataset]
    end

    %% External Systems Tier - External dependencies.
    group external_tier[External Systems]
        service csv_file(cloud)[CSV File]
    end

    %% Data Flow Connections
    %% User initiates the prediction use case.
    user:B --> T:main_app

    %% Main application orchestrates the data pipeline.
    main_app:B --> T:data_loader
    main_app:B --> T:preprocessor

    %% Data pipeline loads from external file and produces processed data.
    data_loader:B --> T:csv_file
    data_loader:R --> L:preprocessor
    preprocessor:B --> T:raw_dataset
    preprocessor:B --> T:processed_data

    %% Main application uses the neural network core.
    main_app:B --> T:neural_network

    %% Neural network core depends on ML components and building blocks.
    neural_network:B --> T:ml_components
    neural_network:B --> T:network_building

    %% Internal connections within ML Components tier.
    activations:R --> L:loss_functions
    loss_functions:R --> L:optimizer

    %% Internal connections within Network Building tier.
    layers:R --> L:config

    %% Neural network reads processed data.
    neural_network:B --> T:processed_data
```

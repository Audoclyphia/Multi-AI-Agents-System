<!-- repo=repo://AbanobEssam19/Test_ml  variation=arch_layered -->

```mermaid
architecture-beta
    title Test_ml - System Architecture
    group user_tier[User Tier]
        service user_client(internet)[User / Client]
        service batch_test(server)[Batch Test Script]
    end

    group app_tier[Application Tier]
        service training_pipeline(server)[Training Pipeline]
        service inference_service(server)[Inference Service]
        service realtime_cam(server)[Real-time Camera]
    end

    group data_tier[Data & Models Tier]
        service data_module(disk)[Data Module]
        service features_module(disk)[Features Module]
        service models_module(server)[Models Module]
        service app_module(cloud)[App Module]
    end

    service report_generator(cloud)[Report Generator]

    %% User interactions
    user_client:B --> T:inference_service
    user_client:B --> T:realtime_cam
    batch_test:B --> T:inference_service

    %% Training pipeline flow
    training_pipeline:B --> T:data_module
    training_pipeline:B --> T:features_module
    training_pipeline:B --> T:models_module

    %% Inference dependencies
    inference_service:B --> T:models_module
    inference_service:B --> T:features_module
    inference_service:R --> L:app_module

    %% Real-time camera flow
    realtime_cam:B --> T:inference_service

    %% Internal module dependencies
    data_module:R --> L:features_module
    features_module:R --> L:models_module

    %% Reporting
    models_module:B --> T:report_generator
```

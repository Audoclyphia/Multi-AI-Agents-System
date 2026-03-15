<!-- repo=repo://AbanobEssam19/Test_ml  variation=arch_layered -->

```mermaid
architecture-beta
    title Core Module Architecture

    %% Orchestration Tier
    group orchestration_tier[Orchestration]
        service train_pipeline(server)[Training Pipeline]
    end

    %% Data & Feature Processing Tier
    group processing_tier[Data & Feature Processing]
        service data_loader(server)[Data Loader]
        service augmentation(server)[Data Augmentation]
        service feature_extractor(server)[Feature Extractor]
        service pca_reducer(server)[PCA Reducer]
        service preprocessor(server)[Image Preprocessor]
    end

    %% Model Tier
    group model_tier[Model Layer]
        service knn_model(server)[KNN Model]
        service svm_model(server)[SVM Model]
        service model_evaluator(server)[Model Evaluator]
    end

    %% Inference Tier
    group inference_tier[Inference]
        service inference_module(server)[Inference Module]
        service realtime_cam(server)[Realtime Camera]
        service batch_tester(server)[Batch Tester]
    end

    %% Support Tier
    group support_tier[Support]
        service config_settings(disk)[Configuration]
        service report_generator(disk)[Report Generator]
    end

    %% Core orchestration flow
    train_pipeline:B --> T:data_loader
    train_pipeline:B --> T:feature_extractor
    train_pipeline:B --> T:knn_model
    train_pipeline:B --> T:svm_model
    train_pipeline:B --> T:model_evaluator

    %% Data & feature processing flow
    data_loader:R --> L:augmentation
    data_loader:B --> T:feature_extractor
    feature_extractor:R --> L:pca_reducer
    feature_extractor:B --> T:knn_model
    feature_extractor:B --> T:svm_model

    %% Model evaluation flow
    knn_model:R --> L:model_evaluator
    svm_model:R --> L:model_evaluator
    model_evaluator:B --> T:report_generator

    %% Inference flow
    knn_model:B --> T:inference_module
    svm_model:B --> T:inference_module
    inference_module:R --> L:realtime_cam
    inference_module:R --> L:batch_tester
    preprocessor:B --> T:inference_module

    %% Support connections
    config_settings:T --> B:train_pipeline
    config_settings:T --> B:inference_module
```

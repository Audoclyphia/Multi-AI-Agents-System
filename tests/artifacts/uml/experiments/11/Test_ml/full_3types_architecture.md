<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
architecture-beta
    %% Architecture Diagram for Test_ml - Material Classification System
    group user_tier[User Tier]
        service user_client(internet)[User]
        service batch_tester(internet)[Batch Tester]
    end

    group entry_tier[Entry Tier]
        service training_entry(server)[Training Pipeline]
        service inference_entry(server)[Inference Pipeline]
        service realtime_entry(server)[Realtime Camera]
    end

    group processing_tier[Processing Tier]
        service data_loader(disk)[Data Loader]
        service preprocessor(disk)[Image Preprocessor]
        service augmentor(disk)[Data Augmentor]
        service feature_extractor(server)[Feature Extractor]
        service pca_reducer(server)[PCA Reducer]
    end

    group model_tier[Model Tier]
        service svm_trainer(server)[SVM Trainer]
        service knn_trainer(server)[KNN Trainer]
        service model_evaluator(server)[Model Evaluator]
        service inference_engine(server)[Inference Engine]
    end

    group data_tier[Data Tier]
        service config_settings(disk)[Configuration]
        service trained_models(disk)[Saved Models]
        service report_generator(disk)[Report Generator]
    end

    %% User Tier to Entry Tier connections
    user_client:B --> T:realtime_entry
    batch_tester:B --> T:inference_entry

    %% Entry Tier to Processing Tier connections
    training_entry:B --> T:data_loader
    inference_entry:B --> T:preprocessor
    realtime_entry:B --> T:preprocessor

    %% Processing Tier internal flows
    data_loader:R --> L:augmentor
    augmentor:B --> T:feature_extractor
    preprocessor:B --> T:feature_extractor
    feature_extractor:B --> T:pca_reducer

    %% Processing to Model Tier connections
    pca_reducer:B --> T:svm_trainer
    pca_reducer:B --> T:knn_trainer
    svm_trainer:R --> L:knn_trainer
    knn_trainer:B --> T:model_evaluator
    svm_trainer:B --> T:model_evaluator
    model_evaluator:B --> T:inference_engine

    %% Model Tier to Data Tier connections
    svm_trainer:B --> T:trained_models
    knn_trainer:B --> T:trained_models
    inference_engine:B --> T:trained_models
    model_evaluator:B --> T:report_generator

    %% Configuration access
    training_entry:B --> T:config_settings
    inference_entry:B --> T:config_settings
    realtime_entry:B --> T:config_settings
```

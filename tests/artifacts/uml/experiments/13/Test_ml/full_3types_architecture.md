<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
architecture-beta
    %% Material Classification ML Pipeline
    group user_tier[User Tier]
    service user_client(internet)[User Client] in user_tier
    service batch_test(internet)[Batch Test Script] in user_tier

    group orchestration_tier[Orchestration Tier]
    service train_pipeline(server)[Training Pipeline] in orchestration_tier
    service inference_module(server)[Inference Module] in orchestration_tier
    service realtime_cam(server)[Realtime Camera] in orchestration_tier

    group processing_tier[Processing Tier]
    service data_loader(server)[Data Loader] in processing_tier
    service augmentor(server)[Data Augmentor] in processing_tier
    service preprocessor(server)[Image Preprocessor] in processing_tier
    service feature_extractor(server)[Feature Extractor] in processing_tier
    service pca_reducer(server)[PCA Reducer] in processing_tier

    group model_tier[Model Tier]
    service svm_model(server)[SVM Model] in model_tier
    service knn_model(server)[KNN Model] in model_tier
    service evaluator(server)[Model Evaluator] in model_tier

    group config_tier[Configuration Tier]
    service settings_config(server)[Settings Config] in config_tier
    service report_generator(server)[Report Generator] in config_tier

    %% User interactions
    user_client:B --> T:realtime_cam
    batch_test:B --> T:inference_module

    %% Training flow
    train_pipeline:B --> T:data_loader
    data_loader:R --> L:augmentor
    augmentor:B --> T:preprocessor
    preprocessor:B --> T:feature_extractor
    feature_extractor:B --> T:pca_reducer
    pca_reducer:B --> T:svm_model
    pca_reducer:R --> L:knn_model
    svm_model:B --> T:evaluator
    knn_model:B --> T:evaluator
    evaluator:R --> L:report_generator

    %% Inference flow
    realtime_cam:B --> T:inference_module
    inference_module:B --> T:preprocessor
    inference_module:R --> L:feature_extractor
    inference_module:R --> L:svm_model
    inference_module:R --> L:knn_model

    %% Configuration access
    train_pipeline:R --> L:settings_config
    inference_module:R --> L:settings_config
```

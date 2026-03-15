<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
architecture-beta
    %% Material Classification ML Pipeline Architecture
    group user_tier[User Tier]
    service batch_test(disk)[Batch Test Script] in user_tier
    service realtime_cam(internet)[Real-time Camera] in user_tier
    service training_script(disk)[Training Script] in user_tier

    group processing_tier[Processing Tier]
    service data_loader(server)[Data Loader] in processing_tier
    service preprocessor(server)[Image Preprocessor] in processing_tier
    service augmentor(server)[Data Augmentor] in processing_tier
    service feature_extractor(server)[Feature Extractor] in processing_tier
    service pca_reducer(server)[PCA Reducer] in processing_tier

    group model_tier[Model Tier]
    service svm_trainer(server)[SVM Trainer] in model_tier
    service knn_trainer(server)[KNN Trainer] in model_tier
    service evaluator(server)[Model Evaluator] in model_tier
    service inference(server)[Model Inference] in model_tier

    group config_tier[Configuration Tier]
    service settings(server)[Configuration] in config_tier
    service report_generator(server)[Report Generator] in config_tier

    %% Lateral constraints within tiers
    data_loader:R -- L:preprocessor
    preprocessor:R -- L:augmentor
    augmentor:R -- L:feature_extractor
    feature_extractor:R -- L:pca_reducer
    svm_trainer:R -- L:knn_trainer
    knn_trainer:R -- L:evaluator
    evaluator:R -- L:inference
    settings:R -- L:report_generator

    %% Primary data flows
    training_script:B --> T:data_loader
    data_loader:B --> T:preprocessor
    preprocessor:B --> T:augmentor
    augmentor:B --> T:feature_extractor
    feature_extractor:B --> T:pca_reducer
    pca_reducer:B --> T:svm_trainer
    pca_reducer:B --> T:knn_trainer
    svm_trainer:B --> T:evaluator
    knn_trainer:B --> T:evaluator

    %% Inference flows
    realtime_cam:B --> T:inference
    batch_test:B --> T:inference

    %% Configuration flows
    inference:T -- B:settings
    realtime_cam:T -- B:settings
    batch_test:T -- B:settings
    training_script:T -- B:settings

    %% Reporting flow
    evaluator:B --> T:report_generator
```

<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
architecture-beta
    %% Machine Learning Pipeline Architecture
    group user_tier[User Tier]
    service batch_test(internet)[Batch Test Script] in user_tier
    service realtime_cam(internet)[Real-time Camera] in user_tier

    group app_tier[Application Tier]
    service train_pipeline(server)[Training Pipeline] in app_tier
    service inference_module(server)[Inference Module] in app_tier
    service preprocess_module(server)[Preprocessing Module] in app_tier

    group data_tier[Data Tier]
    service data_loader(database)[Data Loader] in data_tier
    service data_augmentation(database)[Data Augmentation] in data_tier

    group features_tier[Features Tier]
    service feature_extractor(server)[Feature Extractor] in features_tier
    service pca_reducer(server)[PCA Reducer] in features_tier

    group models_tier[Models Tier]
    service svm_trainer(server)[SVM Trainer] in models_tier
    service knn_trainer(server)[KNN Trainer] in models_tier
    service evaluator(server)[Model Evaluator] in models_tier

    group config_tier[Configuration Tier]
    service settings(disk)[Configuration Settings] in config_tier

    %% User to Application connections
    batch_test:B --> T:inference_module
    realtime_cam:B --> T:inference_module

    %% Application Tier internal flow
    inference_module:B --> T:preprocess_module
    preprocess_module:B --> T:feature_extractor

    %% Training Pipeline to Data flow
    train_pipeline:B --> T:data_loader
    data_loader:B --> T:data_augmentation
    data_augmentation:B --> T:feature_extractor

    %% Features to Models flow
    feature_extractor:B --> T:pca_reducer
    pca_reducer:B --> T:svm_trainer
    pca_reducer:B --> T:knn_trainer

    %% Models Tier internal flow
    svm_trainer:B --> T:evaluator
    knn_trainer:B --> T:evaluator

    %% Configuration dependencies
    settings:T --> B:train_pipeline
    settings:T --> B:inference_module
    settings:T --> B:preprocess_module
```

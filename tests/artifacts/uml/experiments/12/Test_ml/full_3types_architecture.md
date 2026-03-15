<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
architecture-beta
    %% Test_ml Repository Architecture
    group user_tier[User Tier]
    service batch_test(cloud)[Batch Test] in user_tier
    service realtime_cam(internet)[Real-time Camera] in user_tier

    group app_tier[Application Tier]
    service training_pipeline(server)[Training Pipeline] in app_tier
    service inference_service(server)[Inference Service] in app_tier

    group processing_tier[Processing Tier]
    service data_loader(server)[Data Loader] in processing_tier
    service augmentor(server)[Augmentor] in processing_tier
    service preprocessor(server)[Preprocessor] in processing_tier
    service feature_extractor(server)[Feature Extractor] in processing_tier
    service pca_reducer(server)[PCA Reducer] in processing_tier

    group model_tier[Model Tier]
    service knn_model(server)[KNN Model] in model_tier
    service svm_model(server)[SVM Model] in model_tier
    service evaluator(server)[Evaluator] in model_tier

    %% User to Application tier
    batch_test:B --> T:inference_service
    realtime_cam:B --> T:inference_service

    %% Application to Processing tier
    training_pipeline:B --> T:data_loader
    inference_service:B --> T:preprocessor

    %% Processing tier internal flows (training)
    data_loader:R --> L:augmentor
    augmentor:R --> L:preprocessor
    preprocessor:R --> L:feature_extractor
    feature_extractor:R --> L:pca_reducer

    %% Processing to Model tier (training)
    pca_reducer:B --> T:knn_model
    pca_reducer:B --> T:svm_model

    %% Model tier internal flows
    knn_model:R --> L:svm_model
    svm_model:R --> L:evaluator

    %% Model to Application tier
    knn_model:T --> B:training_pipeline
    svm_model:T --> B:training_pipeline
    evaluator:T --> B:training_pipeline

    %% Processing to Model tier (inference)
    preprocessor:B --> T:feature_extractor
    feature_extractor:B --> T:pca_reducer
    pca_reducer:T --> B:knn_model
    pca_reducer:T --> B:svm_model

    %% Model to Application tier (inference results)
    knn_model:T --> B:inference_service
    svm_model:T --> B:inference_service
```

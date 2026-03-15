<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
architecture-beta
    %% 3-tier layout: User/Entry -> Business Logic -> Data/Output
    group user_entry_tier[User / Entry Tier]
        service realtime_cam(internet)[Realtime Camera]
        service batch_test(server)[Batch Test]
    end

    group business_logic_tier[Business Logic Tier]
        service training_pipeline(server)[Training Pipeline]
        service inference_module(server)[Inference Module]
        service feature_extractor(server)[Feature Extractor]
        service model_trainer_svm(server)[SVM Trainer]
        service model_trainer_knn(server)[KNN Trainer]
        service data_loader(server)[Data Loader]
        service preprocessor(server)[Image Preprocessor]
        service augmentor(server)[Data Augmentor]
    end

    group data_output_tier[Data / Output Tier]
        service pca_reducer(database)[PCA Reducer]
        service model_store(disk)[Model Store]
        service report_generator(cloud)[Report Generator]
        service config_store(disk)[Config Store]
    end

    %% User/Entry -> Business Logic connections
    realtime_cam:B --> T:inference_module
    batch_test:B --> T:inference_module

    %% Business Logic internal (peer) connections - left to right flow
    training_pipeline:R --> L:data_loader
    data_loader:R --> L:augmentor
    augmentor:R --> L:preprocessor
    preprocessor:R --> L:feature_extractor
    feature_extractor:R --> L:pca_reducer
    pca_reducer:T --> B:model_trainer_svm
    pca_reducer:T --> B:model_trainer_knn
    model_trainer_svm:R --> L:model_trainer_knn
    model_trainer_svm:T --> B:model_store
    model_trainer_knn:T --> B:model_store

    %% Business Logic -> Data/Output connections
    inference_module:B --> T:model_store
    inference_module:R --> L:config_store
    training_pipeline:B --> T:report_generator
```

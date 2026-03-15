<!-- repo=repo://AbanobEssam19/Test_ml  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "Pipeline Orchestration"
        participant Pipeline as "Pipeline (train.py)"
    end
    box "Data Layer"
        participant DataLoader as "DataLoader"
        participant Augmentor as "Augmentor"
    end
    box "Feature Layer"
        participant FeatureExtractor as "FeatureExtractor"
        participant PCAReducer as "PCAFeatureReducer"
    end
    box "Model Layer"
        participant SVMModel as "SvmModel"
        participant KNNModel as "KnnModel"
        participant Evaluator as "Model Evaluator"
    end

    %% Data ingestion and augmentation
    Pipeline->>+DataLoader: load_data(split='train')
    DataLoader-->>-Pipeline: raw_images#59; labels
    Pipeline->>+Augmentor: augment_images(raw_images)
    Augmentor-->>-Pipeline: augmented_images

    %% Feature extraction and reduction
    Pipeline->>+FeatureExtractor: extract_features(augmented_images)
    FeatureExtractor-->>-Pipeline: raw_features
    Pipeline->>+PCAReducer: fit_transform(raw_features)
    PCAReducer-->>-Pipeline: reduced_features

    %% Model training and evaluation (parallel paths)
    par SVM Training
        Pipeline->>+SVMModel: train(reduced_features#59; labels)
        SVMModel-->>-Pipeline: svm_trained_model
    and KNN Training
        Pipeline->>+KNNModel: train(reduced_features#59; labels)
        KNNModel-->>-Pipeline: knn_trained_model
    end

    %% Model evaluation and persistence
    note over Pipeline: Evaluate both models
    Pipeline->>+Evaluator: evaluate(svm_trained_model#59; test_data)
    Evaluator-->>-Pipeline: svm_metrics
    Pipeline->>+Evaluator: evaluate(knn_trained_model#59; test_data)
    Evaluator-->>-Pipeline: knn_metrics
    note over Pipeline: Persist best model
    Pipeline->>SVMModel: save_model(best_model_path)
    Pipeline->>KNNModel: save_model(best_model_path)
```

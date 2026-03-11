<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Pipeline Orchestration"
        participant Main as Main (train.py)
        participant DataLoader as DataLoader
        participant Preprocess as Preprocess Pipeline
        participant FeatureExtractor as FeatureExtractor
        participant PCAFeatureReducer as PCAFeatureReducer
        participant KnnModel as KnnModel
        participant SvmModel as SvmModel
        participant Evaluator as Model Evaluator
    end

    Main->>+DataLoader: load_data()
    DataLoader-->>-Main: images#59; labels

    Main->>+Preprocess: preprocess_images(images)
    Preprocess-->>-Main: processed_images

    Main->>+FeatureExtractor: extract_features(processed_images)
    FeatureExtractor-->>-Main: feature_vectors

    Main->>+PCAFeatureReducer: fit_transform(feature_vectors)
    PCAFeatureReducer-->>-Main: reduced_features

    par Train KNN
        Main->>+KnnModel: train(reduced_features#59; labels)
        KnnModel-->>-Main: knn_model
    and Train SVM
        Main->>+SvmModel: train(reduced_features#59; labels)
        SvmModel-->>-Main: svm_model
    end

    Main->>+Evaluator: evaluate(knn_model#59; svm_model#59; test_data)
    Evaluator-->>-Main: evaluation_metrics
```

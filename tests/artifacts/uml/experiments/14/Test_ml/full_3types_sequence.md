<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Pipeline Orchestration"
        participant Main as "DataLoader (main)"
    end
    box "Data Processing"
        participant DataLoader as "DataLoader"
        participant Augmentor as "Augmentor"
        participant Preprocess as "Preprocess Module"
    end
    box "Feature Engineering"
        participant FeatureExtractor as "FeatureExtractor"
        participant PCAFeatureReducer as "PCAFeatureReducer"
    end
    box "Models"
        participant KnnModel as "KnnModel"
        participant SvmModel as "SvmModel"
        participant Evaluate as "Evaluation Module"
    end
    box "Inference"
        participant Inference as "Inference Module (Predict)"
    end

    Main->>+DataLoader: __init__(config_path)
    DataLoader-->>-Main: DataLoader instance

    Main->>+Augmentor: __init__(aug_params)
    Augmentor-->>-Main: Augmentor instance

    Main->>+Preprocess: preprocess_images(data)
    Preprocess-->>-Main: processed_images

    Main->>+FeatureExtractor: __init__(model_name)
    FeatureExtractor-->>-Main: FeatureExtractor instance

    Main->>FeatureExtractor: extract_features(processed_images)
    FeatureExtractor-->>Main: raw_features

    Main->>+PCAFeatureReducer: __init__(n_components)
    PCAFeatureReducer-->>-Main: PCAFeatureReducer instance

    Main->>PCAFeatureReducer: fit_transform(raw_features)
    PCAFeatureReducer-->>Main: reduced_features

    Main->>+KnnModel: __init__(k, threshold)
    KnnModel-->>-Main: KnnModel instance

    Main->>KnnModel: train(reduced_features, labels)
    KnnModel-->>Main: trained_knn_model

    Main->>+SvmModel: __init__(kernel, C, threshold)
    SvmModel-->>-Main: SvmModel instance

    Main->>SvmModel: train(reduced_features, labels)
    SvmModel-->>Main: trained_svm_model

    Main->>+Evaluate: evaluate_model(trained_knn_model, test_data)
    Evaluate-->>-Main: knn_metrics

    Main->>Evaluate: evaluate_model(trained_svm_model, test_data)
    Evaluate-->>Main: svm_metrics

    Main->>+Inference: Predict(model_path, input_image)
    Inference-->>-Main: prediction_result
```

<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Pipeline"
        participant Main as "train.py#main"
        participant DataLoader as "DataLoader"
        participant Augmentor as "Augmentor"
        participant FeatureExtractor as "FeatureExtractor"
        participant PCAReducer as "PCAFeatureReducer"
        participant KnnModel as "KnnModel"
        participant SvmModel as "SvmModel"
        participant Evaluator as "models/evaluate.py"
    end
    box "Configuration"
        participant Settings as "Settings"
    end

    %% Initialization
    Main->>+Settings: __init__()
    Settings-->>-Main: Settings object

    Main->>+DataLoader: __init__(settings)
    DataLoader-->>-Main: DataLoader object

    Main->>+Augmentor: __init__()
    Augmentor-->>-Main: Augmentor object

    Main->>+FeatureExtractor: __init__()
    FeatureExtractor-->>-Main: FeatureExtractor object

    Main->>+PCAReducer: __init__()
    PCAReducer-->>-Main: PCAFeatureReducer object

    %% Data Loading and Processing
    Main->>+DataLoader: load_data()
    DataLoader-->>-Main: (X_train#59; y_train)#59; (X_test#59; y_test)

    Main->>+Augmentor: augment_data(X_train)
    Augmentor-->>-Main: X_train_augmented

    %% Feature Extraction
    Main->>+FeatureExtractor: extract_features(X_train_augmented)
    FeatureExtractor-->>-Main: features_train

    Main->>+FeatureExtractor: extract_features(X_test)
    FeatureExtractor-->>-Main: features_test

    %% Dimensionality Reduction
    Main->>+PCAReducer: fit(features_train)
    PCAReducer-->>-Main: fitted PCA model

    Main->>+PCAReducer: transform(features_train)
    PCAReducer-->>-Main: reduced_train

    Main->>+PCAReducer: transform(features_test)
    PCAReducer-->>-Main: reduced_test

    %% Model Training
    Main->>+KnnModel: __init__()
    KnnModel-->>-Main: KnnModel object

    Main->>+KnnModel: train(reduced_train#59; y_train)
    KnnModel-->>-Main: trained KNN model

    Main->>+SvmModel: __init__()
    SvmModel-->>-Main: SvmModel object

    Main->>+SvmModel: train(reduced_train#59; y_train)
    SvmModel-->>-Main: trained SVM model

    %% Model Evaluation
    Main->>+KnnModel: predict(reduced_test)
    KnnModel-->>-Main: knn_predictions

    Main->>+SvmModel: predict(reduced_test)
    SvmModel-->>-Main: svm_predictions

    Main->>+Evaluator: evaluate_model(y_test#59; knn_predictions)
    Evaluator-->>-Main: knn_metrics

    Main->>+Evaluator: evaluate_model(y_test#59; svm_predictions)
    Evaluator-->>-Main: svm_metrics

    note over Main: Saves models #38#59; reports metrics
```

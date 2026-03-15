<!-- repo=repo://AbanobEssam19/Test_ml  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "Pipeline Orchestration"
        participant Train as "train.py"
    end
    box "Data & Features"
        participant DataLoader as "DataLoader\nsrc/data/data_loader.py"
        participant FeatureExtractor as "FeatureExtractor\nsrc/features/feature_extraction.py"
        participant PCA as "PCAFeatureReducer\nsrc/features/pca_reducer.py"
    end
    box "Model Training"
        participant KNN as "KnnModel\nsrc/models/KNN/train_knn.py"
        participant SVM as "SvmModel\nsrc/models/SVM/train_svm.py"
    end

    activate Train

    Train->>+DataLoader: load_training_data(config)
    DataLoader-->>-Train: raw_images, labels

    Train->>+FeatureExtractor: extract_features(raw_images)
    FeatureExtractor-->>-Train: high_dim_features

    Train->>+PCA: fit_transform(high_dim_features)
    PCA-->>-Train: reduced_features

    Train->>+KNN: train(reduced_features, labels)
    KNN-->>-Train: trained KNN model

    Train->>+SVM: train(reduced_features, labels)
    SVM-->>-Train: trained SVM model

    deactivate Train

    note over KNN,SVM: Models trained independently#59; persistence handled internally
```

<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Orchestration"
        participant Pipeline as "pipeline/train.py (main)"
    end
    box "Data Handling"
        participant DataLoader as "data/data_loader.py (DataLoader)"
        participant Augmentor as "data/augmentation.py (Augmentor)"
    end
    box "Feature Processing"
        participant FeatureExtractor as "features/feature_extraction.py (FeatureExtractor)"
        participant PCAReducer as "features/pca_reducer.py (PCAFeatureReducer)"
    end
    box "Models"
        participant KNNTrainer as "models/KNN/train_knn.py (KnnModel)"
        participant SVMTrainer as "models/SVM/train_svm.py (SvmModel)"
        participant Evaluator as "models/evaluate.py"
    end

    Pipeline->>+DataLoader: load_images(image_folder)
    DataLoader-->>-Pipeline: image_paths, labels

    Pipeline->>+Augmentor: augment_images(image_paths, labels)
    Augmentor-->>-Pipeline: augmented_images, augmented_labels

    Pipeline->>+FeatureExtractor: extract_features(image_batch)
    FeatureExtractor-->>-Pipeline: feature_vectors

    Pipeline->>+PCAReducer: fit_transform(feature_vectors)
    PCAReducer-->>-Pipeline: reduced_features

    alt Model Selection
        Pipeline->>+KNNTrainer: train(reduced_features, labels)
        KNNTrainer-->>-Pipeline: knn_model (saved)
        Pipeline->>+Evaluator: evaluate(knn_model, test_data)
        Evaluator-->>-Pipeline: knn_metrics
    else
        Pipeline->>+SVMTrainer: train(reduced_features, labels)
        SVMTrainer-->>-Pipeline: svm_model (saved)
        Pipeline->>+Evaluator: evaluate(svm_model, test_data)
        Evaluator-->>-Pipeline: svm_metrics
    end

    note over Pipeline: Orchestrates end-to-end training pipeline#59; selects model based on configuration
```

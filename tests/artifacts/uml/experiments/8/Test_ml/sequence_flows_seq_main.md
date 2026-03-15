<!-- repo=repo://AbanobEssam19/Test_ml  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    actor User as "User"
    participant train_py as "train.py"
    participant data_loader as "DataLoader"
    participant feature_extractor as "FeatureExtractor"
    participant pca_reducer as "PCAFeatureReducer"
    participant knn_model as "KnnModel"
    participant svm_model as "SvmModel"
    participant evaluator as "evaluate.py"
    participant report_gen as "generate_report.py"
    participant preprocess_py as "preprocess.py"

    box "Training Pipeline"
        participant train_py
        participant data_loader
        participant feature_extractor
        participant pca_reducer
        participant knn_model
        participant svm_model
        participant evaluator
        participant report_gen
        participant preprocess_py
    end

    User->>train_py: Execute main()
    train_py->>data_loader: load_dataset()
    activate data_loader
    data_loader-->>train_py: training_data
    deactivate data_loader

    train_py->>preprocess_py: preprocess_batch(images)
    activate preprocess_py
    preprocess_py-->>train_py: processed_images
    deactivate preprocess_py

    train_py->>feature_extractor: extract_features(processed_images)
    activate feature_extractor
    feature_extractor-->>train_py: feature_vectors
    deactivate feature_extractor

    train_py->>pca_reducer: fit_transform(feature_vectors)
    activate pca_reducer
    pca_reducer-->>train_py: reduced_features
    deactivate pca_reducer

    train_py->>knn_model: train(reduced_features, labels)
    activate knn_model
    knn_model-->>train_py: trained_knn_model
    deactivate knn_model

    train_py->>svm_model: train(reduced_features, labels)
    activate svm_model
    svm_model-->>train_py: trained_svm_model
    deactivate svm_model

    train_py->>evaluator: evaluate(trained_knn_model, test_data)
    activate evaluator
    evaluator-->>train_py: knn_metrics
    deactivate evaluator

    train_py->>evaluator: evaluate(trained_svm_model, test_data)
    activate evaluator
    evaluator-->>train_py: svm_metrics
    deactivate evaluator

    train_py->>report_gen: generate_report(knn_metrics, svm_metrics)
    activate report_gen
    report_gen-->>train_py: report.docx
    deactivate report_gen

    train_py-->>User: Training complete#59; Report generated
```

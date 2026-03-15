<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "ML Pipeline"
        participant train as "train.py"
        participant data_loader as "data_loader.py"
        participant feature_extractor as "feature_extraction.py"
        participant pca as "pca_reducer.py"
        participant svm_model as "train_svm.py"
        participant knn_model as "train_knn.py"
        participant evaluator as "evaluate.py"
        participant reporter as "generate_report.py"
    end

    %% Entry point: Training orchestration
    train->>data_loader: load_dataset()
    activate train
    activate data_loader
    data_loader-->>train: raw_images, labels
    deactivate data_loader

    %% Feature extraction phase
    train->>feature_extractor: extract_features(images)
    activate feature_extractor
    feature_extractor-->>train: high_dim_features
    deactivate feature_extractor

    %% Dimensionality reduction
    train->>pca: fit_transform(features)
    activate pca
    pca-->>train: reduced_features
    deactivate pca

    %% Model training: SVM
    train->>svm_model: train_svm(features, labels)
    activate svm_model
    svm_model-->>train: trained_svm_model
    deactivate svm_model

    %% Model training: KNN
    train->>knn_model: train_knn(features, labels)
    activate knn_model
    knn_model-->>train: trained_knn_model
    deactivate knn_model

    %% Model evaluation
    train->>evaluator: evaluate_model(svm_model, knn_model, test_data)
    activate evaluator
    evaluator-->>train: performance_metrics
    deactivate evaluator

    %% Report generation
    train->>reporter: generate_report(metrics, models)
    activate reporter
    reporter-->>train: report.docx saved
    deactivate reporter

    deactivate train
```

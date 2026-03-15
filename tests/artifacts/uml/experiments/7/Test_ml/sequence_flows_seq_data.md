<!-- repo=repo://AbanobEssam19/Test_ml  variation=sequence_flows -->

```mermaid
%% Data Processing Flow - Sequence Diagram
%% Based on entry point: src/pipeline/train.py
%% Clusters involved: Cluster_3 (data loading/orchestration), Cluster_4 (feature extraction), 
%% Cluster_6 (PCA reduction), Cluster_2 & Cluster_7 (model training), Cluster_5 (reporting)

sequenceDiagram
    autonumber
    box "Pipeline Orchestration"
        participant train as "train.py"
    end
    box "Data & Features"
        participant loader as "DataLoader"
        participant extractor as "FeatureExtractor"
        participant augmentor as "Augmentor"
        participant reducer as "PCAFeatureReducer"
    end
    box "Modeling"
        participant knn_model as "KnnModel"
        participant svm_model as "SvmModel"
        participant evaluator as "evaluate.py"
    end
    box "Reporting"
        participant reporter as "generate_report.py"
    end

    train->>loader: load_dataset(config)
    activate loader
    loader-->>train: raw_images, labels
    deactivate loader

    train->>augmentor: apply_transforms(raw_images)
    activate augmentor
    augmentor-->>train: augmented_images
    deactivate augmentor

    train->>extractor: extract_features(augmented_images)
    activate extractor
    extractor-->>train: combined_features
    deactivate extractor

    train->>reducer: fit_transform(combined_features)
    activate reducer
    reducer-->>train: reduced_features
    deactivate reducer

    train->>knn_model: train(reduced_features, labels)
    activate knn_model
    knn_model-->>train: trained_knn_model
    deactivate knn_model

    train->>svm_model: train(reduced_features, labels)
    activate svm_model
    svm_model-->>train: trained_svm_model
    deactivate svm_model

    train->>evaluator: evaluate(trained_knn_model, reduced_features, labels)
    activate evaluator
    evaluator-->>train: knn_metrics
    deactivate evaluator

    train->>evaluator: evaluate(trained_svm_model, reduced_features, labels)
    activate evaluator
    evaluator-->>train: svm_metrics
    deactivate evaluator

    train->>reporter: generate_report(knn_metrics, svm_metrics)
    activate reporter
    reporter-->>train: report_saved_path
    deactivate reporter
```

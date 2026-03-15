<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Pipeline Orchestrator"
        participant train as "train.py"
    end
    box "Data & Features"
        participant data_loader as "DataLoader"
        participant augmentor as "Augmentor"
        participant feature_extractor as "FeatureExtractor"
        participant pca_reducer as "PCAFeatureReducer"
    end
    box "Model Training"
        participant knn_model as "KnnModel"
        participant svm_model as "SvmModel"
        participant evaluator as "evaluate.py"
    end
    box "Reporting"
        participant report_gen as "generate_report.py"
    end

    %% Entry point: training pipeline
    train->>+data_loader: load_training_data(config)
    data_loader-->>-train: raw_images, labels

    train->>+augmentor: apply_transformations(images)
    augmentor-->>-train: augmented_images

    train->>+feature_extractor: extract_features(augmented_images)
    feature_extractor-->>-train: high_dim_features

    train->>+pca_reducer: reduce_dimensions(high_dim_features)
    pca_reducer-->>-train: low_dim_features

    %% Train KNN
    train->>+knn_model: train(low_dim_features, labels)
    knn_model-->>-train: trained_knn

    %% Train SVM
    train->>+svm_model: train(low_dim_features, labels)
    svm_model-->>-train: trained_svm

    %% Evaluate both models
    train->>+evaluator: evaluate(trained_knn, test_set)
    evaluator-->>-train: knn_metrics

    train->>+evaluator: evaluate(trained_svm, test_set)
    evaluator-->>-train: svm_metrics

    %% Generate final report
    train->>+report_gen: generate_report(knn_metrics, svm_metrics)
    report_gen-->>-train: report.docx

    note over train: Training pipeline completes#59; selects best model
```

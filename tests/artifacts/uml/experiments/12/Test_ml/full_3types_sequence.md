<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Orchestration"
        participant ML as ML Pipeline (train.py)
    end
    
    box "Data Processing"
        participant DL as DataLoader
        participant Aug as Augmentor
        participant FE as FeatureExtractor
        participant PCA as PCAFeatureReducer
    end
    
    box "Model Training"
        participant KNN as KnnModel
        participant SVM as SvmModel
    end
    
    box "Evaluation"
        participant Eval as Evaluator
    end

    Note over ML: Training Pipeline Start
    ML->>+DL: load_data()
    DL-->>-ML: (X_train#59; y_train)#59; (X_val#59; y_val)

    ML->>+Aug: process_class()
    Aug-->>-ML: augmented_images

    ML->>+FE: extract()
    FE-->>-ML: raw_features

    ML->>+PCA: fit()
    PCA-->>-ML: reduced_features

    par Train Models
        ML->>+KNN: train()
        KNN-->>-ML: model_knn
    and
        ML->>+SVM: train()
        SVM-->>-ML: model_svm
    end

    ML->>+Eval: evaluate()
    Eval-->>-ML: metrics_knn#59; metrics_svm

    Note over ML: Pipeline Complete
```

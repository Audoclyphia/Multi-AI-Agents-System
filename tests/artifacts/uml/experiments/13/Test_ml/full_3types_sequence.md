<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Data & Preprocessing"
        participant D as DataLoader
        participant A as Augmentor
        participant P as Preprocess
    end
    box "Feature Engineering"
        participant F as FeatureExtractor
        participant PCA as PCAFeatureReducer
    end
    box "Models"
        participant KNN as KnnModel
        participant SVM as SvmModel
        participant E as Evaluator
    end
    box "Orchestration"
        participant T as TrainPipeline
    end

    Note over T: Pipeline starts in src/pipeline/train.py

    T->>+D: load_data()
    D-->>-T: raw_images, labels

    T->>+A: process_class()
    A-->>-T: augmented_images

    T->>+P: preprocess batch
    P-->>-T: preprocessed_images

    T->>+F: extract_features(preprocessed_images)
    F-->>-T: feature_vectors

    T->>+PCA: fit_transform(feature_vectors)
    PCA-->>-T: reduced_features

    T->>+KNN: train(reduced_features, labels)
    KNN-->>-T: knn_model

    T->>+SVM: train(reduced_features, labels)
    SVM-->>-T: svm_model

    T->>+E: evaluate(knn_model, svm_model)
    E-->>-T: evaluation_metrics

    Note over T: Models saved and report generated
```

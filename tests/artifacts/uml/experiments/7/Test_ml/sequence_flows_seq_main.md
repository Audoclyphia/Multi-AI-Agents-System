<!-- repo=repo://AbanobEssam19/Test_ml  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "Main Process"
        participant Main as "main()"
    end
    box "Configuration"
        participant Settings as "Settings()"
    end
    box "Data & Augmentation"
        participant Augmentor as "Augmentor()"
    end
    box "Feature Engineering"
        participant FeatureExtractor as "FeatureExtractor()"
        participant PCA as "PCAFeatureReducer()"
    end
    box "Model Training & Evaluation"
        participant KNN as "KnnModel()"
        participant SVM as "SvmModel()"
    end
    box "Reporting"
        participant Report as "generate_report.py"
    end

    Main->>Settings: Load configuration (debug, classes)
    activate Settings
    Settings-->>Main: Return settings object
    deactivate Settings

    Main->>Main: Set up logging based on settings

    alt Processed data not found
        Main->>Augmentor: Create Augmentor instance
        activate Augmentor
        loop For each class in settings.classes
            Main->>Augmentor: augment_class(cls)
        end
        Augmentor-->>Main: Return augmented image paths
        deactivate Augmentor

        Main->>Main: Organize and save processed data
    end

    Main->>FeatureExtractor: extract_features(image_paths)
    activate FeatureExtractor
    FeatureExtractor-->>Main: Return raw feature vectors
    deactivate FeatureExtractor

    Main->>PCA: fit_transform(raw_features)
    activate PCA
    PCA-->>Main: Return reduced feature vectors
    deactivate PCA

    Main->>KNN: train(features, labels)
    activate KNN
    KNN-->>Main: Return trained KNN model
    deactivate KNN

    Main->>SVM: train(features, labels)
    activate SVM
    SVM-->>Main: Return trained SVM model
    deactivate SVM

    Main->>KNN: evaluate(test_features, test_labels)
    activate KNN
    KNN-->>Main: Return KNN metrics
    deactivate KNN

    Main->>SVM: evaluate(test_features, test_labels)
    activate SVM
    SVM-->>Main: Return SVM metrics
    deactivate SVM

    Main->>Report: generate_report(metrics, model_info)
    activate Report
    Report-->>Main: Return path to generated report
    deactivate Report
```

<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
C4Container
    title Architecture Diagram
    Person(user, "User", "End user interacting with the system")

    System_Boundary(Test_ml, "Test_ml ML System") {
        Container(train_pipeline, "Training Pipeline", "Python", "Orchestrates data loading, feature extraction, model training, and evaluation")
        Container(inference_pipeline, "Inference Pipeline", "Python", "Loads trained model and predicts material classes from images")
        Container(realtime_interface, "Real-time Camera Interface", "Python", "Provides real-time material classification using camera feed")

        Container(data_loader, "Data Loader", "Python", "Loads and organizes image data by class")
        Container(augmentor, "Data Augmentor", "Python", "Applies transformations and noise to increase dataset diversity")
        Container(preprocessor, "Image Preprocessor", "Python", "Applies white balance and CLAHE for illumination stabilization")

        Container(feature_extractor, "Feature Extractor", "Python", "Extracts features using ResNet50, HOG, LBP, and color histograms")
        Container(pca_reducer, "PCA Reducer", "Python", "Reduces feature dimensionality using PCA with whitening")

        Container(svm_model, "SVM Model", "Python", "Trains and evaluates SVM classifier with unknown detection")
        Container(knn_model, "KNN Model", "Python", "Trains and evaluates KNN classifier with distance thresholding")

        Container(report_generator, "Report Generator", "Python", "Generates Word reports on model performance")
    }

    Rel_D(user, train_pipeline, "Initiates training via", "CLI")
    Rel_D(user, inference_pipeline, "Requests predictions via", "Script")
    Rel_D(user, realtime_interface, "Interacts with real-time classification", "GUI/Camera")

    Rel_D(train_pipeline, data_loader, "Loads dataset", "File I/O")
    Rel_D(data_loader, augmentor, "Applies augmentation", "Image transformations")
    Rel_D(train_pipeline, preprocessor, "Preprocesses images", "Image processing")
    Rel_D(train_pipeline, feature_extractor, "Extracts visual features", "Feature vectors")
    Rel_D(feature_extractor, pca_reducer, "Reduces dimensionality", "PCA transformation")
    Rel_D(train_pipeline, svm_model, "Trains and evaluates", "scikit-learn")
    Rel_D(train_pipeline, knn_model, "Trains and evaluates", "scikit-learn")
    Rel_D(svm_model, report_generator, "Exports evaluation results", "Metrics")
    Rel_D(knn_model, report_generator, "Exports evaluation results", "Metrics")

    Rel_D(inference_pipeline, pca_reducer, "Applies PCA transform", "Feature scaling")
    Rel_D(inference_pipeline, svm_model, "Uses best model for prediction", "Inference")
    Rel_D(inference_pipeline, knn_model, "Uses fallback model if rejected", "Unknown detection")
    Rel_D(realtime_interface, inference_pipeline, "Requests real-time predictions", "Frame-by-frame")

    Rel_D(report_generator, user, "Delivers analysis", "Word document")
```

<!-- repo=repo://AbanobEssam19/Test_ml  variation=arch_layered -->

```mermaid
C4Container
    title Core Module Architecture
    Person(user, "User", "Initiates training or inference")

    System_Boundary(system, "Test_ml System") {
        Container(data_loader, "Data Loader", "Python", "Loads image data and labels from directory")
        Container(augmentor, "Data Augmentor", "Python", "Applies transformations and noise to images")
        Container(preprocessor, "Image Preprocessor", "Python", "Applies white balance and CLAHE")
        Container(feature_extractor, "Feature Extractor", "Python", "Extracts ResNet50, HOG, LBP, color features")
        Container(pca_reducer, "PCA Reducer", "Python", "Performs dimensionality reduction with PCA")
        Container(svm_trainer, "SVM Trainer", "Python", "Trains SVM model with hyperparameter tuning")
        Container(knn_trainer, "KNN Trainer", "Python", "Trains KNN model with threshold calibration")
        Container(evaluator, "Model Evaluator", "Python", "Evaluates model performance")
        Container(inference, "Inference Engine", "Python", "Loads best model for predictions")
        Container(reporter, "Report Generator", "Python", "Generates Word report of ML results")

        Container(realtime_cam, "Real-Time Camera", "Python", "Captures live video for classification")
        Container(batch_test, "Batch Tester", "Python", "Runs predictions on image folder")
    }

    Rel_R(user, data_loader, "Provides dataset", "File System")
    Rel_R(user, realtime_cam, "Starts live classification", "UI Interaction")
    Rel_L(user, batch_test, "Starts batch inference", "UI Interaction")

    Rel_D(data_loader, augmentor, "Feeds training images", "In-memory")
    Rel_D(augmentor, preprocessor, "Outputs augmented images", "In-memory")
    Rel_D(preprocessor, feature_extractor, "Feeds preprocessed images", "In-memory")
    Rel_D(feature_extractor, pca_reducer, "Provides high-dim features", "NumPy Array")
    Rel_D(pca_reducer, svm_trainer, "Feeds reduced features", "NumPy Array")
    Rel_D(pca_reducer, knn_trainer, "Feeds reduced features", "NumPy Array")
    Rel_D(svm_trainer, evaluator, "Saves model, gets score", "Model File")
    Rel_D(knn_trainer, evaluator, "Saves model, gets score", "Model File")
    Rel_D(evaluator, inference, "Selects best model", "Model Path")
    Rel_D(inference, reporter, "Provides predictions", "Data for Reporting")

    Rel_D(realtime_cam, inference, "Requests prediction on frame", "Image Frame")
    Rel_D(batch_test, inference, "Requests predictions on images", "Image Files")
    Rel_D(inference, evaluator, "Logs accuracy metrics", "Evaluation Data")
```

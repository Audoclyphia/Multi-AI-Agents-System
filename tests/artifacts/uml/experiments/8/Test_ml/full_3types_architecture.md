<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
C4Container
    title Test_ml Machine Learning System Architecture
    Person(user, "User", "Initiates training or inference tasks")

    System_Boundary(ml_system, "Test_ml System") {
        Container(train_pipeline, "Training Pipeline", "Python", "Main entry point for model training and evaluation")
        Container(inference, "Inference Engine", "Python", "Loads best model and predicts material classes")
        Container(realtime_interface, "Real-time Camera Interface", "Python", "Live material classification from camera feed")
        Container(batch_test, "Batch Testing", "Python", "Runs predictions on image folders")
        Container(data_loading, "Data Loading", "Python", "Loads images and labels from dataset directory")
        Container(data_augmentation, "Data Augmentation", "Python", "Generates augmented images with transformations")
        Container(preprocessing, "Image Preprocessing", "Python", "Applies white balance and CLAHE stabilization")
        Container(feature_extraction, "Feature Extraction", "Python", "Extracts visual features using ResNet50 and CV methods")
        Container(dimensionality_reduction, "PCA Reduction", "Python", "Reduces features using PCA with whitening")
        Container(model_training, "Model Training", "Python", "Trains KNN and SVM models with hyperparameter tuning")
        Container(model_evaluation, "Model Evaluation", "Python", "Evaluates model performance and thresholds")
        Container(reporting, "Report Generation", "Python", "Creates Word report of ML results")
    }

    Rel_D(user, train_pipeline, "Starts training via", "src/pipeline/train.py")
    Rel_D(user, inference, "Requests predictions via", "src/pipeline/inference.py")
    Rel_D(user, realtime_interface, "Uses real-time classification from", "src/app/realtime_cam.py")
    Rel_D(user, batch_test, "Runs batch inference using", "test.py")

    Rel_D(train_pipeline, data_loading, "Loads data using", "src/data/data_loader.py")
    Rel_D(train_pipeline, data_augmentation, "Augments data using", "src/data/augmentation.py")
    Rel_D(train_pipeline, preprocessing, "Preprocesses via", "src/pipeline/preprocess.py")
    Rel_D(train_pipeline, feature_extraction, "Extracts features via", "src/features/feature_extraction.py")
    Rel_D(train_pipeline, dimensionality_reduction, "Reduces features via", "src/features/pca_reducer.py")
    Rel_D(train_pipeline, model_training, "Trains models via", "src/models/KNN/train_knn.py, src/models/SVM/train_svm.py")
    Rel_D(model_training, model_evaluation, "Evaluates models using", "src/models/evaluate.py")
    Rel_D(model_evaluation, reporting, "Generates report via", "generate_report.py")

    Rel_D(inference, model_training, "Loads best-trained model (SVM/KNN)", "model persistence")
    Rel_D(realtime_interface, inference, "Uses inference engine for predictions", "real-time inference")
    Rel_D(batch_test, inference, "Uses same inference logic", "shared prediction function")
```

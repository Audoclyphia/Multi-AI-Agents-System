<!-- repo=repo://AbanobEssam19/Test_ml  variation=arch_layered -->

```mermaid
C4Container
    title Test_ml Machine Learning System - Container Diagram

    Person(user, "User", "Interacts with the system via real-time camera or batch testing")

    System_Ext(ext_word, "Microsoft Word", "External reporting format used for report generation")

    System_Boundary(system, "Test_ml System") {
        Container(train_pipeline, "Training Pipeline", "Python", "Main entry point for training: orchestrates data loading, feature extraction, model training, and evaluation (src/pipeline/train.py)")
        Container(inference_engine, "Inference Engine", "Python", "Loads best-trained model (SVM or KNN) for predictions (src/pipeline/inference.py)")
        Container(data_ops, "Data Operations", "Python", "Handles data loading and augmentation (src/data/data_loader.py, src/data/augmentation.py)")
        Container(feature_engine, "Feature Engineering", "Python", "Extracts visual features and applies PCA reduction (src/features/feature_extraction.py, src/features/pca_reducer.py)")
        Container(model_training, "Model Training", "Python", "Trains and evaluates SVM and KNN classifiers with unknown detection (src/models/SVM/train_svm.py, src/models/KNN/train_knn.py)")
        Container(reporting, "Reporting Module", "Python", "Generates ML reports in Word format (generate_report.py)")
        Container(realtime_interface, "Real-Time Camera Interface", "Python", "Live material classification from camera feed (src/app/realtime_cam.py)")
        Container(batch_testing, "Batch Testing Script", "Python", "Runs predictions on image folders (test.py)")
        Container(image_preprocessing, "Image Preprocessing", "Python", "Applies white balance and CLAHE stabilization (src/pipeline/preprocess.py)")
        Container(config, "Configuration", "Python", "Manages application settings (src/config/settings.py)")
    }

    Rel_D(user, realtime_interface, "Uses for live classification")
    Rel_D(user, batch_testing, "Uses for folder-based testing")
    Rel_D(realtime_interface, inference_engine, "Loads model", "Python import")
    Rel_D(batch_testing, inference_engine, "Loads model", "Python import")
    Rel_D(inference_engine, model_training, "Loads best model (SVM or KNN)", "File load")
    Rel_D(train_pipeline, data_ops, "Loads training data", "File system")
    Rel_D(train_pipeline, image_preprocessing, "Preprocesses images", "Image data")
    Rel_D(train_pipeline, feature_engine, "Extracts features", "Feature vectors")
    Rel_D(train_pipeline, model_training, "Trains models", "Training loop")
    Rel_D(train_pipeline, reporting, "Generates final report", "Evaluation metrics")
    Rel_D(model_training, reporting, "Provides model evaluation results", "Metrics data")
    Rel_D(reporting, ext_word, "Exports report", "DOCX file")
    Rel_R(data_ops, image_preprocessing, "Raw image data", "Files")
    Rel_R(image_preprocessing, feature_engine, "Stabilized images", "Image data")
    Rel_R(feature_engine, model_training, "Reduced feature vectors", "NumPy arrays")
    Rel_U(config, train_pipeline, "Provides settings", "Configuration")
    Rel_U(config, realtime_interface, "Provides class labels", "Configuration")
```

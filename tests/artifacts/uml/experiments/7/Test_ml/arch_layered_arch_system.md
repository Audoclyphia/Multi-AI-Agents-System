<!-- repo=repo://AbanobEssam19/Test_ml  variation=arch_layered -->

```mermaid
C4Container
    title System-Level Architecture
    Person(user, "User", "Interacts with the system via real-time camera or batch testing")

    System_Boundary(Test_ml, "Test_ml") {
        Container(train_pipeline, "Training Pipeline", "Python", "Main entry point for model training (src/pipeline/train.py)")
        Container(inference, "Inference", "Python", "Loads best model for prediction (src/pipeline/inference.py)")
        Container(preprocessing, "Image Preprocessing", "Python", "White balance & CLAHE (src/pipeline/preprocess.py)")
        Container(data_loading, "Data Loading", "Python", "Loads dataset by class (src/data/data_loader.py)")
        Container(augmentation, "Data Augmentation", "Python", "Generates augmented images (src/data/augmentation.py)")
        Container(feature_extraction, "Feature Extraction", "Python", "Extracts ResNet50, HOG, LBP, etc. (src/features/feature_extraction.py)")
        Container(pca_reduction, "PCA Reduction", "Python", "Dimensionality reduction (src/features/pca_reducer.py)")
        Container(svm_model, "SVM Model", "Python", "Trains SVM with unknown detection (src/models/SVM/train_svm.py)")
        Container(knn_model, "KNN Model", "Python", "Trains KNN with unknown detection (src/models/KNN/train_knn.py)")
        Container(reporting, "Reporting", "Python", "Generates Word report (generate_report.py)")
        Container(realtime_interface, "Real-Time Camera", "Python", "Live material classification (src/app/realtime_cam.py)")
        Container(batch_testing, "Batch Testing", "Python", "Runs predictions on image folders (test.py)")
    }

    System_Ext(config_store, "Config Store", "Stores class labels and settings (src/config/settings.py)")
    System_Ext(image_source, "Image Source", "Provides input images for training and inference")

    Rel_R(user, realtime_interface, "Uses", "Camera feed")
    Rel_L(user, batch_testing, "Triggers", "Batch script")
    Rel_D(user, train_pipeline, "Initiates", "Training process")

    Rel_D(image_source, data_loading, "Provides", "Raw images")
    Rel_D(image_source, preprocessing, "Provides", "Images for inference")
    Rel_D(data_loading, augmentation, "Feeds", "Original images")
    Rel_D(augmentation, train_pipeline, "Provides", "Augmented dataset")

    Rel_D(preprocessing, inference, "Preprocesses", "Input images")
    Rel_D(inference, realtime_interface, "Serves", "Predictions")
    Rel_D(inference, batch_testing, "Serves", "Predictions")

    Rel_D(train_pipeline, feature_extraction, "Orchestrates", "Feature extraction")
    Rel_D(train_pipeline, pca_reduction, "Applies", "Dimensionality reduction")
    Rel_D(train_pipeline, svm_model, "Trains", "SVM model")
    Rel_D(train_pipeline, knn_model, "Trains", "KNN model")
    Rel_D(train_pipeline, reporting, "Triggers", "Report generation")

    Rel_D(feature_extraction, pca_reduction, "Feeds", "High-dim features")
    Rel_D(pca_reduction, svm_model, "Provides", "Reduced features")
    Rel_D(pca_reduction, knn_model, "Provides", "Reduced features")

    Rel_D(config_store, realtime_interface, "Loads", "Class labels")
    Rel_D(config_store, train_pipeline, "Loads", "Settings")
    Rel_D(config_store, inference, "Loads", "Class labels")
```

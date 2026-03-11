<!-- repo=repo://AbanobEssam19/Test_ml  variation=arch_layered -->

```mermaid
C4Container
    title Core Module Architecture
    Person(user, "User", "Initiates training or inference")

    System_Boundary(Test_ml, "Test_ml System") {
        Container(train, "Training Pipeline", "Python", "Orchestrates data loading, preprocessing, feature extraction, model training, and evaluation")
        Container(inference, "Inference Engine", "Python", "Loads best model and predicts material classes from images")
        Container(preprocess, "Image Preprocessor", "Python", "Applies white balance and CLAHE for illumination stabilization")
        Container(features, "Feature Extractor", "Python", "Extracts visual features using ResNet50 and traditional CV methods")
        Container(pca, "PCA Reducer", "Python", "Performs dimensionality reduction with PCA and whitening")
        Container(data, "Data Loader", "Python", "Loads and organizes dataset by class labels")
        Container(augment, "Augmentor", "Python", "Generates augmented images with transformations and noise")
        Container(svm, "SVM Model", "Python", "Trains SVM with hyperparameter tuning and unknown detection")
        Container(knn, "KNN Model", "Python", "Trains KNN with distance threshold for unknown detection")
    }

    Rel_R(user, train, "Starts", "CLI")
    Rel_R(user, inference, "Requests prediction", "API")
    Rel_D(train, data, "Loads data", "File I/O")
    Rel_D(train, augment, "Applies augmentation", "Image transforms")
    Rel_D(train, preprocess, "Preprocesses images", "Image processing")
    Rel_D(train, features, "Extracts features", "Feature vectors")
    Rel_D(train, pca, "Reduces dimensions", "PCA-transformed data")
    Rel_D(train, svm, "Trains model", "Labeled features")
    Rel_D(train, knn, "Trains model", "Labeled features")
    Rel_D(inference, preprocess, "Preprocesses input", "Image processing")
    Rel_D(inference, features, "Extracts features", "Feature vectors")
    Rel_D(inference, pca, "Reduces dimensions", "PCA-transformed data")
    Rel_D(inference, svm, "Uses best model", "Prediction")
    Rel_D(inference, knn, "Uses best model", "Prediction")
```

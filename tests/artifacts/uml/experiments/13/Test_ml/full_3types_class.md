<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace data {
        class DataLoader {
            +__init__(data_dir: str, class_mapping: dict)
            +load_data() : tuple
        }
        class Augmentor {
            +__init__(target_count: int, class_mapping: dict)
            +jpeg_compress(image)
            +add_sensor_noise(image)
            +process_class(class_name: str, images: list)
        }
    }

    namespace features {
        class FeatureExtractor {
            +__init__()
            +extract(images: list) : ndarray
            +extract_features_from_image(image)
            +extract_deep_features(image)
            +hog_extractor(image)
            +lbp_extractor(image)
            +color_histogram(image)
            +glcm_features(image)
            +edge_features(image)
            +shape_features(image)
            +surface_properties(image)
        }
        class PCAFeatureReducer {
            +__init__(n_components: int, whiten: bool)
            +fit(X_train: ndarray)
            +transform(X: ndarray) : ndarray
            +save(path: str)
            +load(path: str)
        }
    }

    namespace models {
        class KnnModel {
            +__init__(n_neighbors: int, distance_threshold: float)
            +train(X_train: ndarray, y_train: ndarray)
            +predict(X: ndarray) : ndarray
            +evaluate(X_test: ndarray, y_test: ndarray) : dict
            +save(path: str)
            +load(path: str)
        }
        class SvmModel {
            +__init__(C: float, kernel: str, decision_threshold: float)
            +train(X_train: ndarray, y_train: ndarray)
            +predict(X: ndarray) : ndarray
            +evaluate(X_test: ndarray, y_test: ndarray) : dict
            +save(path: str)
            +load(path: str)
        }
    }

    namespace config {
        class Settings {
            +__init__(debug: bool, waste_classes: list)
        }
    }

    DataLoader --> Augmentor : provides raw data
    Augmentor --> FeatureExtractor : provides augmented images
    FeatureExtractor --> PCAFeatureReducer : provides high-dim features
    PCAFeatureReducer --> KnnModel : provides reduced features
    PCAFeatureReducer --> SvmModel : provides reduced features
    Settings ..> DataLoader : configures
    Settings ..> Augmentor : configures
    Settings ..> FeatureExtractor : configures
```

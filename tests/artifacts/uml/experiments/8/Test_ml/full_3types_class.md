<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace src_config {
        class Settings {
            <<Class>>
            +classes: List[str]
            +debug_mode: bool
        }
    }

    namespace src_data {
        class DataLoader {
            <<Class>>
            +dataset_dir: str
            +load_data(): (List[str], List[int])
        }

        class Augmentor {
            <<Class>>
            +target_count: int
            +process_class(class_name: str): None
            +jpeg_compress(image: np.ndarray): np.ndarray
            +add_sensor_noise(image: np.ndarray): np.ndarray
        }
    }

    namespace src_features {
        class FeatureExtractor {
            <<Class>>
            +image_size: int
            +extract(image_paths: List[str]): np.ndarray
            +extract_deep_features(image: Image): np.ndarray
            +hog_extractor(image: np.ndarray): np.ndarray
            +lbp_extractor(image: np.ndarray): np.ndarray
            +color_histogram(image: np.ndarray): np.ndarray
            +glcm_features(image: np.ndarray): np.ndarray
            +edge_features(image: np.ndarray): np.ndarray
            +shape_features(image: np.ndarray): np.ndarray
            +surface_properties(image: np.ndarray): dict
        }

        class PCAFeatureReducer {
            <<Class>>
            +n_components: int
            +whiten: bool
            +fit(features: np.ndarray): None
            +transform(features: np.ndarray): np.ndarray
            +fit_transform(features: np.ndarray): np.ndarray
        }
    }

    namespace src_models_KNN {
        class KnnModel {
            <<Class>>
            +k: int
            +distance_threshold: float
            +train(X: np.ndarray, y: np.ndarray): None
            +predict(X: np.ndarray): List[str]
            +evaluate(X_test: np.ndarray, y_test: List[int]): dict
            +save_model(path: str): None
            +load_model(path: str): None
        }
    }

    namespace src_models_SVM {
        class SvmModel {
            <<Class>>
            +kernel: str
            +decision_threshold: float
            +train(X: np.ndarray, y: np.ndarray): None
            +predict(X: np.ndarray): List[str]
            +evaluate(X_test: np.ndarray, y_test: List[int]): dict
            +save_model(path: str): None
            +load_model(path: str): None
        }
    }

    %% Relationships
    DataLoader --> Settings
    Augmentor --> Settings
    FeatureExtractor --> Settings
    DataLoader ..> FeatureExtractor : provides data for
    FeatureExtractor ..> PCAFeatureReducer : provides features to
    PCAFeatureReducer --> KnnModel : feeds preprocessed features
    PCAFeatureReducer --> SvmModel : feeds preprocessed features
    KnnModel --> Settings : saves/loads via
    SvmModel --> Settings : saves/loads via
```

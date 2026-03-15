<!-- repo=repo://AbanobEssam19/Test_ml  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace src_data {
        class Augmentor {
            <<CLASS>>
            -target_count: int
            -settings: Settings
            -class_to_index: dict
            -processed_dir: str
            -transform: Compose
            +__init__(target_count: int)
            +jpeg_compress()
            +add_sensor_noise()
            +process_class()
        }
        class DataLoader {
            <<CLASS>>
            -dataset_dir: str
            -settings: Settings
            -class_to_index: dict
            +__init__(dataset_dir: str)
            +load_data()
        }
    }

    namespace src_config {
        class Settings {
            <<CLASS>>
            +debug: bool
            +classes: list
        }
    }

    namespace src_features {
        class FeatureExtractor {
            <<CLASS>>
            -image_size: int
            -resnet: Sequential
            +__init__(image_size: int)
            +extract()
            +extract_features_from_image()
            +extract_deep_features()
            +hog_extractor()
            +lbp_extractor()
            +color_histogram()
            +glcm_features()
            +edge_features()
            +shape_features()
            +surface_properties()
        }
        class PCAFeatureReducer {
            <<CLASS>>
            -n_components: int
            -whiten: bool
            -pca: PCA
            +__init__(n_components: int, whiten: bool)
            +fit()
            +transform()
            +save_model()
            +load_model()
        }
    }

    namespace src_models_KNN {
        class KnnModel {
            <<CLASS>>
            -n_neighbors: int
            -distance_threshold: float
            -model: KNeighborsClassifier
            +__init__(n_neighbors: int, distance_threshold: float)
            +train()
            +predict()
            +evaluate()
            +save_model()
            +load_model()
        }
    }

    namespace src_models_SVM {
        class SvmModel {
            <<CLASS>>
            -C: float
            -kernel: str
            -decision_threshold: float
            -model: SVC
            +__init__(C: float, kernel: str, decision_threshold: float)
            +train()
            +predict()
            +evaluate()
            +save_model()
            +load_model()
            +tune_hyperparameters()
        }
    }

    %% Relationships
    Augmentor --> Settings
    DataLoader --> Settings
    PCAFeatureReducer --> FeatureExtractor
    KnnModel --> DataLoader
    KnnModel --> FeatureExtractor
    KnnModel --> PCAFeatureReducer
    SvmModel --> DataLoader
    SvmModel --> FeatureExtractor
    SvmModel --> PCAFeatureReducer
```

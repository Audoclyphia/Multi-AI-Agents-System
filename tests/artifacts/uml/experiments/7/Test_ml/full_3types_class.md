<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace src_data {
        class Augmentor {
            <<Class>>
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
            <<Class>>
            -dataset_dir: str
            -settings: Settings
            -class_to_index: dict
            +__init__(dataset_dir: str)
            +load_data()
        }
    }

    namespace src_config {
        class Settings {
            <<Class>>
            +classes: list
            +debug: bool
        }
    }

    namespace src_features {
        class FeatureExtractor {
            <<Class>>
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
            <<Class>>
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
            <<Class>>
            -k: int
            -threshold: float
            -model: KNeighborsClassifier
            +__init__(k: int, threshold: float)
            +train()
            +predict()
            +evaluate()
            +save_model()
            +load_model()
        }
    }

    namespace src_models_SVM {
        class SvmModel {
            <<Class>>
            -C: float
            -kernel: str
            -threshold: float
            -model: SVC
            +__init__(C: float, kernel: str, threshold: float)
            +train()
            +predict()
            +evaluate()
            +save_model()
            +load_model()
            +tune_hyperparameters()
        }
    }

    Augmentor --> Settings : uses
    DataLoader --> Settings : uses
    FeatureExtractor ..> PCAFeatureReducer : followed by
    FeatureExtractor --> Settings : uses
    PCAFeatureReducer --> Settings : uses
    KnnModel --> FeatureExtractor : depends on
    KnnModel --> PCAFeatureReducer : uses
    KnnModel --> Settings : uses
    SvmModel --> FeatureExtractor : depends on
    SvmModel --> PCAFeatureReducer : uses
    SvmModel --> Settings : uses
```

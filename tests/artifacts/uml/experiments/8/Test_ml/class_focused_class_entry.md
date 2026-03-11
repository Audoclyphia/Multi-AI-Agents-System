<!-- repo=repo://AbanobEssam19/Test_ml  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace src_data {
        class DataLoader {
            <<Class>>
            +__init__(dataset_dir: str)
            +load_data()
            -dataset_dir: str
            -class_to_index: dict
        }
        class Augmentor {
            <<Class>>
            +__init__(target_count: int)
            +jpeg_compress()
            +add_sensor_noise()
            +process_class()
            -target_count: int
            -class_to_index: dict
            -processed_dir: str
            -transform: Compose
        }
    }

    namespace src_config {
        class Settings {
            <<Class>>
            -classes: list
            -debug: bool
        }
    }

    namespace src_features {
        class FeatureExtractor {
            <<Class>>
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
            -resnet: nn.Sequential
            -device: torch.device
            -transform: Compose
        }
        class PCAFeatureReducer {
            <<Class>>
            +__init__(n_components: int)
            +fit(features)
            +transform(features)
            +fit_transform(features)
            -n_components: int
            -pca: PCA
        }
    }

    namespace src_models_KNN {
        class KnnModel {
            <<Class>>
            +__init__(k: int)
            +train(X, y)
            +predict(X)
            +save_model(path)
            +load_model(path)
            +evaluate(X_test, y_test)
            -k: int
            -model: KNeighborsClassifier
            -threshold: float
        }
    }

    namespace src_models_SVM {
        class SvmModel {
            <<Class>>
            +__init__(kernel: str)
            +train(X, y)
            +predict(X)
            +save_model(path)
            +load_model(path)
            +evaluate(X_test, y_test)
            -kernel: str
            -model: SVC
            -threshold: float
        }
    }

    %% Relationships
    DataLoader ..> Settings : uses
    Augmentor ..> Settings : uses
    FeatureExtractor ..> Settings : uses
    KnnModel ..> PCAFeatureReducer : uses
    SvmModel ..> PCAFeatureReducer : uses
    KnnModel ..> FeatureExtractor : requires features from
    SvmModel ..> FeatureExtractor : requires features from
    DataLoader --> FeatureExtractor : provides data to
    FeatureExtractor --> PCAFeatureReducer : feeds features to
    PCAFeatureReducer --> KnnModel : provides reduced features
    PCAFeatureReducer --> SvmModel : provides reduced features
```

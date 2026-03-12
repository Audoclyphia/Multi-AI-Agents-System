<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace config {
        class Settings {
            -debug: bool
            -waste_classes: list
            +__init__(debug: bool, waste_classes: list)
        }
    }

    namespace data {
        class DataLoader {
            -data_dir: str
            -class_mapping: dict
            +__init__(data_dir: str, class_mapping: dict)
            +load_data()
        }

        class Augmentor {
            -target_count: int
            -class_mapping: dict
            +__init__(target_count: int, class_mapping: dict)
            +jpeg_compress()
            +add_sensor_noise()
            +process_class()
        }
    }

    namespace features {
        class FeatureExtractor {
            -resnet_model
            +__init__()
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
            -pca
            +__init__()
            +fit()
            +transform()
            +fit_transform()
            +save_model()
            +load_model()
        }
    }

    namespace models_KNN {
        class KnnModel {
            -model
            -k: int
            +__init__(k: int)
            +train()
            +save_model()
            +load_model()
            +evaluate()
        }
    }

    namespace models_SVM {
        class SvmModel {
            -model
            -C: float
            +__init__(C: float)
            +train()
            +save_model()
            +load_model()
            +evaluate()
        }
    }

    DataLoader ..> Settings
    Augmentor ..> DataLoader
    FeatureExtractor ..> Augmentor
    PCAFeatureReducer ..> FeatureExtractor
    KnnModel ..> PCAFeatureReducer
    SvmModel ..> PCAFeatureReducer
```

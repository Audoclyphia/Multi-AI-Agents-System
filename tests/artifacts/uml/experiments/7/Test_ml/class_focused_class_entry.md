<!-- repo=repo://AbanobEssam19/Test_ml  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace pipeline {
        class TrainPipeline {
            <<Service>>
            +main(): void
        }
    }

    namespace data {
        class DataLoader {
            +__init__(dataset_dir: str)
            +load_data()
        }
        class Augmentor {
            +__init__(target_count: int)
            +jpeg_compress()
            +add_sensor_noise()
            +process_class()
        }
    }

    namespace features {
        class FeatureExtractor {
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
            +fit_transform()
            +transform()
            +save_model()
            +load_model()
        }
    }

    namespace models {
        class KnnModel {
            +train()
            +predict()
            +evaluate()
            +save_model()
            +load_model()
        }
        class SvmModel {
            +train()
            +predict()
            +evaluate()
            +save_model()
            +load_model()
        }
    }

    namespace config {
        class Settings {
            +classes: List[str]
            +debug_mode: bool
        }
    }

    TrainPipeline ..> DataLoader : uses
    TrainPipeline ..> Augmentor : uses
    TrainPipeline ..> FeatureExtractor : uses
    TrainPipeline ..> PCAFeatureReducer : uses
    TrainPipeline ..> KnnModel : uses
    TrainPipeline ..> SvmModel : uses
    TrainPipeline ..> Settings : config
    DataLoader --> Settings : reads class mappings
    Augmentor --> Settings : reads class mappings
    FeatureExtractor --> Settings : may use settings
```

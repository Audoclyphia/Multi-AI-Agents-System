<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace data {
        class DataLoader {
            +__init__()
            +load_data()
        }
        class Augmentor {
            +__init__()
            +jpeg_compress()
            +add_sensor_noise()
            +process_class()
        }
    }

    namespace config {
        class Settings {
            +__init__()
        }
    }

    namespace features {
        class FeatureExtractor {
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
            +__init__()
            +fit()
            +transform()
        }
    }

    namespace models {
        class KnnModel {
            +__init__()
            +train()
            +evaluate()
            +save_model()
            +load_model()
        }
        class SvmModel {
            +__init__()
            +train()
            +evaluate()
            +save_model()
            +load_model()
        }
    }

    DataLoader ..> FeatureExtractor : provides images
    FeatureExtractor ..> PCAFeatureReducer : reduces features
    PCAFeatureReducer ..> KnnModel : provides reduced features
    PCAFeatureReducer ..> SvmModel : provides reduced features
    Settings ..> DataLoader : configures
    Settings ..> Augmentor : configures
    Settings ..> FeatureExtractor : configures
    Augmentor ..> DataLoader : augments data
```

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
            +save_model()
            +load_model()
        }
    }

    namespace models {
        class KnnModel {
            +__init__()
            +train()
            +predict()
            +save_model()
            +load_model()
            +evaluate()
        }
        class SvmModel {
            +__init__()
            +train()
            +predict()
            +save_model()
            +load_model()
            +evaluate()
        }
    }

    namespace config {
        class Settings {
            +__init__()
        }
    }

    DataLoader ..> Augmentor : processes
    DataLoader ..> FeatureExtractor : provides data to
    FeatureExtractor ..> PCAFeatureReducer : reduces features
    PCAFeatureReducer ..> KnnModel : feeds features to
    PCAFeatureReducer ..> SvmModel : feeds features to
    Settings ..> DataLoader : configures
    Settings ..> Augmentor : configures
    Settings ..> FeatureExtractor : configures
    Settings ..> KnnModel : configures
    Settings ..> SvmModel : configures

    DataLoader ~~ Augmentor
    FeatureExtractor ~~ PCAFeatureReducer
    KnnModel ~~ SvmModel
```

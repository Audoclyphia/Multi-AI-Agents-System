<!-- repo=repo://AbanobEssam19/Test_ml  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace config {
        class Settings {
            -debug: bool
            -classes: list
            +__init__(debug, classes)
        }
    }

    namespace data {
        class DataLoader {
            +__init__(data_dir)
            +load_data() list
        }

        class Augmentor {
            +__init__(target_count, class_map)
            +jpeg_compress(img) ndarray
            +add_sensor_noise(img) ndarray
            +process_class(class_name) None
        }
    }

    namespace features {
        class FeatureExtractor {
            +__init__()
            +extract(images) ndarray
            +extract_features_from_image(img) ndarray
            +extract_deep_features(img) ndarray
            +hog_extractor(img) ndarray
            +lbp_extractor(img) ndarray
            +color_histogram(img) ndarray
            +glcm_features(img) ndarray
            +edge_features(img) ndarray
            +shape_features(img) ndarray
            +surface_properties(img) ndarray
        }

        class PCAFeatureReducer {
            +__init__()
            +fit(X) None
            +transform(X) ndarray
            +save_model(path) None
            +load_model(path) None
        }
    }

    namespace models {
        class KnnModel {
            +__init__()
            +train(X, y) None
            +predict(X) ndarray
            +save_model(path) None
            +load_model(path) None
            +evaluate(X, y) dict
        }

        class SvmModel {
            +__init__()
            +train(X, y) None
            +predict(X) ndarray
            +save_model(path) None
            +load_model(path) None
            +evaluate(X, y) dict
        }
    }

    DataLoader ..> Augmentor : provides data
    DataLoader ..> FeatureExtractor : provides data
    FeatureExtractor ..> PCAFeatureReducer : provides features
    PCAFeatureReducer ..> KnnModel : provides reduced features
    PCAFeatureReducer ..> SvmModel : provides reduced features
    Settings ..> DataLoader : configures
    Settings ..> Augmentor : configures
    Settings ..> FeatureExtractor : configures
```

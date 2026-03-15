<!-- repo=repo://AbanobEssam19/Test_ml  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace data {
        class DataLoader {
            +__init__(data_dir: str, class_mapping: dict)
            +load_data() tuple
        }
        class Augmentor {
            +__init__(target_count: int, class_mapping: dict)
            +jpeg_compress(img)
            +add_sensor_noise(img)
            +process_class(class_name: str)
        }
    }

    namespace features {
        class FeatureExtractor {
            +__init__()
            +extract(images: list)
            +extract_features_from_image(img)
            +extract_deep_features(img)
            +hog_extractor(img)
            +lbp_extractor(img)
            +color_histogram(img)
            +glcm_features(img)
            +edge_features(img)
            +shape_features(img)
            +surface_properties(img)
        }
        class PCAFeatureReducer {
            +__init__(n_components: int)
            +fit(features)
            +transform(features)
            +save(path: str)
            +load(path: str)
        }
    }

    namespace models {
        class KnnModel {
            +__init__(n_neighbors: int, distance_threshold: float)
            +train(X_train, y_train)
            +predict(X_test)
            +evaluate(X_test, y_test)
            +save(path: str)
            +load(path: str)
        }
        class SvmModel {
            +__init__(kernel: str, C: float, decision_threshold: float)
            +train(X_train, y_train)
            +predict(X_test)
            +evaluate(X_test, y_test)
            +save(path: str)
            +load(path: str)
        }
    }

    namespace config {
        class Settings {
            +__init__(debug: bool, waste_classes: list)
        }
    }

    DataLoader ..> FeatureExtractor
    FeatureExtractor ..> PCAFeatureReducer
    PCAFeatureReducer ..> KnnModel
    PCAFeatureReducer ..> SvmModel
    Settings ..> DataLoader
    Settings ..> Augmentor

    KnnModel ~~~ SvmModel
    DataLoader ~~~ Augmentor
    FeatureExtractor ~~~ PCAFeatureReducer
```

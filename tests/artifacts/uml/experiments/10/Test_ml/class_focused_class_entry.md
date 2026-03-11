<!-- repo=repo://AbanobEssam19/Test_ml  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace data {
        class DataLoader {
            +__init__(data_dir, class_mapping)
            +load_data() -> (paths, labels)
        }
        class Augmentor {
            +__init__(target_count, class_mapping)
            +jpeg_compress(image)
            +add_sensor_noise(image)
            +process_class(class_name)
        }
    }

    namespace features {
        class FeatureExtractor {
            +__init__()
            +extract(images)
            +extract_features_from_image(image)
            +extract_deep_features(image)
            +hog_extractor(image)
            +lbp_extractor(image)
            +color_histogram(image)
            +glcm_features(image)
            +edge_features(image)
            +shape_features(image)
            +surface_properties(image)
        }
        class PCAFeatureReducer {
            +__init__()
            +fit(features)
            +transform(features)
            +save(model_path)
            +load(model_path)
        }
    }

    namespace models {
        class KnnModel {
            +train(X_train, y_train)
            +evaluate(X_test, y_test)
            +save(model_path)
            +load(model_path)
        }
        class SvmModel {
            +train(X_train, y_train)
            +evaluate(X_test, y_test)
            +save(model_path)
            +load(model_path)
        }
    }

    namespace config {
        class Settings {
            +__init__(debug_mode, classes)
        }
    }

    DataLoader ..> FeatureExtractor : feeds images to
    Augmentor ..> DataLoader : augments data for
    FeatureExtractor ..> PCAFeatureReducer : passes features to
    PCAFeatureReducer ..> KnnModel : provides reduced features
    PCAFeatureReducer ..> SvmModel : provides reduced features
    DataLoader ~~ Augmentor
    FeatureExtractor ~~ PCAFeatureReducer
    KnnModel ~~ SvmModel
```

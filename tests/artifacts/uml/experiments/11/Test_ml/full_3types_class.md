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
            +__init__(dataset_dir, class_map)
            +load_data()
        }

        class Augmentor {
            +__init__(target_count, class_map, transforms)
            +jpeg_compress(image)
            +add_sensor_noise(image)
            +process_class(class_name, images)
        }
    }

    namespace features {
        class FeatureExtractor {
            -model: ResNet50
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
            +__init__(n_components, whiten)
            +fit(features)
            +transform(features)
            +save(path)
            +load(path)
        }
    }

    namespace models {
        class KnnModel {
            +__init__(n_neighbors, distance_threshold)
            +train(features, labels)
            +save(path)
            +load(path)
            +evaluate(test_features, test_labels)
        }

        class SvmModel {
            +__init__(kernel, C, probability, decision_threshold)
            +train(features, labels)
            +save(path)
            +load(path)
            +evaluate(test_features, test_labels)
        }
    }

    %% Relationships
    DataLoader ..> FeatureExtractor : provides images
    Augmentor ..> DataLoader : augments data
    FeatureExtractor ..> PCAFeatureReducer : reduces features
    PCAFeatureReducer ..> KnnModel : provides reduced features
    PCAFeatureReducer ..> SvmModel : provides reduced features
    Settings ..> DataLoader : configuration
    Settings ..> Augmentor : configuration
    Settings ..> FeatureExtractor : configuration
    Settings ..> PCAFeatureReducer : configuration
    Settings ..> KnnModel : configuration
    Settings ..> SvmModel : configuration
```

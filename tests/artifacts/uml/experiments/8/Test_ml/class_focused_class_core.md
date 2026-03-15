<!-- repo=repo://AbanobEssam19/Test_ml  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace src_config {
        class Settings {
            <<Class>>
            +classes: List[str]
            +debug_mode: bool
        }
    }

    namespace src_data {
        class DataLoader {
            <<Class>>
            -dataset_dir: str
            -class_to_index: Dict[str, int]
            +load_data(): Tuple[List[str], List[int]]
        }

        class Augmentor {
            <<Class>>
            -target_count: int
            -settings: Settings
            -processed_dir: str
            -transform: Compose
            +jpeg_compress(image)
            +add_sensor_noise(image)
            +process_class(class_name)
        }
    }

    namespace src_features {
        class FeatureExtractor {
            <<Class>>
            -image_size: int
            -resnet: nn.Sequential
            -device: torch.device
            -transform: Compose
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
            <<Class>>
            -n_components: int
            -whiten: bool
            -pca: PCA
            +fit(features)
            +transform(features)
            +fit_transform(features)
        }
    }

    namespace src_models_KNN {
        class KnnModel {
            <<Class>>
            -n_neighbors: int
            -distance_threshold: float
            -model: KNeighborsClassifier
            +train(X, y)
            +predict(X)
            +evaluate(X, y)
            +save_model(path)
            +load_model(path)
        }
    }

    namespace src_models_SVM {
        class SvmModel {
            <<Class>>
            -C: float
            -kernel: str
            -decision_threshold: float
            -model: SVC
            +train(X, y)
            +predict(X)
            +evaluate(X, y)
            +save_model(path)
            +load_model(path)
        }
    }

    %% Relationships (outside namespaces)
    DataLoader --> Settings : uses
    Augmentor --> Settings : uses
    FeatureExtractor --> Settings : uses
    KnnModel --> Settings : uses
    SvmModel --> Settings : uses

    FeatureExtractor --> PCAFeatureReducer : uses
    PCAFeatureReducer "1" --> "0..*" FeatureExtractor : reduces dimensions for

    DataLoader --> Augmentor : feeds data to
    Augmentor --> FeatureExtractor : provides augmented images to
    FeatureExtractor --> KnnModel : provides features to
    FeatureExtractor --> SvmModel : provides features to
```

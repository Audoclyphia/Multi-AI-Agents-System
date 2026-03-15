<!-- repo=repo://AbanobEssam19/Test_ml  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    actor User as User
    participant Main as src/pipeline/train.py (Main)
    participant DataOrchestrator as DataLoader (Cluster_3)
    participant Preprocessor as Preprocess (Cluster_8)
    participant FeatureExtractor as FeatureExtractor (Cluster_4)
    participant PCAReducer as PCAFeatureReducer (Cluster_6)
    participant KNNTrainer as KnnModel (Cluster_2)
    participant SVMTrainer as SvmModel (Cluster_7)
    participant Evaluator as evaluate.py (Cluster_3)
    participant ReportGen as generate_report.py (Cluster_5)

    User->>Main: Execute training pipeline
    Main->>DataOrchestrator: Load and orchestrate data
    DataOrchestrator->>Preprocessor: Preprocess images (white balance#59; CLAHE)
    Preprocessor-->>DataOrchestrator: Processed images
    DataOrchestrator->>FeatureExtractor: Extract features (ResNet50#59; HOG#59; LBP#59; etc.)
    FeatureExtractor-->>DataOrchestrator: Feature vectors
    DataOrchestrator->>PCAReducer: Reduce dimensionality (PCA with whitening)
    PCAReducer-->>DataOrchestrator: Reduced features
    DataOrchestrator->>KNNTrainer: Train KNN model
    KNNTrainer-->>DataOrchestrator: Trained KNN model
    DataOrchestrator->>SVMTrainer: Train SVM model
    SVMTrainer-->>DataOrchestrator: Trained SVM model
    DataOrchestrator->>Evaluator: Evaluate both models
    Evaluator-->>DataOrchestrator: Evaluation results
    DataOrchestrator-->>Main: Training and evaluation complete
    Main->>ReportGen: Generate comprehensive report
    ReportGen-->>User: Word report
```

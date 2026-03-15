<!-- repo=repo://AbanobEssam19/Test_nn  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    participant Main as Main
    participant DataLoader as DataLoader
    participant Preprocessor as Preprocessor
    participant NeuralNetwork as NeuralNetwork
    participant NetworkConfig as NetworkConfig
    participant TrainingConfig as TrainingConfig
    participant InputLayer as InputLayer
    participant DenseLayer as DenseLayer
    participant Tensor as Tensor
    participant LossFunction as LossFunction
    participant Optimizer as Optimizer

    box "Data Loading & Preprocessing"
        participant DataLoader
        participant Preprocessor
    end

    box "Neural Network Core"
        participant NeuralNetwork
        participant NetworkConfig
        participant TrainingConfig
        participant InputLayer
        participant DenseLayer
        participant Tensor
        participant LossFunction
        participant Optimizer
    end

    Note over Main: 1#59; Load Dataset
    Main->>DataLoader: loadCSV(filePath)
    DataLoader-->>Main: RawDataset

    Note over Main: 2#59; Preprocess Data
    Main->>Preprocessor: process(RawDataset)
    Preprocessor-->>Main: ProcessedDataset

    Note over Main: 3#59; Build Network Config
    Main->>NetworkConfig: builder()
    Main->>TrainingConfig: builder()
    Main->>InputLayer: InputLayer(size)
    Main->>DenseLayer: DenseLayer(size#59; activation)
    Main->>NetworkConfig: setLayers(InputLayer#59; DenseLayer...)
    Main->>NetworkConfig: setLoss(LossFunction)
    Main->>NetworkConfig: setOptimizer(Optimizer)

    Note over Main: 4#59; Create & Compile Network
    Main->>NeuralNetwork: builder()
    Main->>NeuralNetwork: setNetworkConfig(NetworkConfig)
    Main->>NeuralNetwork: setTrainingConfig(TrainingConfig)
    Main->>NeuralNetwork: compile()

    NeuralNetwork->>NetworkConfig: getLayers()
    loop for each layer i from 1
        NeuralNetwork->>DenseLayer: build(inSize)
        NeuralNetwork->>NetworkConfig: getWeightInitializer()
        NeuralNetwork->>DenseLayer: initialize(layer#59; useBias)
    end

    Note over Main: 5#59; Train Network
    Main->>Tensor: Tensor(X_data)
    Main->>Tensor: Tensor(y_data)
    Main->>NeuralNetwork: train(X#59; y)

    NeuralNetwork->>NetworkConfig: getLoss()
    NeuralNetwork->>NetworkConfig: getOptimizer()
    NeuralNetwork->>NetworkConfig: getLayers()

    loop for each epoch
        NeuralNetwork->>InputLayer: forward(X)
        InputLayer-->>NeuralNetwork: output
        loop for each DenseLayer
            NeuralNetwork->>DenseLayer: forward(prev_output)
            DenseLayer-->>NeuralNetwork: output
        end
        NeuralNetwork->>LossFunction: computeError(output#59; y)
        LossFunction-->>NeuralNetwork: lossValue

        Note over NeuralNetwork: Calculate Gradient
        NeuralNetwork->>Tensor: getData()
        NeuralNetwork->>Tensor: new Tensor(grad)

        loop for each layer from last to first
            NeuralNetwork->>DenseLayer: backward(gradient)
            DenseLayer-->>NeuralNetwork: gradient
            NeuralNetwork->>DenseLayer: updateParameters(Optimizer)
        end
    end

    Note over Main: 6#59; Evaluate Model
    Main->>NeuralNetwork: evaluateMSE(X_test#59; y_test)
    NeuralNetwork->>NeuralNetwork: predict(X_test)
    NeuralNetwork->>LossFunction: computeError(yPred#59; y_test)
    LossFunction-->>NeuralNetwork: mse
    NeuralNetwork-->>Main: mse
```

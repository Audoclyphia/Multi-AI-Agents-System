<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "User Interface"
        actor User as "User"
    end
    box "Data Processing"
        participant Main as "Main"
        participant DataLoader as "DataLoader"
        participant Preprocessor as "Preprocessor"
        participant ProcessedDataset as "ProcessedDataset"
    end
    box "Neural Network"
        participant NeuralNetwork as "NeuralNetwork"
        participant InputLayer as "InputLayer"
        participant DenseLayer as "DenseLayer"
        participant LossFunction as "LossFunction"
        participant Optimizer as "Optimizer"
    end

    User->>+Main: main(args)
    Main->>+DataLoader: loadCSV(filePath)
    DataLoader-->>-Main: RawDataset
    Main->>+Preprocessor: preprocess(RawDataset)
    Preprocessor-->>-Main: ProcessedDataset
    Main->>+NeuralNetwork: compile()
    NeuralNetwork->>NeuralNetwork: validate layers
    alt Invalid Configuration
        NeuralNetwork->>NeuralNetwork: throw InvalidConfigurationException
    else Valid Configuration
        NeuralNetwork->>+InputLayer: getOutputSize()
        InputLayer-->>-NeuralNetwork: size
        loop for each DenseLayer
            NeuralNetwork->>+DenseLayer: build(inSize)
            DenseLayer-->>-NeuralNetwork: self
            NeuralNetwork->>+DenseLayer: initialize(useBias)
            DenseLayer-->>-NeuralNetwork: initialized layer
        end
    end
    NeuralNetwork-->>-Main: compiled network
    Main->>+NeuralNetwork: train(X, y)
    loop for each epoch
        NeuralNetwork->>+InputLayer: forward(X)
        InputLayer-->>-NeuralNetwork: output
        loop for each DenseLayer
            NeuralNetwork->>+DenseLayer: forward(output)
            DenseLayer-->>-NeuralNetwork: output
        end
        NeuralNetwork->>+LossFunction: computeError(output, y)
        LossFunction-->>-NeuralNetwork: lossValue
        NeuralNetwork->>NeuralNetwork: calculate gradient
        loop for each layer (backwards)
            NeuralNetwork->>+DenseLayer: backward(gradient)
            DenseLayer-->>-NeuralNetwork: gradient
            NeuralNetwork->>+DenseLayer: updateParameters(optimizer)
            DenseLayer-->>-NeuralNetwork: updated
        end
    end
    NeuralNetwork-->>-Main: training complete
    Main->>+NeuralNetwork: runPredictionMenu()
    NeuralNetwork->>+NeuralNetwork: predict(X)
    loop for each layer
        NeuralNetwork->>+DenseLayer: forward(output)
        DenseLayer-->>-NeuralNetwork: output
    end
    NeuralNetwork-->>-Main: prediction
    Main-->>-User: display prediction results
```

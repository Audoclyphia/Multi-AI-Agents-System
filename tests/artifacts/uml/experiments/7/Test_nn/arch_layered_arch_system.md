<!-- repo=repo://AbanobEssam19/Test_nn  variation=arch_layered -->

```mermaid
C4Container
    title Container View of Test_nn Neural Network Library
    Person(user, "Data Scientist", "Uses the library to train models on housing data")
    
    System_Boundary(repo, "Test_nn Neural Network Library") {
        Container(neural_core, "Neural Network Core", "Java", "Manages network lifecycle: forward/backward pass, training")
        Container(config, "Configuration", "Java", "Holds network and training parameters")
        Container(layers, "Layers & Activations", "Java", "Dense layers with ReLU, Sigmoid, Tanh, Linear")
        Container(initialization, "Weight Initialization", "Java", "RandomUniform, Xavier strategies")
        Container(optimizers, "Optimization", "Java", "GradientDescent for parameter updates")
        Container(loss, "Loss Functions", "Java", "MSE, CrossEntropy for error calculation")
        Container(data_pipeline, "Data Pipeline", "Java", "Load, preprocess, split housing data")
    }
    
    System_Ext(csv_file, "CSV Dataset", "Raw housing prices data in file")
    System_Ext(console, "Console/UI", "For training and prediction interaction")

    Rel_R(user, data_pipeline, "Provides data config", "CSV schema")
    Rel_R(user, config, "Sets network/training params", "Java API")
    Rel_D(user, neural_core, "Trains model", "train(), predict()")
    
    Rel_D(data_pipeline, csv_file, "Reads", "File I/O")
    Rel_U(data_pipeline, neural_core, "Feeds training data", "Tensors")
    
    Rel_D(config, neural_core, "Configures network", "NetworkConfig")
    Rel_D(initialization, neural_core, "Initializes weights", "WeightInitializer")
    Rel_D(layers, neural_core, "Composes network architecture", "Layer stack")
    Rel_D(optimizers, neural_core, "Updates weights", "Backpropagation")
    Rel_D(loss, neural_core, "Computes error", "LossFunction")
    
    Rel_D(neural_core, console, "Outputs training progress/predictions", "Print/log")
```

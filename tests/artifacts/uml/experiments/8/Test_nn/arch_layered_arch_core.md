<!-- repo=repo://AbanobEssam19/Test_nn  variation=arch_layered -->

```mermaid
C4Container
    title Core Module Architecture
    Person(user, "User", "End user or client of the neural network library")

    System_Boundary(nn_system, "Neural Network Core") {
        Container(neural_network, "NeuralNetwork", "Java", "Manages network lifecycle: forward/backward pass, training")
        Container(tensor, "Tensor", "Java", "Core tensor operations and linear algebra")
        
        Container(dense_layer, "DenseLayer", "Java", "Fully connected layer with activation")
        Container(input_layer, "InputLayer", "Java", "Entry point for input data")
        
        Container(activation_function, "ActivationFunction", "Java", "Interface for activation functions")
        Container(relu, "ReLU", "Java", "Rectified Linear Unit")
        Container(sigmoid, "Sigmoid", "Java", "Sigmoid function")
        Container(tanh, "Tanh", "Java", "Hyperbolic tangent")
        Container(linear, "Linear", "Java", "Linear/identity activation")
        
        Container(network_config, "NetworkConfig", "Java", "Holds layer, loss, optimizer config")
        Container(training_config, "TrainingConfig", "Java", "Training parameters: epochs, learning rate")
        
        Container(weight_initializer, "WeightInitializer", "Java", "Interface for weight init strategies")
        Container(xavier, "Xavier", "Java", "Xavier/Glorot initialization")
        Container(random_uniform, "RandomUniform", "Java", "Uniform random initialization")
        
        Container(loss_function, "LossFunction", "Java", "Interface for loss computation")
        Container(mse, "MeanSquaredError", "Java", "MSE loss for regression")
        Container(cross_entropy, "CrossEntropy", "Java", "Cross-entropy loss for classification")
        
        Container(optimizer, "Optimizer", "Java", "Optimization algorithm interface")
        Container(gradient_descent, "GradientDescent", "Java", "Basic gradient descent")
        
        Container(training_exception, "TrainingException", "Java", "Errors during training")
        Container(dimension_mismatch, "DimensionMismatchException", "Java", "Tensor dimension errors")
        Container(invalid_config, "InvalidConfigurationException", "Java", "Invalid setup errors")
    }

    Rel_D(user, neural_network, "Uses", "API")
    Rel_D(neural_network, dense_layer, "Uses", "Forward/Backward pass")
    Rel_D(neural_network, input_layer, "Uses", "Input handling")
    Rel_D(dense_layer, activation_function, "Uses", "Apply activation")
    Rel_L(activation_function, relu, "Implements")
    Rel_R(activation_function, sigmoid, "Implements")
    Rel_D(activation_function, tanh, "Implements")
    Rel_L(tanh, linear, "Implements")
    Rel_D(neural_network, tensor, "Relies on", "Matrix operations")
    Rel_D(neural_network, network_config, "Reads", "Layer/optimizer setup")
    Rel_D(neural_network, training_config, "Reads", "Training hyperparameters")
    Rel_D(neural_network, weight_initializer, "Uses", "Initialize weights")
    Rel_L(weight_initializer, xavier, "Implements")
    Rel_R(weight_initializer, random_uniform, "Implements")
    Rel_D(neural_network, loss_function, "Uses", "Compute loss")
    Rel_L(loss_function, mse, "Implements")
    Rel_R(loss_function, cross_entropy, "Implements")
    Rel_D(neural_network, optimizer, "Uses", "Update weights")
    Rel_L(optimizer, gradient_descent, "Implements")
    Rel_U(neural_network, training_exception, "Throws", "On training errors")
    Rel_U(tensor, dimension_mismatch, "Throws", "On shape mismatch")
    Rel_U(network_config, invalid_config, "Throws", "On invalid setup")
```

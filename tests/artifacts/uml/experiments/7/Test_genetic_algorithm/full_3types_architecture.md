<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
C4Container
    title Architecture Diagram
    Person(user, "User", "End user of the application")

    System_Boundary(ga_system, "Genetic Algorithm Library") {
        Container(chromosome, "Chromosome Module", "Java", "Handles chromosome representations (Binary, Integer, FloatingPoint) and fitness evaluation")
        Container(operators, "Operators Module", "Java", "Manages genetic operations: selection, crossover, mutation, replacement")
        Container(core, "Core Engine", "Java", "Orchestrates GA execution: configuration, progress tracking, optimization loop")
        Container(factory, "Factory Module", "Java", "Creates chromosomes and operators based on configuration")
    }

    System_Boundary(usecases, "Artistic Image Approximation") {
        Container(ui, "ArtisticApproximationUI", "Java", "User interface for image approximation")
        Container(image_processing, "Image Rendering & Mutation", "Java", "Renders images from shapes, applies shape-specific mutations")
        Container(infeasible_check, "Feasibility Checker", "Java", "Validates chromosome constraints for image approximation")
    }

    Rel_R(user, ui, "Uses", "UI Interaction")
    Rel_D(ui, core, "Configures and starts", "GAExecution")
    Rel_D(core, factory, "Uses to create", "Chromosome/Operator Instances")
    Rel_D(core, chromosome, "Evaluates fitness of", "Chromosomes")
    Rel_D(core, operators, "Applies", "Selection/Crossover/Mutation/Replacement")
    Rel_D(operators, chromosome, "Modifies", "Chromosome Data")
    Rel_D(image_processing, chromosome, "Converts to/from", "Image Data")
    Rel_D(infeasible_check, chromosome, "Validates", "Constraints")
    Rel_U(chromosome, factory, "Created by", "Factory Pattern")
```

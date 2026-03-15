<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=arch_layered -->

```mermaid
C4Container
    title Container Diagram for Genetic Algorithm Library
    Person(user, "User", "End user interacting with the application")

    System_Boundary(ga_library, "Genetic Algorithm Library") {
        Container(chromosome, "Chromosome Module", "Java", "Handles chromosome representations (binary, integer, floating-point) and fitness evaluation")
        Container(operators, "Operators Module", "Java", "Implements selection, crossover, mutation, and replacement strategies")
        Container(core, "Core Engine", "Java", "Manages GA lifecycle, configuration, and execution flow")
        Container(factory, "Factory Module", "Java", "Creates chromosomes and operators based on configuration")
    }

    System_Boundary(usecase, "Artistic Image Approximation") {
        Container(ui, "UI Component", "Java", "User interface for image approximation use case")
        Container(image_approx, "Image Approximation Logic", "Java", "Applies GA to approximate images using shapes")
    }

    Rel_R(user, ui, "Uses", "GUI")
    Rel_D(ui, core, "Triggers execution", "Method call")
    Rel_D(core, factory, "Creates components", "Object instantiation")
    Rel_D(factory, chromosome, "Generates chromosomes", "Object creation")
    Rel_D(factory, operators, "Generates operators", "Object creation")
    Rel_D(core, operators, "Applies genetic operations", "Method calls")
    Rel_D(operators, chromosome, "Modifies chromosomes", "Gene manipulation")
    Rel_D(image_approx, chromosome, "Uses shape-based chromosomes", "Custom chromosome implementation")
    Rel_D(image_approx, core, "Runs genetic algorithm", "Execution control")
    Rel_R(image_approx, ui, "Updates rendering", "Image data")
```

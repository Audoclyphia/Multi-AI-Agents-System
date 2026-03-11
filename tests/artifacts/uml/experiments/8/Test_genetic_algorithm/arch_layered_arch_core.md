<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=arch_layered -->

```mermaid
C4Container
    title Core Module Architecture
    Person(user, "User", "End user of the genetic algorithm library")

    System_Boundary(ga_system, "Genetic Algorithm Core") {
        Container(chromosome, "Chromosome Module", "Java", "Handles chromosome representations (Binary, Integer, FloatingPoint) and fitness evaluation")
        Container(operators, "Operators Module", "Java", "Manages genetic operations: selection, crossover, mutation, replacement")
        Container(core, "Core Engine", "Java", "Orchestrates GA execution, configuration (GAConfig), and progress tracking (GAProgressListener)")
        Container(factories, "Factories", "Java", "Creates chromosomes and operators via factory patterns (ChromosomeFactory, OperatorFactory)")
    }

    System_Boundary(usecases, "Use Cases") {
        Container(artistic_approx, "Artistic Image Approximation", "Java", "Application of GA to approximate images using shapes")
    }

    Rel_R(user, core, "Configures and runs", "API")
    Rel_D(core, chromosome, "Uses for population individuals", "Java")
    Rel_D(core, operators, "Applies genetic operations during evolution", "Java")
    Rel_D(core, factories, "Instantiates components based on configuration", "Java")
    Rel_D(operators, chromosome, "Modifies chromosomes via mutation/crossover", "Java")
    Rel_D(factories, chromosome, "Generates initial population", "Java")
    Rel_D(factories, operators, "Provides configured operators", "Java")
    Rel_L(artistic_approx, chromosome, "Uses shape-based chromosomes", "Java")
    Rel_L(artistic_approx, operators, "Uses custom mutation operators", "Java")
    Rel_U(artistic_approx, core, "Executes image approximation via GA engine", "Java")
```

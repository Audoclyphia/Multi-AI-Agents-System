<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    %% Core Genetic Algorithm Components
    namespace ga_core {
        class GeneticAlgorithmEngine {
            <<Class>>
            +start(): void
            +stop(): void
        }
        class GAConfig {
            <<Class>>
            +getPopulationSize(): int
            +getMutationRate(): double
        }
        class GAProgressListener {
            <<Interface>>
            +onGenerationComplete(): void
        }
        class Optimization {
            <<Enumeration>>
            MINIMIZE
            MAXIMIZE
        }
    }

    %% Chromosome Hierarchy
    namespace chromosome {
        class Chromosome~T~ {
            <<Interface>>
            +copy(): Chromosome~T~
            +length(): int
            +getGenes(): List~T~
            +getFitness(): double
        }
        class BinaryChromosome {
            <<Class>>
            -genes: List~Integer~
            -fitnessFunction: FitnessFunction~Integer~
            -fitness: Double
            +copy(): Chromosome~Integer~
            +getFitness(): double
        }
        class IntegerChromosome {
            <<Class>>
            -genes: List~Integer~
            -fitnessFunction: FitnessFunction~Integer~
            -fitness: Double
            +copy(): Chromosome~Integer~
        }
        class FloatingPointChromosome {
            <<Class>>
            -genes: List~Double~
            -fitnessFunction: FitnessFunction~Double~
            -fitness: Double
            +copy(): Chromosome~Double~
        }
        class FitnessFunction~T~ {
            <<Interface>>
            +evaluate(Chromosome~T~): double
        }
        class InfeasibleCheck~T~ {
            <<Interface>>
            +isInfeasible(Chromosome~T~): boolean
        }
        class Range~T~ {
            <<Class>>
            -lower: T
            -upper: T
        }
    }

    %% Chromosome Factories
    namespace chromosome_factory {
        class ChromosomeFactory~T~ {
            <<Interface>>
            +create(): Chromosome~T~
        }
        class BinaryChromosomeFactory {
            <<Class>>
            +create(): Chromosome~Integer~
        }
        class IntegerChromosomeFactory {
            <<Class>>
            +create(): Chromosome~Integer~
        }
        class FloatingPointChromosomeFactory {
            <<Class>>
            +create(): Chromosome~Double~
        }
    }

    %% Operators
    namespace selection {
        class SelectionStrategy {
            <<Interface>>
            +select(List~Chromosome~): List~Chromosome~
        }
        class TournamentSelection {
            <<Class>>
        }
        class RouletteWheelSelection {
            <<Class>>
        }
        class RankSelection {
            <<Class>>
        }
    }

    namespace crossover {
        class Crossover {
            <<Interface>>
            +cross(Chromosome, Chromosome): List~Chromosome~
        }
        class SinglePointCrossover {
            <<Class>>
        }
        class NPointCrossover {
            <<Class>>
        }
        class OrderOneCrossover {
            <<Class>>
        }
    }

    namespace mutation {
        class Mutation~T~ {
            <<Interface>>
            +mutate(Chromosome~T~): void
        }
        class FlipMutation {
            <<Class>>
        }
        class UniformMutation {
            <<Class>>
        }
        class NonUniformMutation {
            <<Class>>
        }
        class SwapMutation {
            <<Class>>
        }
        class InversionMutation {
            <<Class>>
        }
    }

    namespace replacement {
        class Replacement {
            <<Interface>>
            +replace(List~Chromosome~, List~Chromosome~): List~Chromosome~
        }
        class GenerationalReplacement {
            <<Class>>
        }
        class ElitistReplacement {
            <<Class>>
        }
        class SteadyStateReplacement {
            <<Class>>
        }
    }

    %% Use Case: Artistic Image Approximation
    namespace artistic_image_approximation {
        class ArtisticApproximationUI {
            <<Class>>
            +initUI(): void
            +startGaAction(): void
            +stopGaAction(): void
        }
        class ShapeInfeasibleCheck {
            <<Class>>
            +isInfeasible(Chromosome): boolean
        }
        class ShapeMSE {
            <<Class>>
            +evaluate(Chromosome): double
        }
        class ImageRenderer {
            <<Class>>
            +render(Chromosome): BufferedImage
        }
    }

    %% Relationships: Inheritance & Implementation
    GeneticAlgorithmEngine --> GAConfig : uses
    GeneticAlgorithmEngine --> GAProgressListener : notifies
    GeneticAlgorithmEngine --> SelectionStrategy : uses
    GeneticAlgorithmEngine --> Crossover : uses
    GeneticAlgorithmEngine --> Mutation : uses
    GeneticAlgorithmEngine --> Replacement : uses

    BinaryChromosome --|> Chromosome : implements
    IntegerChromosome --|> Chromosome : implements
    FloatingPointChromosome --|> Chromosome : implements

    BinaryChromosomeFactory --|> ChromosomeFactory : implements
    IntegerChromosomeFactory --|> ChromosomeFactory : implements
    FloatingPointChromosomeFactory --|> ChromosomeFactory : implements

    TournamentSelection --|> SelectionStrategy : implements
    RouletteWheelSelection --|> SelectionStrategy : implements
    RankSelection --|> SelectionStrategy : implements

    SinglePointCrossover --|> Crossover : implements
    NPointCrossover --|> Crossover : implements
    OrderOneCrossover --|> Crossover : implements

    FlipMutation --|> Mutation : implements
    UniformMutation --|> Mutation : implements
    NonUniformMutation --|> Mutation : implements
    SwapMutation --|> Mutation : implements
    InversionMutation --|> Mutation : implements

    GenerationalReplacement --|> Replacement : implements
    ElitistReplacement --|> Replacement : implements
    SteadyStateReplacement --|> Replacement : implements

    ShapeInfeasibleCheck --|> InfeasibleCheck : implements
    ShapeMSE --|> FitnessFunction : implements

    ArtisticApproximationUI --> GeneticAlgorithmEngine : controls
    ArtisticApproximationUI --> ImageRenderer : uses
    ArtisticApproximationUI --> ShapeMSE : uses
```

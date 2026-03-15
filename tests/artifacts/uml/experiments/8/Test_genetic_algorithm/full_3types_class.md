<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    %% Core Genetic Algorithm Components
    class GeneticAlgorithmEngine {
        <<Class>>
        +run(): void
        +addProgressListener(GAProgressListener): void
    }
    class GAConfig {
        <<Class>>
        +getPopulationSize(): int
        +getCrossoverRate(): double
        +getMutationRate(): double
        +getOptimization(): Optimization
    }
    class GAProgressListener {
        <<Interface>>
        +generationCompleted(int, double)
        +algorithmFinished(Chromosome)
    }
    class Optimization {
        <<Class>>
        +MINIMIZE
        +MAXIMIZE
    }

    %% Chromosome Hierarchy
    class Chromosome~T~ {
        <<Interface>>
        +copy(): Chromosome~T~
        +length(): int
        +getGenes(): List~T~
        +setGenes(List~T~)
        +getFitness(): double
        +getFitnessFunction(): FitnessFunction~T~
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
        +getLower(): T
        +getUpper(): T
    }

    %% Concrete Chromosome Types
    class BinaryChromosome {
        <<Class>>
        +genes: List~Integer~
        +fitness: Double
        +range: Range~Integer~
    }
    class IntegerChromosome {
        <<Class>>
        +genes: List~Integer~
        +fitness: Double
        +range: Range~Integer~
    }
    class FloatingPointChromosome {
        <<Class>>
        +genes: List~Double~
        +fitness: Double
        +range: Range~Double~
    }

    %% Factories
    class ChromosomeFactory~T~ {
        <<Interface>>
        +createRandomChromosome(int, Range~T~, Range~T~, FitnessFunction~T~): Chromosome~T~
    }
    class BinaryChromosomeFactory {
        <<Class>>
    }
    class IntegerChromosomeFactory {
        <<Class>>
    }
    class FloatingPointChromosomeFactory {
        <<Class>>
    }

    %% Operators: Selection
    class SelectionStrategy {
        <<Interface>>
        +select(List~Chromosome~, int): List~Chromosome~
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

    %% Operators: Crossover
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

    %% Operators: Mutation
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

    %% Operators: Replacement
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

    %% Artistic Image Approximation Use Case
    class ArtisticApproximationUI {
        <<Class>>
        +loadImageAction(): void
        +startGaAction(): void
        +stopGaAction(): void
        +saveImageAction(): void
    }
    class ShapeMSE {
        <<Class>>
        +evaluate(Chromosome): double
    }
    class ShapeInfeasibleCheck {
        <<Class>>
        +isInfeasible(Chromosome): boolean
    }

    %% Relationships
    GeneticAlgorithmEngine --> GAConfig : uses
    GeneticAlgorithmEngine --> GAProgressListener : notifies
    GeneticAlgorithmEngine --> SelectionStrategy : uses
    GeneticAlgorithmEngine --> Crossover : uses
    GeneticAlgorithmEngine --> Mutation : uses
    GeneticAlgorithmEngine --> Replacement : uses
    GeneticAlgorithmEngine --> ChromosomeFactory~T~ : uses

    Chromosome~T~ <|-- BinaryChromosome
    Chromosome~T~ <|-- IntegerChromosome
    Chromosome~T~ <|-- FloatingPointChromosome

    Chromosome~T~ --> FitnessFunction~T~ : has
    Chromosome~T~ --> Range~T~ : bounded by
    Chromosome~T~ ..> InfeasibleCheck~T~ : checked by

    ChromosomeFactory~T~ <|-- BinaryChromosomeFactory
    ChromosomeFactory~T~ <|-- IntegerChromosomeFactory
    ChromosomeFactory~T~ <|-- FloatingPointChromosomeFactory

    FitnessFunction~T~ <|-- ShapeMSE
    InfeasibleCheck~T~ <|-- ShapeInfeasibleCheck

    SelectionStrategy <|-- TournamentSelection
    SelectionStrategy <|-- RouletteWheelSelection
    SelectionStrategy <|-- RankSelection

    Crossover <|-- SinglePointCrossover
    Crossover <|-- NPointCrossover
    Crossover <|-- OrderOneCrossover

    Mutation~T~ <|-- FlipMutation
    Mutation~T~ <|-- UniformMutation
    Mutation~T~ <|-- NonUniformMutation

    Replacement <|-- GenerationalReplacement
    Replacement <|-- ElitistReplacement
    Replacement <|-- SteadyStateReplacement

    ArtisticApproximationUI --> GeneticAlgorithmEngine : controls
    ArtisticApproximationUI --> ShapeMSE : uses
    ArtisticApproximationUI --> ShapeInfeasibleCheck : uses
```

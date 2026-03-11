<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    %% Core Chromosome Hierarchy
    namespace chromosome {
        class Chromosome {
            <<Interface>>
            +copy(): Chromosome~T~
            +length(): int
            +getGenes(): List~T~
            +getFitness(): Double
        }

        class BinaryChromosome {
            -genes: List~Integer~
            -fitnessFunction: FitnessFunction~Integer~
            -fitness: Double
            -range: Range~Integer~
            +copy(): Chromosome~Integer~
            +length(): int
            +getGenes(): List~Integer~
            +getFitness(): Double
        }

        class IntegerChromosome {
            -genes: List~Integer~
            -fitnessFunction: FitnessFunction~Integer~
            -fitness: Double
            -range: Range~Integer~
            +copy(): Chromosome~Integer~
            +length(): int
            +getGenes(): List~Integer~
            +getFitness(): Double
        }

        class FloatingPointChromosome {
            -genes: List~Double~
            -fitnessFunction: FitnessFunction~Double~
            -fitness: Double
            -range: Range~Double~
            +copy(): Chromosome~Double~
            +length(): int
            +getGenes(): List~Double~
            +getFitness(): Double
        }

        class FitnessFunction {
            <<Interface>>
            +evaluate(chromosome: Chromosome~T~): Double
        }

        class InfeasibleCheck {
            <<Interface>>
            +isInfeasible(chromosome: Chromosome~T~): boolean
        }

        class Range~T~ {
            -lower: T
            -upper: T
            +getLower(): T
            +getUpper(): T
        }
    }

    %% Factory Hierarchy
    namespace chromosome {
        class ChromosomeFactory {
            <<Interface>>
            +create(): Chromosome~T~
        }

        class BinaryChromosomeFactory {
            +create(): Chromosome~Integer~
        }

        class IntegerChromosomeFactory {
            +create(): Chromosome~Integer~
        }

        class FloatingPointChromosomeFactory {
            +create(): Chromosome~Double~
        }
    }

    %% Core Engine
    namespace core {
        class GeneticAlgorithmEngine {
            -config: GAConfig
            -chromosomeFactory: ChromosomeFactory~T~
            -fitnessFunction: FitnessFunction~T~
            -selection: SelectionStrategy~T~
            -crossover: Crossover~T~
            -mutation: Mutation~T~
            -replacement: Replacement~T~
            +run(): Chromosome~T~
        }

        class GAConfig {
            +populationSize: int
            +maxGenerations: int
            +crossoverRate: double
            +mutationRate: double
            +optimization: Optimization
        }

        class Optimization {
            <<Enumeration>>
            MINIMIZE
            MAXIMIZE
        }
    }

    %% Operators Hierarchy
    namespace operators {
        class SelectionStrategy {
            <<Interface>>
            +select(population: List~Chromosome~T~~): List~Chromosome~T~~
        }

        class Crossover {
            <<Interface>>
            +crossover(parent1: Chromosome~T~, parent2: Chromosome~T~): List~Chromosome~T~~
        }

        class Mutation {
            <<Interface>>
            +mutate(chromosome: Chromosome~T~): void
        }

        class Replacement {
            <<Interface>>
            +replace(population: List~Chromosome~T~, offspring: List~Chromosome~T~): List~Chromosome~T~
        }
    }

    %% Selection Implementations
    namespace operators {
        class TournamentSelection {
            +select(population: List~Chromosome~T~~): List~Chromosome~T~~
        }

        class RouletteWheelSelection {
            +select(population: List~Chromosome~T~~): List~Chromosome~T~~
        }

        class RankSelection {
            +select(population: List~Chromosome~T~~): List~Chromosome~T~~
        }
    }

    %% Crossover Implementations
    namespace operators {
        class SinglePointCrossover {
            +crossover(parent1: Chromosome~T~, parent2: Chromosome~T~): List~Chromosome~T~~
        }

        class NPointCrossover {
            +crossover(parent1: Chromosome~T~, parent2: Chromosome~T~): List~Chromosome~T~~
        }

        class OrderOneCrossover {
            +crossover(parent1: Chromosome~T~, parent2: Chromosome~T~): List~Chromosome~T~~
        }
    }

    %% Mutation Implementations
    namespace operators {
        class FlipMutation {
            +mutate(chromosome: Chromosome~T~): void
        }

        class UniformMutation {
            +mutate(chromosome: Chromosome~T~): void
        }

        class SwapMutation {
            +mutate(chromosome: Chromosome~T~): void
        }

        class InversionMutation {
            +mutate(chromosome: Chromosome~T~): void
        }

        class NonUniformMutation {
            +mutate(chromosome: Chromosome~T~): void
        }
    }

    %% Replacement Implementations
    namespace operators {
        class GenerationalReplacement {
            +replace(population: List~Chromosome~T~, offspring: List~Chromosome~T~): List~Chromosome~T~
        }

        class ElitistReplacement {
            +replace(population: List~Chromosome~T~, offspring: List~Chromosome~T~): List~Chromosome~T~
        }

        class SteadyStateReplacement {
            +replace(population: List~Chromosome~T~, offspring: List~Chromosome~T~): List~Chromosome~T~
        }
    }

    %% Artistic Image Approximation Classes
    namespace artisticImageApproximation {
        class ShapeInfeasibleCheck {
            +isInfeasible(chromosome: Chromosome~T~): boolean
        }

        class ShapeMSE {
            +evaluate(chromosome: Chromosome~T~): Double
        }

        class ImageRenderer {
            +render(chromosome: Chromosome~T~): BufferedImage
        }

        class ArtisticApproximationUI {
            +start(): void
        }

        class Utils {
            +pixelToGene(pixel: int): double
            +geneToPixel(gene: double): int
        }

        class ShapeFactory {
            +createShape(): Shape
        }
    }

    %% Relationships - Inheritance
    BinaryChromosome --|> Chromosome
    IntegerChromosome --|> Chromosome
    FloatingPointChromosome --|> Chromosome

    BinaryChromosomeFactory --|> ChromosomeFactory
    IntegerChromosomeFactory --|> ChromosomeFactory
    FloatingPointChromosomeFactory --|> ChromosomeFactory

    TournamentSelection --|> SelectionStrategy
    RouletteWheelSelection --|> SelectionStrategy
    RankSelection --|> SelectionStrategy

    SinglePointCrossover --|> Crossover
    NPointCrossover --|> Crossover
    OrderOneCrossover --|> Crossover

    FlipMutation --|> Mutation
    UniformMutation --|> Mutation
    SwapMutation --|> Mutation
    InversionMutation --|> Mutation
    NonUniformMutation --|> Mutation

    GenerationalReplacement --|> Replacement
    ElitistReplacement --|> Replacement
    SteadyStateReplacement --|> Replacement

    ShapeInfeasibleCheck --|> InfeasibleCheck
    ShapeMSE --|> FitnessFunction

    %% Relationships - Associations/Dependencies
    GeneticAlgorithmEngine --> GAConfig : uses
    GeneticAlgorithmEngine --> ChromosomeFactory : uses
    GeneticAlgorithmEngine --> FitnessFunction : uses
    GeneticAlgorithmEngine --> SelectionStrategy : uses
    GeneticAlgorithmEngine --> Crossover : uses
    GeneticAlgorithmEngine --> Mutation : uses
    GeneticAlgorithmEngine --> Replacement : uses

    BinaryChromosome --> FitnessFunction : uses
    BinaryChromosome --> Range : uses
    BinaryChromosome --> InfeasibleCheck : uses

    IntegerChromosome --> FitnessFunction : uses
    IntegerChromosome --> Range : uses
    IntegerChromosome --> InfeasibleCheck : uses

    FloatingPointChromosome --> FitnessFunction : uses
    FloatingPointChromosome --> Range : uses
    FloatingPointChromosome --> InfeasibleCheck : uses

    ArtisticApproximationUI --> GeneticAlgorithmEngine : uses
    ArtisticApproximationUI --> ImageRenderer : uses
    ArtisticApproximationUI --> ShapeFactory : uses

    ImageRenderer --> ShapeMSE : uses
    Utils ..> BinaryChromosome : uses
```

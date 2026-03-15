<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace chromosome {
        class Chromosome {
            <<Interface>>
            +getFitness() Double
            +copy() Chromosome
            +getGenes() List~Object~
            +setGenes(List~Object~) void
            +length() int
        }
        class BinaryChromosome {
            +BinaryChromosome(List~Integer~)
            +copy() BinaryChromosome
            +getFitness() Double
            +getGenes() List~Integer~
            +setGenes(List~Integer~) void
            +length() int
            +equals(Object) boolean
            +hashCode() int
        }
        class IntegerChromosome {
            +copy() IntegerChromosome
            +getFitness() Double
        }
        class FloatingPointChromosome {
            +copy() FloatingPointChromosome
            +getFitness() Double
        }
        class FitnessFunction {
            <<Interface>>
        }
        class InfeasibleCheck {
            <<Interface>>
        }
    }

    namespace chromosome_factory {
        class ChromosomeFactory {
            <<Interface>>
        }
        class BinaryChromosomeFactory {
            +createRandom() Chromosome
        }
        class IntegerChromosomeFactory {
            +createRandom() Chromosome
        }
        class FloatingPointChromosomeFactory {
            +createRandom() Chromosome
        }
        class Range {
            +getLower() double
            +getUpper() double
        }
    }

    namespace operators {
        class Crossover {
            <<Interface>>
        }
        class SinglePointCrossover {
            +apply(Chromosome, Chromosome) List~Chromosome~
        }
        class NPointCrossover {
            +apply(Chromosome, Chromosome) List~Chromosome~
        }
        class OrderOneCrossover {
            +apply(Chromosome, Chromosome) List~Chromosome~
        }
        class Mutation {
            <<Interface>>
        }
        class FlipMutation {
            +apply(Chromosome) Chromosome
        }
        class UniformMutation {
            +apply(Chromosome) Chromosome
        }
        class SwapMutation {
            +apply(Chromosome) Chromosome
        }
        class InversionMutation {
            +apply(Chromosome) Chromosome
        }
        class NonUniformMutation {
            +apply(Chromosome) Chromosome
        }
        class PixelMutation {
            +apply(Chromosome) Chromosome
        }
        class SelectionStrategy {
            <<Interface>>
        }
        class TournamentSelection {
            +select(List~Chromosome~) Chromosome
        }
        class RankSelection {
            +select(List~Chromosome~) Chromosome
        }
        class RouletteWheelSelection {
            +select(List~Chromosome~) Chromosome
        }
        class Replacement {
            <<Interface>>
        }
        class GenerationalReplacement {
            +replace(List~Chromosome~, List~Chromosome~) List~Chromosome~
        }
        class ElitistReplacement {
            +replace(List~Chromosome~, List~Chromosome~) List~Chromosome~
        }
        class SteadyStateReplacement {
            +replace(List~Chromosome~, List~Chromosome~) List~Chromosome~
        }
    }

    namespace core {
        class GeneticAlgorithmEngine {
            +run() Chromosome
        }
        class GAConfig {
            +getPopulationSize() int
            +getMaxGenerations() int
            +getCrossoverRate() double
            +getMutationRate() double
        }
        class GAProgressListener {
            <<Interface>>
            +onGenerationComplete(int, Chromosome) void
            +onAlgorithmComplete(Chromosome) void
        }
        class Optimization {
            <<Enumeration>>
            MINIMIZE
            MAXIMIZE
        }
    }

    namespace usecases {
        class ShapeInfeasibleCheck {
            +isFeasible(Chromosome) boolean
        }
        class ShapeMutation {
            +apply(Chromosome) Chromosome
        }
    }

    BinaryChromosome ..|> Chromosome
    IntegerChromosome ..|> Chromosome
    FloatingPointChromosome ..|> Chromosome

    BinaryChromosomeFactory ..|> ChromosomeFactory
    IntegerChromosomeFactory ..|> ChromosomeFactory
    FloatingPointChromosomeFactory ..|> ChromosomeFactory

    SinglePointCrossover ..|> Crossover
    NPointCrossover ..|> Crossover
    OrderOneCrossover ..|> Crossover

    FlipMutation ..|> Mutation
    UniformMutation ..|> Mutation
    SwapMutation ..|> Mutation
    InversionMutation ..|> Mutation
    NonUniformMutation ..|> Mutation
    PixelMutation ..|> Mutation
    ShapeMutation ..|> Mutation

    TournamentSelection ..|> SelectionStrategy
    RankSelection ..|> SelectionStrategy
    RouletteWheelSelection ..|> SelectionStrategy

    GenerationalReplacement ..|> Replacement
    ElitistReplacement ..|> Replacement
    SteadyStateReplacement ..|> Replacement

    ShapeInfeasibleCheck ..|> InfeasibleCheck

    GeneticAlgorithmEngine --> GAConfig
    GeneticAlgorithmEngine --> SelectionStrategy
    GeneticAlgorithmEngine --> Crossover
    GeneticAlgorithmEngine --> Mutation
    GeneticAlgorithmEngine --> Replacement
    GeneticAlgorithmEngine ..> GAProgressListener
    GeneticAlgorithmEngine ..> Chromosome

    Chromosome ..> FitnessFunction
    ChromosomeFactory ..> Range
```

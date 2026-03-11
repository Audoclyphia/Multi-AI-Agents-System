<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace chromosome {
        class Chromosome {
            <<Interface>>
            +copy() Chromosome
            +length() int
            +getGenes() List~T~
            +setGenes(List~T~) void
            +getFitness() double
        }
        class BinaryChromosome {
            +BinaryChromosome(List~Integer~)
            +copy() Chromosome
            +length() int
            +getGenes() List~Integer~
            +setGenes(List~Integer~) void
            +getFitness() double
        }
        class IntegerChromosome {
            +copy() Chromosome
            +length() int
            +getGenes() List~Integer~
            +setGenes(List~Integer~) void
            +getFitness() double
        }
        class FloatingPointChromosome {
            +copy() Chromosome
            +length() int
            +getGenes() List~Double~
            +setGenes(List~Double~) void
            +getFitness() double
        }
        class ChromosomeFactory {
            <<Interface>>
            +createRandomChromosome() Chromosome
        }
        class BinaryChromosomeFactory {
            +createRandomChromosome() Chromosome
        }
        class IntegerChromosomeFactory {
            +createRandomChromosome() Chromosome
        }
        class FloatingPointChromosomeFactory {
            +createRandomChromosome() Chromosome
        }
        class FitnessFunction {
            <<Interface>>
            +evaluate(Chromosome) double
        }
        class InfeasibleCheck {
            <<Interface>>
            +isFeasible(Chromosome) boolean
        }
    }

    namespace operators {
        class SelectionStrategy {
            <<Interface>>
            +select(List~Chromosome~) Chromosome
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
        class Crossover {
            <<Interface>>
            +crossover(Chromosome, Chromosome) List~Chromosome~
        }
        class SinglePointCrossover {
            +crossover(Chromosome, Chromosome) List~Chromosome~
        }
        class NPointCrossover {
            +crossover(Chromosome, Chromosome) List~Chromosome~
        }
        class OrderOneCrossover {
            +crossover(Chromosome, Chromosome) List~Chromosome~
        }
        class Mutation {
            <<Interface>>
            +mutate(Chromosome) Chromosome
        }
        class FlipMutation {
            +mutate(Chromosome) Chromosome
        }
        class UniformMutation {
            +mutate(Chromosome) Chromosome
        }
        class SwapMutation {
            +mutate(Chromosome) Chromosome
        }
        class InversionMutation {
            +mutate(Chromosome) Chromosome
        }
        class Replacement {
            <<Interface>>
            +replace(List~Chromosome~, List~Chromosome~) List~Chromosome~
        }
        class GenerationalReplacement {
            +replace(List~Chromosome~, List~Chromosome~) List~Chromosome~
        }
        class ElitistReplacement {
            +replace(List~Chromosome~, List~Chromosome~) List~Chromosome~
        }
    }

    namespace core {
        class GeneticAlgorithmEngine {
            +run() List~Chromosome~
        }
        class GAConfig {
            +populationSize: int
            +maxGenerations: int
            +crossoverRate: double
            +mutationRate: double
        }
        class GAProgressListener {
            <<Interface>>
            +onGenerationComplete(int, Chromosome) void
        }
    }

    namespace usecases {
        class ShapeInfeasibleCheck {
            +isFeasible(Chromosome) boolean
        }
    }

    BinaryChromosome ..|> Chromosome
    IntegerChromosome ..|> Chromosome
    FloatingPointChromosome ..|> Chromosome

    BinaryChromosomeFactory ..|> ChromosomeFactory
    IntegerChromosomeFactory ..|> ChromosomeFactory
    FloatingPointChromosomeFactory ..|> ChromosomeFactory

    TournamentSelection ..|> SelectionStrategy
    RankSelection ..|> SelectionStrategy
    RouletteWheelSelection ..|> SelectionStrategy

    SinglePointCrossover ..|> Crossover
    NPointCrossover ..|> Crossover
    OrderOneCrossover ..|> Crossover

    FlipMutation ..|> Mutation
    UniformMutation ..|> Mutation
    SwapMutation ..|> Mutation
    InversionMutation ..|> Mutation

    GenerationalReplacement ..|> Replacement
    ElitistReplacement ..|> Replacement

    ShapeInfeasibleCheck ..|> InfeasibleCheck

    GeneticAlgorithmEngine ..> SelectionStrategy
    GeneticAlgorithmEngine ..> Crossover
    GeneticAlgorithmEngine ..> Mutation
    GeneticAlgorithmEngine ..> Replacement
    GeneticAlgorithmEngine ..> GAConfig
    GeneticAlgorithmEngine ..> GAProgressListener
    GeneticAlgorithmEngine ..> Chromosome
    GeneticAlgorithmEngine ..> FitnessFunction

    BinaryChromosome ~~ IntegerChromosome
    IntegerChromosome ~~ FloatingPointChromosome

    BinaryChromosomeFactory ~~ IntegerChromosomeFactory
    IntegerChromosomeFactory ~~ FloatingPointChromosomeFactory

    TournamentSelection ~~ RankSelection
    RankSelection ~~ RouletteWheelSelection

    SinglePointCrossover ~~ NPointCrossover
    NPointCrossover ~~ OrderOneCrossover

    FlipMutation ~~ UniformMutation
    UniformMutation ~~ SwapMutation
    SwapMutation ~~ InversionMutation

    GenerationalReplacement ~~ ElitistReplacement
```

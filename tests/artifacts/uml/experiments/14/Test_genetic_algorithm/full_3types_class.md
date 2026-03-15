<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace chromosome {
        class Chromosome {
            <<Interface>>
            +getFitness() double
            +getGenes() List~Object~
            +setGenes(List~Object~) void
            +length() int
            +copy() Chromosome
        }
        
        class IntegerChromosome {
            +IntegerChromosome(List~Integer~)
            +copy() Chromosome
            +getFitness() double
            +getGenes() List~Object~
            +setGenes(List~Object~) void
            +length() int
        }
        
        class BinaryChromosome {
            +BinaryChromosome(List~Integer~)
            +copy() Chromosome
            +getFitness() double
            +getGenes() List~Object~
            +setGenes(List~Object~) void
            +length() int
        }
        
        class FloatingPointChromosome {
            +FloatingPointChromosome(List~Double~)
            +copy() Chromosome
            +getFitness() double
            +getGenes() List~Object~
            +setGenes(List~Object~) void
            +length() int
        }
        
        class ChromosomeFactory {
            <<Interface>>
            +createChromosome() Chromosome
        }
        
        class IntegerChromosomeFactory {
            +createChromosome() Chromosome
        }
        
        class BinaryChromosomeFactory {
            +createChromosome() Chromosome
        }
        
        class FloatingPointChromosomeFactory {
            +createChromosome() Chromosome
        }
        
        class FitnessFunction {
            <<Interface>>
            +evaluate(Chromosome) double
        }
        
        class InfeasibleCheck {
            <<Interface>>
            +isFeasible(Chromosome) boolean
        }
        
        class Range {
            +lower double
            +upper double
        }
    }

    namespace operators {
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
        
        class UniformMutation {
            +mutate(Chromosome) Chromosome
        }
        
        class SwapMutation {
            +mutate(Chromosome) Chromosome
        }
        
        class FlipMutation {
            +mutate(Chromosome) Chromosome
        }
        
        class InversionMutation {
            +mutate(Chromosome) Chromosome
        }
        
        class PixelMutation {
            +mutate(Chromosome) Chromosome
        }
        
        class NonUniformMutation {
            +mutate(Chromosome) Chromosome
        }
        
        class SelectionStrategy {
            <<Interface>>
            +select(List~Chromosome~, int) List~Chromosome~
        }
        
        class TournamentSelection {
            +select(List~Chromosome~, int) List~Chromosome~
        }
        
        class RankSelection {
            +select(List~Chromosome~, int) List~Chromosome~
        }
        
        class RouletteWheelSelection {
            +select(List~Chromosome~, int) List~Chromosome~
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
        
        class SteadyStateReplacement {
            +replace(List~Chromosome~, List~Chromosome~) List~Chromosome~
        }
        
        class ReplacementFunction {
            <<Interface>>
            +select(List~Chromosome~, int) List~Chromosome~
        }
        
        class CutoffFunction {
            +select(List~Chromosome~, int) List~Chromosome~
        }
        
        class MixingFunction {
            +select(List~Chromosome~, int) List~Chromosome~
        }
    }

    namespace core {
        class GeneticAlgorithmEngine {
            +run() void
            +addProgressListener(GAProgressListener) void
        }
        
        class GAConfig {
            +populationSize int
            +generations int
            +crossoverRate double
            +mutationRate double
            +elitismCount int
        }
        
        class GAProgressListener {
            <<Interface>>
            +onProgress(int, double) void
            +onComplete(List~Chromosome~) void
        }
        
        class Optimization {
            +MINIMIZE
            +MAXIMIZE
        }
    }

    %% Inheritance/Implementation Relationships
    IntegerChromosome ..|> Chromosome
    BinaryChromosome ..|> Chromosome
    FloatingPointChromosome ..|> Chromosome

    IntegerChromosomeFactory ..|> ChromosomeFactory
    BinaryChromosomeFactory ..|> ChromosomeFactory
    FloatingPointChromosomeFactory ..|> ChromosomeFactory

    SinglePointCrossover ..|> Crossover
    NPointCrossover ..|> Crossover
    OrderOneCrossover ..|> Crossover

    UniformMutation ..|> Mutation
    SwapMutation ..|> Mutation
    FlipMutation ..|> Mutation
    InversionMutation ..|> Mutation
    PixelMutation ..|> Mutation
    NonUniformMutation ..|> Mutation

    TournamentSelection ..|> SelectionStrategy
    RankSelection ..|> SelectionStrategy
    RouletteWheelSelection ..|> SelectionStrategy

    GenerationalReplacement ..|> Replacement
    ElitistReplacement ..|> Replacement
    SteadyStateReplacement ..|> Replacement

    CutoffFunction ..|> ReplacementFunction
    MixingFunction ..|> ReplacementFunction

    %% Core Dependencies
    GeneticAlgorithmEngine ..> GAConfig
    GeneticAlgorithmEngine ..> GAProgressListener
    GeneticAlgorithmEngine ..> SelectionStrategy
    GeneticAlgorithmEngine ..> Crossover
    GeneticAlgorithmEngine ..> Mutation
    GeneticAlgorithmEngine ..> Replacement
    GeneticAlgorithmEngine ..> FitnessFunction
    GeneticAlgorithmEngine ..> Chromosome
```

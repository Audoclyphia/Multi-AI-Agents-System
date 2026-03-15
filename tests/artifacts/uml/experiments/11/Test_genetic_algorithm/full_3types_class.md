<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
classDiagram
    direction TB
    
    namespace ga_core {
        class Chromosome {
            <<Interface>>
            +getFitness() Double
            +getGenes() List~Object~
            +setGenes(List~Object~) void
            +length() int
            +copy() Chromosome
        }
        class FitnessFunction {
            <<Interface>>
            +evaluate(Chromosome) Double
        }
        class InfeasibleCheck {
            <<Interface>>
            +isFeasible(Chromosome) boolean
        }
        class GAConfig {
            -populationSize: int
            -mutationRate: double
            -crossoverRate: double
            -elitismCount: int
            -maxGenerations: int
            -optimization: Optimization
        }
        class GeneticAlgorithmEngine {
            -config: GAConfig
            -progressListeners: List~GAProgressListener~
            +run() void
            +addProgressListener(GAProgressListener) void
        }
        class GAProgressListener {
            <<Interface>>
            +onGenerationComplete(int, List~Chromosome~) void
            +onAlgorithmComplete(List~Chromosome~) void
        }
        class Optimization {
            <<Enumeration>>
            MINIMIZE
            MAXIMIZE
        }
    }

    namespace chromosome_impl {
        class BinaryChromosome {
            -genes: List~Integer~
            -fitness: Double
            +getFitness() Double
            +getGenes() List~Integer~
            +setGenes(List~Integer~) void
            +length() int
            +copy() BinaryChromosome
        }
        class IntegerChromosome {
            -genes: List~Integer~
            -fitness: Double
            +getFitness() Double
            +getGenes() List~Integer~
            +setGenes(List~Integer~) void
            +length() int
            +copy() IntegerChromosome
        }
        class FloatingPointChromosome {
            -genes: List~Double~
            -fitness: Double
            +getFitness() Double
            +getGenes() List~Double~
            +setGenes(List~Double~) void
            +length() int
            +copy() FloatingPointChromosome
        }
        class ChromosomeFactory {
            <<Interface>>
            +createRandomChromosome() Chromosome
        }
        class BinaryChromosomeFactory {
            +createRandomChromosome() BinaryChromosome
        }
        class IntegerChromosomeFactory {
            +createRandomChromosome() IntegerChromosome
        }
        class FloatingPointChromosomeFactory {
            +createRandomChromosome() FloatingPointChromosome
        }
        class Range {
            -lower: double
            -upper: double
            +getLower() double
            +getUpper() double
        }
    }

    namespace operators {
        class SelectionStrategy {
            <<Interface>>
            +select(List~Chromosome~) List~Chromosome~
        }
        class TournamentSelection {
            -tournamentSize: int
            +select(List~Chromosome~) List~Chromosome~
        }
        class RankSelection {
            +select(List~Chromosome~) List~Chromosome~
        }
        class RouletteWheelSelection {
            +select(List~Chromosome~) List~Chromosome~
        }
        class Crossover {
            <<Interface>>
            +crossover(Chromosome, Chromosome) List~Chromosome~
        }
        class SinglePointCrossover {
            +crossover(Chromosome, Chromosome) List~Chromosome~
        }
        class NPointCrossover {
            -points: int
            +crossover(Chromosome, Chromosome) List~Chromosome~
        }
        class OrderOneCrossover {
            +crossover(Chromosome, Chromosome) List~Chromosome~
        }
        class PopulationCrossover {
            -crossoverOperator: Crossover
            +crossoverPopulation(List~Chromosome~) List~Chromosome~
        }
        class Mutation {
            <<Interface>>
            +mutate(Chromosome) Chromosome
        }
        class FlipMutation {
            -mutationProbability: double
            +mutate(Chromosome) Chromosome
        }
        class UniformMutation {
            -mutationProbability: double
            -localSearchRange: double
            +mutate(Chromosome) Chromosome
        }
        class SwapMutation {
            -mutationProbability: double
            +mutate(Chromosome) Chromosome
        }
        class InversionMutation {
            -mutationProbability: double
            +mutate(Chromosome) Chromosome
        }
        class NonUniformMutation {
            -mutationProbability: double
            +mutate(Chromosome) Chromosome
        }
        class PixelMutation {
            -mutationProbability: double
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
            -elitismCount: int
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
        class OperatorFactory {
            <<Interface>>
            +createSelection() SelectionStrategy
            +createCrossover() Crossover
            +createMutation() Mutation
            +createReplacement() Replacement
        }
        class DefaultOperatorFactory {
            +createSelection() SelectionStrategy
            +createCrossover() Crossover
            +createMutation() Mutation
            +createReplacement() Replacement
        }
    }

    namespace artistic_image {
        class ShapeInfeasibleCheck {
            +isFeasible(Chromosome) boolean
        }
        class ShapeMSE {
            +evaluate(Chromosome) Double
        }
        class ShapeFactory {
            +createRandomChromosome() Chromosome
        }
        class ShapeMutation {
            +mutate(Chromosome) Chromosome
        }
        class ArtisticApproximationUI {
            -engine: GeneticAlgorithmEngine
            +run() void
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
    NonUniformMutation ..|> Mutation
    PixelMutation ..|> Mutation
    
    GenerationalReplacement ..|> Replacement
    ElitistReplacement ..|> Replacement
    SteadyStateReplacement ..|> Replacement
    
    CutoffFunction ..|> ReplacementFunction
    MixingFunction ..|> ReplacementFunction
    
    DefaultOperatorFactory ..|> OperatorFactory
    
    ShapeInfeasibleCheck ..|> InfeasibleCheck
    ShapeMSE ..|> FitnessFunction
    ShapeFactory ..|> ChromosomeFactory
    ShapeMutation ..|> Mutation

    GeneticAlgorithmEngine --> GAConfig
    GeneticAlgorithmEngine --> SelectionStrategy
    GeneticAlgorithmEngine --> Crossover
    GeneticAlgorithmEngine --> Mutation
    GeneticAlgorithmEngine --> Replacement
    GeneticAlgorithmEngine --> FitnessFunction
    GeneticAlgorithmEngine --> InfeasibleCheck
    
    PopulationCrossover --> Crossover
    
    ArtisticApproximationUI --> GeneticAlgorithmEngine
    ArtisticApproximationUI --> ShapeMSE
    ArtisticApproximationUI --> ShapeInfeasibleCheck
    
    ChromosomeFactory --> Range
    
    GAConfig "1" *-- "1" Optimization
```

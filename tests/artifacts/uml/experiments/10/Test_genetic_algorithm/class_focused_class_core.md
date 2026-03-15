<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    %% Core GA Interfaces
    namespace chromosome {
        class Chromosome {
            <<Interface>>
            +getGenes()
            +setGenes()
            +getFitness()
            +copy()
            +length()
        }
        class FitnessFunction {
            <<Interface>>
        }
        class InfeasibleCheck {
            <<Interface>>
        }
    }

    namespace operators {
        class Crossover {
            <<Interface>>
        }
        class Mutation {
            <<Interface>>
        }
        class Replacement {
            <<Interface>>
        }
        class SelectionStrategy {
            <<Interface>>
        }
    }

    namespace replacement_functions {
        class ReplacementFunction {
            <<Interface>>
        }
    }

    namespace factory {
        class ChromosomeFactory {
            <<Interface>>
        }
        class OperatorFactory {
            <<Interface>>
        }
    }

    %% Chromosome Implementations
    namespace chromosome_impl {
        class IntegerChromosome {
            -genes: List~Integer~
            -fitness: Double
            +getGenes() List~Integer~
            +setGenes(List~Integer~)
            +getFitness() Double
            +copy() Chromosome
            +length() int
        }
        class BinaryChromosome {
            -genes: List~Integer~
            -fitness: Double
            +getGenes() List~Integer~
            +setGenes(List~Integer~)
            +getFitness() Double
            +copy() Chromosome
            +length() int
        }
        class FloatingPointChromosome {
            -genes: List~Double~
            -fitness: Double
            +getGenes() List~Double~
            +setGenes(List~Double~)
            +getFitness() Double
            +copy() Chromosome
            +length() int
        }
    }

    %% Operator Implementations
    namespace operators_impl {
        class SinglePointCrossover {
        }
        class NPointCrossover {
        }
        class OrderOneCrossover {
        }
        class FlipMutation {
        }
        class UniformMutation {
        }
        class SwapMutation {
        }
        class InversionMutation {
        }
        class NonUniformMutation {
        }
        class PixelMutation {
        }
        class TournamentSelection {
        }
        class RankSelection {
        }
        class RouletteWheelSelection {
        }
        class GenerationalReplacement {
        }
        class ElitistReplacement {
        }
        class SteadyStateReplacement {
        }
    }

    namespace replacement_functions_impl {
        class CutoffFunction {
        }
        class MixingFunction {
        }
    }

    %% Factory Implementations
    namespace factory_impl {
        class IntegerChromosomeFactory {
        }
        class BinaryChromosomeFactory {
        }
        class FloatingPointChromosomeFactory {
        }
    }

    %% Use Case Implementation
    namespace usecases {
        class ShapeInfeasibleCheck {
        }
    }

    %% Inheritance/Implementation Relationships
    Chromosome <|.. IntegerChromosome
    Chromosome <|.. BinaryChromosome
    Chromosome <|.. FloatingPointChromosome
    InfeasibleCheck <|.. ShapeInfeasibleCheck
    Crossover <|.. SinglePointCrossover
    Crossover <|.. NPointCrossover
    Crossover <|.. OrderOneCrossover
    Mutation <|.. FlipMutation
    Mutation <|.. UniformMutation
    Mutation <|.. SwapMutation
    Mutation <|.. InversionMutation
    Mutation <|.. NonUniformMutation
    Mutation <|.. PixelMutation
    SelectionStrategy <|.. TournamentSelection
    SelectionStrategy <|.. RankSelection
    SelectionStrategy <|.. RouletteWheelSelection
    Replacement <|.. GenerationalReplacement
    Replacement <|.. ElitistReplacement
    Replacement <|.. SteadyStateReplacement
    ReplacementFunction <|.. CutoffFunction
    ReplacementFunction <|.. MixingFunction
    ChromosomeFactory <|.. IntegerChromosomeFactory
    ChromosomeFactory <|.. BinaryChromosomeFactory
    ChromosomeFactory <|.. FloatingPointChromosomeFactory

    %% Invisible links to enforce row alignment
    IntegerChromosome ~~ BinaryChromosome
    BinaryChromosome ~~ FloatingPointChromosome
    
    SinglePointCrossover ~~ NPointCrossover
    NPointCrossover ~~ OrderOneCrossover
    
    FlipMutation ~~ UniformMutation
    UniformMutation ~~ SwapMutation
    SwapMutation ~~ InversionMutation
    InversionMutation ~~ NonUniformMutation
    NonUniformMutation ~~ PixelMutation
    
    TournamentSelection ~~ RankSelection
    RankSelection ~~ RouletteWheelSelection
    
    GenerationalReplacement ~~ ElitistReplacement
    ElitistReplacement ~~ SteadyStateReplacement
    
    CutoffFunction ~~ MixingFunction
    
    IntegerChromosomeFactory ~~ BinaryChromosomeFactory
    BinaryChromosomeFactory ~~ FloatingPointChromosomeFactory
```

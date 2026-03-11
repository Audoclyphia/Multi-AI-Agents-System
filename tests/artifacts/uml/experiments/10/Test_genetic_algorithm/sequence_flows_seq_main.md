<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "Client / UI"
        actor User
        participant ArtisticApproximationUI
    end
    box "Genetic Algorithm Core"
        participant GeneticAlgorithmEngine
        participant GAConfig
        participant SelectionStrategy
        participant PopulationCrossover
        participant Crossover
        participant Mutation
        participant Replacement
    end
    box "Chromosome & Factory"
        participant ChromosomeFactory
        participant Chromosome
        participant InfeasibleCheck
        participant FitnessFunction
    end

    %% Main Execution Flow - Initialization and Run
    User->>ArtisticApproximationUI: launch UI
    ArtisticApproximationUI->>ArtisticApproximationUI: main()
    note over ArtisticApproximationUI: Swing EDT

    ArtisticApproximationUI->>GAConfig: constructor(popSize#59; gens#59; etc.)
    GAConfig-->>ArtisticApproximationUI: config
    ArtisticApproximationUI->>GeneticAlgorithmEngine: constructor(config)
    GeneticAlgorithmEngine->>GAConfig: getChromosomeFactory()
    GAConfig-->>GeneticAlgorithmEngine: chromosomeFactory
    note over GeneticAlgorithmEngine: Create initial population
    loop for i in 0 to populationSize-1
        GeneticAlgorithmEngine->>ChromosomeFactory: createRandomChromosome(size#59; range#59; fitnessFunc)
        ChromosomeFactory-->>GeneticAlgorithmEngine: randomChromosome
        GeneticAlgorithmEngine->>GeneticAlgorithmEngine: population.add(chromosome)
    end
    GeneticAlgorithmEngine-->>ArtisticApproximationUI: engine

    %% Main GA Loop
    ArtisticApproximationUI->>GeneticAlgorithmEngine: run()
    note over GeneticAlgorithmEngine: for generation in 0 to numGenerations-1
    loop for each generation
        GeneticAlgorithmEngine->>SelectionStrategy: select(population#59; size#59; fitnessFunction)
        SelectionStrategy-->>GeneticAlgorithmEngine: selectedPopulation
        GeneticAlgorithmEngine->>PopulationCrossover: crossoverPopulation(selectedPopulation#59; crossover#59; rate)
        PopulationCrossover->>Crossover: crossover(parent1#59; parent2)
        Crossover-->>PopulationCrossover: offspring
        PopulationCrossover-->>GeneticAlgorithmEngine: offspringPopulation
        GeneticAlgorithmEngine->>Mutation: mutate(chromosome#59; mutationRate#59; range)
        Mutation-->>GeneticAlgorithmEngine: mutatedChromosome
        opt if infeasibleCheck != null
            GeneticAlgorithmEngine->>InfeasibleCheck: isInfeasible(mutatedChromosome#59; range)
            InfeasibleCheck-->>GeneticAlgorithmEngine: true/false
        end
        GeneticAlgorithmEngine->>Replacement: replace(population#59; offspringPopulation#59; parentCount)
        Replacement-->>GeneticAlgorithmEngine: newPopulation
        GeneticAlgorithmEngine->>GeneticAlgorithmEngine: getBestChromosome(population#59; optimization)
        GeneticAlgorithmEngine->>GAProgressListener: onGenerationComplete(gen#59; bestChromosome)
    end
    GeneticAlgorithmEngine->>GAProgressListener: onComplete(bestChromosome)
    GeneticAlgorithmEngine-->>ArtisticApproximationUI: bestChromosome
```

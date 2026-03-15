<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Core Engine"
        participant Engine as GeneticAlgorithmEngine
        participant Config as GAConfig
        participant Factory as ChromosomeFactory
    end
    box "Population"
        participant Population as Population
        participant BestChromosome as BestChromosome
    end
    box "Operators"
        participant Selection as SelectionStrategy
        participant CrossoverOp as Crossover
        participant PopulationCrossover as PopulationCrossover
        participant Mutation as Mutation
        participant Replacement as Replacement
        participant InfeasibleCheck as InfeasibleCheck
    end
    box "Listeners"
        participant Listener as GAProgressListener
    end

    Note over Engine,Config: Initialization
    Engine->>Config: getChromosomeFactory()
    Config-->>Engine: Factory
    Engine->>Config: getPopulationSize()
    Config-->>Engine: size
    loop For each individual
        Engine->>Config: getChromosomeSize()
        Config-->>Engine: size
        Engine->>Config: getRange()
        Config-->>Engine: Range
        Engine->>Config: getFitnessFunction()
        Config-->>Engine: FitnessFunction
        Engine->>+Factory: createRandomChromosome(size, range, indexRange, fitnessFunction)
        Factory-->>-Engine: Chromosome
        Engine->>Population: add(chromosome)
    end

    Note over Engine,Replacement: Main GA Loop
    loop For each generation
        Engine->>Config: getSelectionStrategy()
        Config-->>Engine: Selection
        Engine->>+Selection: select(population, size, fitnessFunction)
        Selection-->>-Engine: selectedPopulation

        Engine->>Config: getCrossover()
        Config-->>Engine: Crossover
        Engine->>+PopulationCrossover: crossoverPopulation(selectedPopulation, crossover, rate)
        PopulationCrossover->>CrossoverOp: crossover(parent1, parent2)
        CrossoverOp-->>PopulationCrossover: offspring
        PopulationCrossover-->>-Engine: offspringPopulation

        Engine->>Config: getMutation()
        Config-->>Engine: Mutation
        par Parallel mutation
            loop For each chromosome
                Engine->>+Mutation: mutate(chromosome, rate, range)
                Mutation-->>-Engine: mutatedChromosome
                opt If infeasible check exists
                    Engine->>Config: getInfeasibleCheck()
                    Config-->>Engine: InfeasibleCheck
                    Engine->>+InfeasibleCheck: isInfeasible(mutatedChromosome, range)
                    InfeasibleCheck-->>-Engine: boolean
                    alt If infeasible
                        Engine->>Population: keep original chromosome
                    else If feasible
                        Engine->>Population: keep mutated chromosome
                    end
                end
            end
        end

        Engine->>Config: getReplacement()
        Config-->>Engine: Replacement
        Engine->>+Replacement: replace(population, offspringPopulation, parentCount)
        Replacement-->>-Engine: newPopulation
        Engine->>Population: replaceWith(newPopulation)

        Engine->>Config: getOptimization()
        Config-->>Engine: Optimization
        Engine->>+Population: getBestChromosome(optimization)
        Population-->>-Engine: currentBest
        alt If currentBest is better
            Engine->>BestChromosome: update(currentBest)
        end

        Engine->>+Listener: onGenerationComplete(generation, bestChromosome)
        Listener-->>-Engine: (callback)
    end

    Note over Engine,Listener: Completion
    Engine->>+Listener: onComplete(bestChromosome)
    Listener-->>-Engine: (callback)
    Engine-->>BestChromosome: return bestChromosome
```

<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Genetic Algorithm Engine"
        participant Engine as GeneticAlgorithmEngine
        participant Selection as SelectionStrategy
        participant Crossover as PopulationCrossover
        participant Mutation as Mutation
        participant Replacement as Replacement
    end
    box "Supporting Components"
        participant Factory as ChromosomeFactory
        participant Check as InfeasibleCheck
        participant Listener as GAProgressListener
    end

    note over Engine: Initialization Phase
    Engine->>+Factory: createRandomChromosome(size#59; range#59; fitness)
    loop for each individual in population
        Factory-->>Engine: Chromosome
    end
    deactivate Factory

    note over Engine: Main Loop - For each generation
    loop for generation = 0 to numGenerations
        Engine->>+Selection: select(population#59; size#59; fitnessFunction)
        Selection-->>Engine: selectedPopulation
        deactivate Selection

        Engine->>+Crossover: crossoverPopulation(selected#59; crossover#59; rate)
        Crossover-->>Engine: offspringPopulation
        deactivate Crossover

        par Parallel Mutation
            loop for each chromosome in offspring
                Engine->>+Mutation: mutate(chromosome#59; rate#59; range)
                Mutation-->>Engine: mutatedChromosome
                deactivate Mutation
                opt if InfeasibleCheck configured
                    Engine->>+Check: isInfeasible(mutated#59; range)
                    Check-->>Engine: boolean
                    deactivate Check
                    alt if infeasible
                        note over Engine: reject mutation
                    end
                end
            end
        end

        Engine->>+Replacement: replace(population#59; offspring#59; parentCount)
        Replacement-->>Engine: newPopulation
        deactivate Replacement

        Engine->>Engine: getBestChromosome(newPopulation#59; optimization)
        Engine->>+Listener: onGenerationComplete(generation#59; best)
        deactivate Listener
    end

    note over Engine: Algorithm Complete
    Engine->>+Listener: onComplete(bestChromosome)
    deactivate Listener
```

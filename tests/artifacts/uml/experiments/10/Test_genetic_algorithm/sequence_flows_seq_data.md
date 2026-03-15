<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    title Genetic Algorithm Execution Flow

    participant Engine as GeneticAlgorithmEngine
    participant Selection as SelectionStrategy
    participant CrossoverOp as Crossover
    participant PopCrossover as PopulationCrossover
    participant MutationOp as Mutation
    participant ReplacementOp as Replacement
    participant InfeasibleCheck as InfeasibleCheck
    participant Listener as GAProgressListener

    loop For each generation
        Engine->>+Selection: select(population, size, fitnessFunction)
        Selection-->>-Engine: selectedPopulation

        Engine->>+PopCrossover: crossoverPopulation(selectedPopulation, crossover, rate)
        PopCrossover->>CrossoverOp: crossover(parent1, parent2)
        CrossoverOp-->>PopCrossover: offspring
        PopCrossover-->>-Engine: offspringPopulation

        par For each chromosome in offspringPopulation
            Engine->>+MutationOp: mutate(chromosome, rate, range)
            MutationOp-->>-Engine: mutatedChromosome

            opt If infeasible check exists
                Engine->>+InfeasibleCheck: isInfeasible(mutatedChromosome, range)
                InfeasibleCheck-->>-Engine: true#59;false
                alt If infeasible
                    Engine->>Engine: reject mutation
                else If feasible
                    Engine->>Engine: keep mutated chromosome
                end
            end
        end

        Engine->>+ReplacementOp: replace(population, offspringPopulation, parentCount)
        ReplacementOp-->>-Engine: newPopulation

        Engine->>Engine: getBestChromosome(newPopulation, optimization)
        Engine->>+Listener: onGenerationComplete(generation, bestChromosome)
        Listener-->>-Engine:
    end

    Engine->>+Listener: onComplete(finalBestChromosome)
    Listener-->>-Engine:
    Engine-->>Engine: return finalBestChromosome
```

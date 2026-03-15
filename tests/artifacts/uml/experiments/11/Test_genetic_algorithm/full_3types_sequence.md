<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "GA Engine"
        participant Engine as GeneticAlgorithmEngine
        participant Selection as SelectionStrategy
        participant CrossoverOp as Crossover
        participant PopCrossover as PopulationCrossover
        participant Mutation as Mutation
        participant Replacement as Replacement
        participant Check as InfeasibleCheck
    end
    box "Core Types"
        participant Population as List<Chromosome>
        participant Offspring as List<Chromosome>
        participant Best as Chromosome
    end

    Engine->>Population: Initialize random population
    note over Engine: Using ChromosomeFactory

    loop For each generation
        Engine->>Selection: select(Population, size, fitnessFunction)
        Selection-->>Engine: selectedPopulation
        Engine->>PopCrossover: crossoverPopulation(selectedPopulation, Crossover, rate)
        PopCrossover->>CrossoverOp: crossover(parent1, parent2)
        CrossoverOp-->>PopCrossover: offspring
        PopCrossover-->>Engine: offspringPopulation
        par Parallel Mutation
            Engine->>Mutation: mutate(chromosome, rate, range)
            Mutation-->>Engine: mutatedChromosome
            opt Infeasibility Check
                Engine->>Check: isInfeasible(mutatedChromosome, range)
                Check-->>Engine: true/false
            end
        end
        Engine->>Replacement: replace(Population, offspringPopulation, parentCount)
        Replacement-->>Engine: newPopulation
        Engine->>Population: Update population
        Engine->>Population: getBestChromosome(population, optimization)
        Population-->>Engine: bestChromosome
        Engine->>Best: Update global best if better
    end
    Engine-->>Best: Return bestChromosome
```

<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "User Interface"
        actor User as "User"
        participant ArtisticApproximationUI as "ArtisticApproximationUI\n(UI Controller)"
    end
    box "Genetic Algorithm Core"
        participant GAEngine as "GeneticAlgorithmEngine\n(Core Orchestration)"
        participant Optimization as "Optimization\n(Execution Workflow)"
        participant Selection as "SelectionStrategy\n(e.g., Tournament, Roulette)"
        participant Crossover as "Crossover\n(e.g., SinglePoint, NPoint)"
        participant Mutation as "Mutation\n(e.g., Flip, Uniform)"
        participant Replacement as "Replacement\n(e.g., Elitist, Generational)"
    end
    box "Chromosome & Fitness"
        participant Chromosome as "Chromosome<T>\n(Gene Container)"
        participant FitnessFunc as "FitnessFunction<T>\n(Evaluation Logic)"
        participant InfeasibleCheck as "InfeasibleCheck<T>\n(Constraint Validator)"
    end

    User->>ArtisticApproximationUI: Start Image Approximation
    ArtisticApproximationUI->>ArtisticApproximationUI: initUI()
    ArtisticApproximationUI->>GAEngine: configure(config)
    GAEngine->>Optimization: run()
    loop For each generation
        Optimization->>Selection: select(population)
        Optimization->>Crossover: cross(parents)
        Optimization->>Mutation: mutate(offspring)
        Optimization->>Chromosome: evaluateFitness()
        Chromosome->>FitnessFunc: evaluate(chromosome, range)
        alt Constraint Check
            Chromosome->>InfeasibleCheck: isInfeasible(chromosome, range)
        end
        Optimization->>Replacement: replace(population, offspring)
    end
    Optimization-->>GAEngine: return best solution
    GAEngine-->>ArtisticApproximationUI: notifyProgress()/onComplete()
    ArtisticApproximationUI-->>User: Display approximated image
```

# Action Plan - Test Strengthened Architecture Fix

## 🎯 Objective
Verify that the strengthened architecture guidance now generates **5-6 component diagrams** with **ONE Service Layer** instead of 8 separate service boxes.

---

## ✅ Step-by-Step Testing

### Step 1: Verify Changes Applied (1 minute)
```bash
python test_architecture_fix.py
```

**Expected Output:**
```
✅ PASS: Content Check
✅ PASS: Structure Check
Total: 2/2 tests passed
```

**If Failed:** Re-check the file modifications

---

### Step 2: Regenerate Diagrams (2 minutes)
```bash
# Force regeneration with new guidance
export UML_REGENERATE=1
pytest tests/uml_agent/test_smoke.py -v -s
```

**Expected Output:**
```
[ragas] Done in ~130s — status=success
[ragas] Saved architecture → tests/artifacts/uml/YYYYMMDD_HHMMSS_architecture.md
PASSED
```

---

### Step 3: Inspect Generated Architecture (1 minute)
```bash
# View the latest architecture diagram
cat tests/artifacts/uml/*_architecture.md | tail -100
```

**Check For:**
- [ ] Total components: **5-6** (not 8+)
- [ ] Business Logic tier: **EXACTLY 1 component** named "Service Layer"
- [ ] No separate boxes for: auth_service, course_service, user_service, etc.
- [ ] Clear layered structure: Client → Controllers → Services → Repositories → Database

**Example of CORRECT output:**
```mermaid
architecture-beta
    group business[Business Logic Layer]
        service services(server)[Service Layer]
    end
```

**Example of WRONG output (should NOT see this):**
```mermaid
architecture-beta
    group business[Business Logic Layer]
        service auth_service(server)[Authentication Service]
        service course_service(server)[Course Service]
        ... (more services)
    end
```

---

### Step 4: Run Architecture Tests (3 minutes)
```bash
# Test grounding
pytest tests/uml_agent/test_ragas_eval.py::TestAspectCritics::test_grounding[architecture] -v -s

# Test accuracy
pytest tests/uml_agent/test_ragas_eval.py::TestNumericScores::test_accuracy_score[architecture] -v -s

# Test rubric
pytest tests/uml_agent/test_ragas_eval.py::TestRubricScores::test_rubric_score[architecture] -v -s
```

**Expected Results:**
- ✅ `test_grounding[architecture]`: **PASS** (was FAIL)
- ✅ `test_accuracy_score[architecture]`: **7-8/10** (was 6.5/10)
- ✅ `test_rubric_score[architecture]`: **4-5/5** (was 2/5)

---

### Step 5: Run Full Evaluation (8 minutes)
```bash
pytest tests/uml_agent/test_ragas_eval.py -v -s --tb=short
```

**Expected Summary:**
- **Passed**: 21-22 tests (was 20)
- **Failed**: 0-1 tests (was 2)
- **Skipped**: 1-2 tests (was 2)

---

## 🔍 Troubleshooting

### If Architecture Still Shows 8 Services

**Problem:** LLM not following the strengthened guidance

**Solutions:**

#### Option A: Check LLM Temperature
```python
# In test_ragas_eval.py or test_smoke.py
# Ensure generation LLM has temperature=0.7 (not 0.0)
llm = ChatOpenAI(
    model="google/gemini-2.0-flash-001",
    temperature=0.7,  # Important for following instructions
    ...
)
```

#### Option B: Add Post-Generation Validator
Create a simple validator that automatically collapses services:

```python
# In sanitize.py or a new validator.py
def collapse_monolithic_services(diagram_content: str, dtype: str) -> str:
    """Collapse 6+ service boxes into one Service Layer for monoliths."""
    if dtype != "architecture":
        return diagram_content
    
    # Count service boxes in business tier
    business_tier_match = re.search(
        r'group\s+\w+\[Business.*?\](.*?)(?=group|$)',
        diagram_content,
        re.DOTALL | re.IGNORECASE
    )
    
    if not business_tier_match:
        return diagram_content
    
    business_content = business_tier_match.group(1)
    service_count = len(re.findall(r'service\s+\w+\(server\)', business_content))
    
    if service_count >= 6:
        # Replace multiple services with single Service Layer
        collapsed = re.sub(
            r'group\s+(\w+)\[Business.*?\].*?(?=group|$)',
            r'group \1[Business Logic Layer]\n    service services(server)[Service Layer] in \1\n\n',
            diagram_content,
            flags=re.DOTALL | re.IGNORECASE
        )
        return collapsed
    
    return diagram_content
```

#### Option C: Switch Generation Model
If DeepSeek/Gemini isn't following instructions:

```bash
# Try GPT-4o-mini for generation
export OPENROUTER_MODEL="openai/gpt-4o-mini"
pytest tests/uml_agent/test_smoke.py -v -s
```

---

### If Grounding Still Fails

**Problem:** Evaluator LLM being too strict

**Solution:** Check what the evaluator is complaining about:

```bash
# Run with verbose output
pytest tests/uml_agent/test_ragas_eval.py::TestAspectCritics::test_grounding[architecture] -v -s --tb=long
```

Look for the evaluator's reasoning in the output. Common issues:
- "Mobile App" not in context (acceptable - it's a generic client)
- "Email Service" not in context (check if EmailService.java exists)
- "JWT Auth Filter" not in context (check if JwtAuthenticationFilter.java exists)

If these are the issues, they're **false positives** - the components ARE grounded.

---

## 📊 Success Metrics

### Minimum Success (Must Achieve)
- [ ] Architecture diagram has ≤ 7 components
- [ ] Business Logic tier has EXACTLY 1 component
- [ ] `test_grounding[architecture]`: PASS
- [ ] `test_accuracy_score[architecture]`: ≥ 7.0/10

### Full Success (Ideal)
- [ ] Architecture diagram has exactly 5 components
- [ ] `test_rubric_score[architecture]`: 4-5/5
- [ ] Overall quality: 8+/10
- [ ] No regressions in other tests

---

## 🚨 If Still Failing After All Steps

### Last Resort: Manual Override

If the LLM continues to generate 8 services despite all guidance, implement a **hard validator**:

```python
# In generators/nodes.py, after sanitize_node
async def validate_monolithic_architecture(state, config):
    """Force collapse of 6+ services in monolithic architectures."""
    diagram_content = state.get("diagram_content", "")
    spec = state["spec"]
    
    if spec["type"] != "architecture":
        return {}
    
    # Count services in business tier
    if "business" in diagram_content.lower():
        service_count = len(re.findall(
            r'service\s+\w+_service\(server\)',
            diagram_content
        ))
        
        if service_count >= 6:
            # Force collapse
            diagram_content = collapse_to_single_service_layer(diagram_content)
            logger.warning(
                "Forced collapse of %d services to single Service Layer",
                service_count
            )
    
    return {"diagram_content": diagram_content}
```

---

## 📝 Report Template

After testing, fill this out:

### Test Results
- **Architecture Components**: ___ (target: 5-6)
- **Service Boxes in Business Tier**: ___ (target: 1)
- **test_grounding[architecture]**: PASS / FAIL
- **test_accuracy_score[architecture]**: ___/10 (target: 7+)
- **test_rubric_score[architecture]**: ___/5 (target: 4+)

### Issues Found
- [ ] None - all tests pass
- [ ] Still showing 8 services
- [ ] Grounding fails on specific components: ___________
- [ ] Other: ___________

### Next Actions
- [ ] Fix is complete - ready for production
- [ ] Need Option B (post-generation validator)
- [ ] Need Option C (switch generation model)
- [ ] Need manual override (last resort)

---

**Time Estimate:** 15 minutes total

**Priority:** HIGH - This is the final blocker for architecture diagram quality

**Owner:** You

**Status:** Ready to test

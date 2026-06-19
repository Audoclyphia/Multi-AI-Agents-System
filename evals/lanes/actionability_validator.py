"""
Dynamic actionability validation for documentation.

This module provides LLM-based evaluation of whether documentation is actionable
- i.e., whether a developer can actually use it to accomplish specific tasks.

Design Principles:
- No hardcoded tasks or actions
- Dynamic task inference based on doc type and content
- LLM-based evaluation for nuanced assessment
- Graceful degradation on evaluation failures
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from .doc_classifier import DocType


class ActionabilityLevel(Enum):
    """Levels of actionability."""
    HIGHLY_ACTIONABLE = "highly_actionable"
    ACTIONABLE = "actionable"
    SOMEWHAT_ACTIONABLE = "somewhat_actionable"
    NOT_ACTIONABLE = "not_actionable"
    UNKNOWN = "unknown"


@dataclass
class TaskInference:
    """Inferred tasks from documentation."""
    task_description: str
    task_type: str  # "installation", "usage", "configuration", "troubleshooting", etc.
    confidence: float  # 0.0 to 1.0
    evidence: List[str]  # Text segments that support this task


@dataclass
class ActionabilityResult:
    """Result of actionability evaluation."""
    overall_level: ActionabilityLevel
    overall_score: float  # 0.0 to 1.0
    inferred_tasks: List[TaskInference]
    task_actionability: Dict[str, float]  # task -> actionability score
    issues: List[str]
    suggestions: List[str]


class TaskInferrer:
    """Infers actionable tasks from documentation content."""
    
    # Task type patterns (heuristic-based)
    TASK_PATTERNS = {
        "installation": [
            r'install', r'setup', r'get started', r'quick start',
            r'pip install', r'npm install', r'cargo add', r'go get'
        ],
        "usage": [
            r'usage', r'how to use', r'example', r'demo',
            r'getting started', r'tutorial', r'guide'
        ],
        "configuration": [
            r'config', r'settings', r'environment', r'options',
            r'parameters', r'flags', r'arguments'
        ],
        "troubleshooting": [
            r'troubleshoot', r'error', r'issue', r'problem',
            r'fix', r'solution', r'common issues', r'faq'
        ],
        "api_reference": [
            r'api', r'endpoint', r'method', r'request',
            r'response', r'parameter', r'authentication'
        ],
        "architecture": [
            r'architecture', r'design', r'component', r'module',
            r'service', r'structure', r'overview'
        ],
    }
    
    @classmethod
    def infer_tasks(cls, content: str, doc_type: DocType) -> List[TaskInference]:
        """Infer actionable tasks from documentation content."""
        content_lower = content.lower()
        tasks = []
        
        # Score each task type based on pattern matches
        for task_type, patterns in cls.TASK_PATTERNS.items():
            matches = []
            for pattern in patterns:
                if re.search(pattern, content_lower, re.IGNORECASE):
                    # Find context around the match
                    for match in re.finditer(pattern, content_lower, re.IGNORECASE):
                        start = max(0, match.start() - 50)
                        end = min(len(content), match.end() + 50)
                        evidence = content[start:end].strip()
                        if evidence and evidence not in matches:
                            matches.append(evidence)
            
            if matches:
                confidence = min(1.0, len(matches) * 0.3)
                task_description = cls._generate_task_description(task_type, matches)
                tasks.append(TaskInference(
                    task_description=task_description,
                    task_type=task_type,
                    confidence=confidence,
                    evidence=matches[:3]  # Keep top 3 evidence pieces
                ))
        
        # Sort by confidence
        tasks.sort(key=lambda t: t.confidence, reverse=True)
        
        # Return top 5 tasks
        return tasks[:5]
    
    @classmethod
    def _generate_task_description(cls, task_type: str, evidence: List[str]) -> str:
        """Generate a natural language description of the task."""
        if not evidence:
            return f"Perform {task_type} tasks"
        
        # Use the first evidence piece as context
        context = evidence[0][:100] if evidence else ""
        return f"Perform {task_type} tasks (e.g., {context})"


class ActionabilityEvaluator:
    """Evaluates actionability using LLM-based assessment."""
    
    @classmethod
    def build_prompt(
        cls,
        content: str,
        doc_type: DocType,
        inferred_tasks: List[TaskInference],
        max_content_chars: int = 3000
    ) -> str:
        """Build LLM prompt for actionability evaluation."""
        tasks_text = "\n".join(
            f"- {task.task_description} (confidence: {task.confidence:.2f})"
            for task in inferred_tasks
        )
        
        return f"""You are evaluating the actionability of a {doc_type.value.replace('_', ' ')} document.

DOCUMENT CONTENT (first {max_content_chars} chars):
{content[:max_content_chars]}

INFERRED TASKS:
{tasks_text if tasks_text else "No specific tasks inferred"}

INSTRUCTIONS:
Evaluate whether this documentation is ACTIONABLE - i.e., whether a developer can actually use it to accomplish the inferred tasks.

For each inferred task, assess:
1. Clarity: Are the steps clear and unambiguous?
2. Completeness: Is all necessary information provided?
3. Executability: Can the steps actually be followed?
4. Accuracy: Does the information seem correct?

Rate the overall actionability on a scale of 0.0 to 1.0:
- 0.9-1.0: Highly actionable - clear, complete, executable steps
- 0.7-0.9: Actionable - mostly clear and executable with minor gaps
- 0.4-0.7: Somewhat actionable - has useful information but significant gaps
- 0.0-0.4: Not actionable - missing critical information or unclear

IMPORTANT: Return ONLY valid JSON with no extra text, markdown fences, or explanations.
The JSON must have these keys:
- overall_score: float (0.0 to 1.0)
- task_scores: object mapping task descriptions to their actionability scores (0.0 to 1.0)
- issues: array of strings describing what makes it less actionable
- suggestions: array of strings with specific improvements

Example format:
{{
  "overall_score": 0.8,
  "task_scores": {{
    "Perform installation tasks": 0.9,
    "Perform usage tasks": 0.7
  }},
  "issues": ["Missing prerequisite information"],
  "suggestions": ["Add system requirements section"]
}}

Your JSON response:
"""
    
    @classmethod
    async def evaluate(
        cls,
        llm: Any,
        content: str,
        doc_type: DocType,
        inferred_tasks: List[TaskInference],
        logger: Any,
        context: Any
    ) -> ActionabilityResult:
        """Evaluate actionability using LLM."""
        from langchain_core.messages import HumanMessage
        
        prompt = cls.build_prompt(content, doc_type, inferred_tasks)
        
        try:
            logger.debug("Invoking LLM for actionability evaluation", context=context)
            response = await llm.ainvoke([HumanMessage(content=prompt)])
            text = getattr(response, "content", "") or ""
            
            # Strip markdown fences
            text = re.sub(r"```(?:json)?\n?", "", text)
            text = re.sub(r"```", "", text)
            text = text.strip()
            
            if not text:
                raise ValueError("LLM returned empty response")
            
            logger.debug(f"Parsing actionability JSON response", context=context)
            parsed = json.loads(text)
            
            # Validate structure
            if not isinstance(parsed, dict):
                raise ValueError(f"LLM returned non-dict JSON: {type(parsed).__name__}")
            
            overall_score = float(parsed.get("overall_score", 0.5))
            task_scores = parsed.get("task_scores", {})
            issues = parsed.get("issues", [])
            suggestions = parsed.get("suggestions", [])
            
            # Clamp overall score
            overall_score = max(0.0, min(1.0, overall_score))
            
            # Determine actionability level
            if overall_score >= 0.9:
                level = ActionabilityLevel.HIGHLY_ACTIONABLE
            elif overall_score >= 0.7:
                level = ActionabilityLevel.ACTIONABLE
            elif overall_score >= 0.4:
                level = ActionabilityLevel.SOMEWHAT_ACTIONABLE
            else:
                level = ActionabilityLevel.NOT_ACTIONABLE
            
            return ActionabilityResult(
                overall_level=level,
                overall_score=overall_score,
                inferred_tasks=inferred_tasks,
                task_actionability=task_scores,
                issues=issues,
                suggestions=suggestions
            )
            
        except json.JSONDecodeError as exc:
            logger.error(f"Failed to parse actionability JSON: {exc}", context=context)
            # Return neutral result on failure
            return ActionabilityResult(
                overall_level=ActionabilityLevel.UNKNOWN,
                overall_score=0.5,
                inferred_tasks=inferred_tasks,
                task_actionability={},
                issues=[f"Failed to evaluate actionability: {exc}"],
                suggestions=[]
            )
        except Exception as exc:
            logger.error(f"Actionability evaluation failed: {exc}", context=context)
            return ActionabilityResult(
                overall_level=ActionabilityLevel.UNKNOWN,
                overall_score=0.5,
                inferred_tasks=inferred_tasks,
                task_actionability={},
                issues=[f"Evaluation error: {exc}"],
                suggestions=[]
            )


class DynamicActionabilityValidator:
    """Main validator that coordinates task inference and actionability evaluation."""
    
    def __init__(self):
        self.task_inferrer = TaskInferrer()
        self.evaluator = ActionabilityEvaluator()
    
    async def validate_document(
        self,
        content: str,
        doc_type: DocType,
        llm: Optional[Any] = None,
        logger: Optional[Any] = None,
        context: Optional[Any] = None
    ) -> Dict[str, Any]:
        """
        Validate document actionability dynamically.
        
        Returns:
            Dict with validation results including:
            - task_count: Number of inferred tasks
            - overall_actionability_score: Overall actionability score (0.0 to 1.0)
            - actionability_level: Qualitative actionability level
            - task_actionability: Individual task scores
            - issues: Issues that reduce actionability
            - suggestions: Suggestions for improvement
            - llm_evaluation_used: Whether LLM evaluation was used
        """
        # Infer tasks from content
        inferred_tasks = self.task_inferrer.infer_tasks(content, doc_type)
        
        if not inferred_tasks:
            return {
                "task_count": 0,
                "overall_actionability_score": 0.5,
                "actionability_level": "unknown",
                "task_actionability": {},
                "issues": ["No actionable tasks could be inferred from the document"],
                "suggestions": ["Add clear sections for installation, usage, or configuration"],
                "llm_evaluation_used": False
            }
        
        # If LLM is available, do full evaluation
        if llm and logger and context:
            result = await self.evaluator.evaluate(
                llm, content, doc_type, inferred_tasks, logger, context
            )
            return {
                "task_count": len(inferred_tasks),
                "overall_actionability_score": round(result.overall_score, 4),
                "actionability_level": result.overall_level.value,
                "task_actionability": result.task_actionability,
                "inferred_tasks": [
                    {
                        "task_description": task.task_description,
                        "task_type": task.task_type,
                        "confidence": round(task.confidence, 4)
                    }
                    for task in inferred_tasks
                ],
                "issues": result.issues,
                "suggestions": result.suggestions,
                "llm_evaluation_used": True
            }
        
        # Fallback: heuristic evaluation without LLM
        # Use task confidence as a proxy for actionability
        avg_confidence = sum(t.confidence for t in inferred_tasks) / len(inferred_tasks)
        
        return {
            "task_count": len(inferred_tasks),
            "overall_actionability_score": round(avg_confidence, 4),
            "actionability_level": "somewhat_actionable" if avg_confidence > 0.5 else "not_actionable",
            "task_actionability": {
                task.task_description: round(task.confidence, 4)
                for task in inferred_tasks
            },
            "inferred_tasks": [
                {
                    "task_description": task.task_description,
                    "task_type": task.task_type,
                    "confidence": round(task.confidence, 4)
                }
                for task in inferred_tasks
            ],
            "issues": ["LLM evaluation not available, using heuristic assessment"],
            "suggestions": ["Enable LLM evaluation for more accurate actionability assessment"],
            "llm_evaluation_used": False
        }


async def validate_actionability_dynamic(
    content: str,
    doc_type: DocType,
    llm: Optional[Any] = None,
    logger: Optional[Any] = None,
    context: Optional[Any] = None
) -> Dict[str, Any]:
    """
    Convenience function to validate document actionability dynamically.
    
    This is the main entry point for dynamic actionability validation.
    """
    validator = DynamicActionabilityValidator()
    return await validator.validate_document(content, doc_type, llm, logger, context)

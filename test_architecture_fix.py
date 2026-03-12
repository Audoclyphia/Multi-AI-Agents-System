"""Quick test to verify architecture diagram fix for monolithic Spring Boot apps."""

import asyncio
import os
import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv()

from app.agents.DocSynthesizer.UMLDiagramAgent.generators.architecture import GENERATION_GUIDANCE


def test_guidance_content():
    """Verify the updated guidance contains monolithic detection instructions."""
    print("=" * 70)
    print("Testing Architecture Generation Guidance")
    print("=" * 70)
    
    # Check for key phrases that should be present
    required_phrases = [
        "Detect Monolithic vs Microservices",
        "Monolithic Application Indicators",
        "Spring Boot",
        "controller/",
        "service/",
        "repository/",
        "logical layers",
        "For MONOLITHIC Applications",
        "DO NOT create separate service boxes",
    ]
    
    missing = []
    for phrase in required_phrases:
        if phrase not in GENERATION_GUIDANCE:
            missing.append(phrase)
    
    if missing:
        print("\n❌ FAILED: Missing required phrases:")
        for phrase in missing:
            print(f"   - {phrase}")
        return False
    
    print("\n✅ PASSED: All required monolithic detection phrases present")
    
    # Show a snippet of the new guidance
    print("\n" + "-" * 70)
    print("First 500 chars of updated guidance:")
    print("-" * 70)
    print(GENERATION_GUIDANCE[:500])
    print("...")
    
    return True


def test_guidance_structure():
    """Verify the guidance has proper structure."""
    print("\n" + "=" * 70)
    print("Testing Guidance Structure")
    print("=" * 70)
    
    # Check section order
    sections = [
        "## Generation Guidance",
        "### CRITICAL: Detect Monolithic vs Microservices",
        "### For MONOLITHIC Applications",
        "### For MICROSERVICES Architectures",
    ]
    
    last_pos = -1
    for section in sections:
        pos = GENERATION_GUIDANCE.find(section)
        if pos == -1:
            print(f"\n❌ FAILED: Missing section: {section}")
            return False
        if pos <= last_pos:
            print(f"\n❌ FAILED: Section out of order: {section}")
            return False
        last_pos = pos
        print(f"✅ Found section at position {pos}: {section}")
    
    print("\n✅ PASSED: All sections present in correct order")
    return True


def main():
    """Run all tests."""
    print("\n" + "=" * 70)
    print("ARCHITECTURE DIAGRAM FIX VERIFICATION")
    print("=" * 70)
    
    results = []
    
    # Test 1: Content check
    results.append(("Content Check", test_guidance_content()))
    
    # Test 2: Structure check
    results.append(("Structure Check", test_guidance_structure()))
    
    # Summary
    print("\n" + "=" * 70)
    print("TEST SUMMARY")
    print("=" * 70)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status}: {name}")
    
    print(f"\nTotal: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n🎉 All tests passed! The architecture fix is properly applied.")
        print("\nNext steps:")
        print("1. Run the full RAGAS evaluation test:")
        print("   pytest tests/uml_agent/test_ragas_eval.py -v -s --tb=short")
        print("\n2. Expected improvements:")
        print("   - test_grounding[architecture]: Should now PASS")
        print("   - test_accuracy_score[architecture]: Should score 7+/10 (was 2.5/10)")
        return 0
    else:
        print("\n❌ Some tests failed. Please review the changes.")
        return 1


if __name__ == "__main__":
    sys.exit(main())

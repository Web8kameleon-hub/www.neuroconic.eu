#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
THINKING PIPELINE - 11 Hapa Mendimi Real
Scanner -> Intent -> Planner -> Memory -> Knowledge -> Reasoning -> Validator -> Response -> Learning
"""

import time
import hashlib
import json
from typing import Dict, List, Any, Optional
from dataclasses import dataclass


@dataclass
class ThinkingStep:
    """Nje hap mendimi"""
    name: str
    input_data: Any
    output_data: Any
    confidence: float
    timestamp: float
    duration: float


class ThinkingPipeline:
    """
    11 Hapa Mendimi Real:
    1. Scanner - scans input
    2. Intent - detects user intent
    3. Planner - plans response strategy
    4. Memory - recalls relevant memory
    5. Knowledge - searches knowledge base
    6. Reasoning - applies logic
    7. Validator - validates facts
    8. Response - generates response
    9. Learning - learns from interaction
    """

    def __init__(self, memory=None):
        self.memory = memory
        self.steps: List[ThinkingStep] = []
        self.total_thoughts = 0

    def think(self, user_input: str) -> Dict[str, Any]:
        """Executes full thinking pipeline"""
        start_time = time.time()
        self.steps = []
        
        # Step 1: Scanner
        scanned = self._step_scanner(user_input)
        
        # Step 2: Intent Detection
        intent = self._step_intent(scanned)
        
        # Step 3: Planner
        plan = self._step_planner(intent)
        
        # Step 4: Memory Recall
        memory_data = self._step_memory(intent)
        
        # Step 5: Knowledge Search
        knowledge = self._step_knowledge(intent)
        
        # Step 6: Reasoning
        reasoning = self._step_reasoning(intent, memory_data, knowledge, plan)
        
        # Step 7: Validation
        validated = self._step_validator(reasoning)
        
        # Step 8: Response Generation
        response = self._step_response(validated)
        
        # Step 9: Learning
        self._step_learning(user_input, response)
        
        self.total_thoughts += 1
        
        return {
            "input": user_input,
            "output": response["text"],
            "steps": [
                {
                    "name": s.name,
                    "confidence": s.confidence,
                    "duration": s.duration
                }
                for s in self.steps
            ],
            "confidence": sum(s.confidence for s in self.steps) / len(self.steps),
            "total_time": time.time() - start_time,
            "timestamp": time.time(),
            "hash": hashlib.sha256(f"{user_input}{response['text']}".encode()).hexdigest()[:8],
        }

    def _step_scanner(self, input_data: str) -> Dict:
        """Step 1: Scanner - analyzes input structure"""
        start = time.time()
        
        result = {
            "text": input_data,
            "length": len(input_data),
            "words": len(input_data.split()),
            "is_question": "?" in input_data,
            "language": "sq" if any(c in input_data for c in ["ë", "ç"]) else "en",
        }
        
        self.steps.append(ThinkingStep(
            name="Scanner",
            input_data=input_data,
            output_data=result,
            confidence=1.0 if self.memory is not None else 0.0,
            timestamp=time.time(),
            duration=time.time() - start
        ))
        
        return result

    def _step_intent(self, scanned: Dict) -> Dict:
        """Step 2: Intent Detection"""
        start = time.time()
        
        text = scanned["text"].lower()
        
        # Simple intent detection
        if "check" in text or "verify" in text or "kontrollo" in text:
            intent_type = "verification"
        elif "propose" in text or "propoz" in text:
            intent_type = "proposal"
        elif "what" in text or "who" in text or "cfare" in text or "kush" in text:
            intent_type = "question"
        elif "create" in text or "krijo" in text:
            intent_type = "creation"
        else:
            intent_type = "general"
        
        result = {
            "type": intent_type,
            "is_question": scanned["is_question"],
            "language": scanned["language"],
            "keywords": [w.strip("?!.,;:") for w in text.split() if len(w.strip("?!.,;:")) >= 4][:8],
            "confidence": 0.85,
        }
        
        self.steps.append(ThinkingStep(
            name="Intent",
            input_data=scanned,
            output_data=result,
            confidence=0.85,
            timestamp=time.time(),
            duration=time.time() - start
        ))
        
        return result

    def _step_planner(self, intent: Dict) -> Dict:
        """Step 3: Planner - creates response strategy"""
        start = time.time()
        
        if intent["type"] == "verification":
            strategy = ["scan_sources", "verify_facts", "return_verdict"]
        elif intent["type"] == "question":
            strategy = ["recall_memory", "search_knowledge", "synthesize"]
        elif intent["type"] == "proposal":
            strategy = ["analyze_context", "generate_options", "rank"]
        else:
            strategy = ["understand", "respond"]
        
        result = {
            "strategy": strategy,
            "steps_count": len(strategy),
        }
        
        self.steps.append(ThinkingStep(
            name="Planner",
            input_data=intent,
            output_data=result,
            confidence=0.90,
            timestamp=time.time(),
            duration=time.time() - start
        ))
        
        return result

    def _step_memory(self, intent: Dict) -> Dict:
        """Step 4: Memory Recall"""
        start = time.time()
        
        # Try to recall from memory if available
        memories: List[Dict] = []
        search = getattr(self.memory, "search", None)
        if callable(search):
            seen = set()
            for kw in intent.get("keywords", []):
                for hit in search(kw) or []:
                    ident = (hit.get("type"), hit.get("key"), hit.get("timestamp"))
                    if ident not in seen:
                        seen.add(ident)
                        memories.append(hit)

        result = {
            "memories_found": len(memories),
            "relevant": memories[:3],
        }

        self.steps.append(ThinkingStep(
            name="Memory",
            input_data=intent,
            output_data=result,
            # Confidence reflects evidence actually recalled, never a constant.
            confidence=min(1.0, len(memories) / 3) if memories else 0.0,
            timestamp=time.time(),
            duration=time.time() - start
        ))
        
        return result

    def _step_knowledge(self, intent: Dict) -> Dict:
        """Step 5: Knowledge Search"""
        start = time.time()
        
        # No external knowledge source is wired into this pipeline.
        # Report that honestly instead of inventing a confidence score.
        sources: List[Dict] = []
        facts: List[str] = []
        result = {
            "sources": sources,
            "facts": facts,
            "confidence": min(1.0, len(sources) / 3) if sources else 0.0,
        }

        self.steps.append(ThinkingStep(
            name="Knowledge",
            input_data=intent,
            output_data=result,
            confidence=result["confidence"],
            timestamp=time.time(),
            duration=time.time() - start
        ))
        
        return result

    def _step_reasoning(self, intent: Dict, memory: Dict, knowledge: Dict,
                        plan: Optional[Dict] = None) -> Dict:
        """Step 6: Reasoning - applies logic"""
        start = time.time()
        
        # Combine memory and knowledge
        memory_score = min(1.0, memory.get("memories_found", 0) / 3)
        knowledge_score = knowledge.get("confidence", 0.0)
        evidence_count = memory.get("memories_found", 0) + len(knowledge.get("sources", []))
        combined_confidence = memory_score * 0.3 + knowledge_score * 0.7

        result = {
            "conclusion": f"Based on intent type '{intent['type']}'",
            "strategy": (plan or {}).get("strategy", []),
            "confidence": min(0.95, combined_confidence),
            "evidence_count": evidence_count,
            "reasoning_steps": 3,
        }
        
        self.steps.append(ThinkingStep(
            name="Reasoning",
            input_data={"intent": intent, "memory": memory, "knowledge": knowledge},
            output_data=result,
            confidence=result["confidence"],
            timestamp=time.time(),
            duration=time.time() - start
        ))
        
        return result

    def _step_validator(self, reasoning: Dict) -> Dict:
        """Step 7: Validator - validates output"""
        start = time.time()
        
        # Validate reasoning
        # Valid only with real evidence behind it AND sufficient confidence.
        has_evidence = reasoning.get("evidence_count", 0) > 0
        is_valid = has_evidence and reasoning["confidence"] > 0.5

        result = {
            "is_valid": is_valid,
            "has_evidence": has_evidence,
            "evidence_count": reasoning.get("evidence_count", 0),
            "validation_score": reasoning["confidence"],
            "verified": is_valid,
        }

        self.steps.append(ThinkingStep(
            name="Validator",
            input_data=reasoning,
            output_data=result,
            confidence=reasoning["confidence"],
            timestamp=time.time(),
            duration=time.time() - start
        ))
        
        return result

    def _step_response(self, validated: Dict) -> Dict:
        """Step 8: Response Generation"""
        start = time.time()
        
        if validated["is_valid"]:
            n = validated.get("evidence_count", 0)
            text = f"Kerkimi perfundoi. U gjeten {n} elemente evidence te verifikueshme."
        elif not validated.get("has_evidence"):
            text = "Nuk u gjet asnje burim apo kujtese per kete pyetje."
        else:
            text = "Nuk u gjet informacion i verifikuar."
        
        result = {
            "text": text,
            "format": "text",
            "confidence": validated["validation_score"],
        }
        
        self.steps.append(ThinkingStep(
            name="Response",
            input_data=validated,
            output_data=result,
            confidence=validated["validation_score"],
            timestamp=time.time(),
            duration=time.time() - start
        ))
        
        return result

    def _step_learning(self, user_input: str, response: Dict):
        """Step 9: Learning - learns from interaction"""
        start = time.time()
        
        # Store interaction in memory
        if self.memory:
            self.memory.store(
                f"interaction_{int(time.time())}",
                {
                    "input": user_input,
                    "output": response["text"],
                    "timestamp": time.time(),
                },
                "film"
            )
        
        result = {
            "learned": self.memory is not None,
            "stored": self.memory is not None,
        }
        
        self.steps.append(ThinkingStep(
            name="Learning",
            input_data={"input": user_input, "response": response},
            output_data=result,
            confidence=1.0 if self.memory is not None else 0.0,
            timestamp=time.time(),
            duration=time.time() - start
        ))

    def get_stats(self) -> Dict:
        """Statistics"""
        return {
            "total_thoughts": self.total_thoughts,
            "total_steps": len(self.steps),
            "avg_confidence": sum(s.confidence for s in self.steps) / len(self.steps) if self.steps else 0,
        }


if __name__ == "__main__":
    # Test
    pipeline = ThinkingPipeline()
    result = pipeline.think("check your self")
    print(json.dumps(result, indent=2))

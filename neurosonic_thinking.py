#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
THINKING PIPELINE - 9 Hapa Mendimi Real
Scanner -> Intent -> Planner -> Memory -> Knowledge ->
Reasoning -> Validator -> Response -> Learning
"""

import hashlib
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class ThinkingStep:
    """Nje hap mendimi"""

    name: str
    input_data: Any
    output_data: Any
    confidence: float
    timestamp: float
    duration: float


class OllamaKnowledgeSource:
    """Queries a real OllamaBridge instance for factual knowledge."""

    provider = "ollama"

    def __init__(self, bridge: Any, system_prompt: Optional[str] = None):
        self.bridge = bridge
        self.system_prompt = system_prompt or (
            "Answer concisely and factually. If you are not certain, say so."
        )

    def search(self, query: str, language: str = "en") -> Dict[str, Any]:
        if not query.strip():
            return {"sources": [], "facts": [], "error": None}
        if hasattr(self.bridge, "is_available") and not self.bridge.is_available():
            return {
                "sources": [],
                "facts": [],
                "error": "ollama_unavailable",
            }
        res = self.bridge.generate(
            prompt=query,
            system=self.system_prompt,
            temperature=0.0,
        )
        if getattr(res, "error", None) or not getattr(res, "text", "").strip():
            return {
                "sources": [],
                "facts": [],
                "error": getattr(res, "error", None) or "empty_response",
            }
        text = res.text.strip()
        return {
            "sources": [
                {
                    "provider": self.provider,
                    "model": getattr(res, "model", "unknown"),
                    "elapsed_ms": getattr(res, "elapsed_ms", 0.0),
                    "snippet": text[:400],
                }
            ],
            "facts": [text],
            "error": None,
        }


class WikipediaWebKnowledgeSource:
    """Real stdlib HTTP search via the MediaWiki search API (zero extra deps)."""

    provider = "wikipedia"
    _TAG_RE = re.compile(r"<[^>]+>")

    def __init__(
        self,
        timeout: float = 5.0,
        limit: int = 3,
        api_url_template: str = "https://{lang}.wikipedia.org/w/api.php",
    ):
        self.timeout = timeout
        self.limit = max(1, min(limit, 5))
        self.api_url_template = api_url_template

    def search(self, query: str, language: str = "en") -> Dict[str, Any]:
        clean_query = query.strip()
        if not clean_query:
            return {"sources": [], "facts": [], "error": None}

        lang = language if language in {"sq", "en"} else "en"
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "list": "search",
                "srsearch": clean_query,
                "srlimit": str(self.limit),
                "format": "json",
                "utf8": "1",
            }
        )
        url = f"{self.api_url_template.format(lang=lang)}?{params}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Neurosonic/1.0 (+https://neurosonic.eu)",
                "Accept": "application/json",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            return {"sources": [], "facts": [], "error": str(exc)}

        hits = payload.get("query", {}).get("search", [])
        sources: List[Dict[str, Any]] = []
        facts: List[str] = []
        for hit in hits[: self.limit]:
            title = str(hit.get("title", "")).strip()
            raw_snippet = str(hit.get("snippet", ""))
            snippet = html.unescape(self._TAG_RE.sub("", raw_snippet)).strip()
            if not title and not snippet:
                continue
            page_url = (
                f"https://{lang}.wikipedia.org/wiki/"
                f"{urllib.parse.quote(title.replace(' ', '_'))}"
            )
            sources.append(
                {
                    "provider": self.provider,
                    "title": title,
                    "url": page_url,
                    "snippet": snippet,
                }
            )
            if snippet:
                facts.append(f"{title}: {snippet}" if title else snippet)

        return {"sources": sources, "facts": facts, "error": None}


class OpenDataKnowledgeSource:
    """Knowledge source backed by the local frozen open-data manifest (no network)."""

    provider = "open_data"

    _DATA_PATTERN = re.compile(
        r"\b(open data|data source|data sources|dataset|datasets|statistics|api|registry|portal|catalogue|catalog)\b"
    )

    def __init__(self, registry: Any, limit: int = 3):
        self.registry = registry
        self.limit = max(1, min(limit, 5))

    def search(self, query: str, language: str = "en") -> Dict[str, Any]:
        del language
        clean_query = query.strip()
        if not clean_query or self.registry is None:
            return {"sources": [], "facts": [], "error": None}

        matches = self.registry.search(clean_query, limit=self.limit)
        if not matches:
            tokens = [
                w.strip("?!.,;:").lower()
                for w in clean_query.split()
                if len(w.strip("?!.,;:")) >= 3
            ]
            terms = set(tokens)
            if len(terms) >= 2 and self._DATA_PATTERN.search(clean_query.lower()):
                scored: List[tuple[int, Dict[str, Any]]] = []
                for source in self.registry.all_sources(limit=len(getattr(self.registry, "_sources", []))):
                    haystack = f"{source.get('name', '')} {source.get('description', '')}".lower()
                    overlap = sum(1 for term in terms if term in haystack)
                    if overlap:
                        scored.append((overlap, source))
                scored.sort(key=lambda item: -item[0])
                matches = [source for _, source in scored[: self.limit]]

        sources: List[Dict[str, Any]] = []
        facts: List[str] = []
        for source in matches:
            sources.append(
                {
                    "provider": self.provider,
                    "title": source.get("name", ""),
                    "url": source.get("url", ""),
                    "snippet": (
                        f"{source.get('category', '')} | {source.get('country', '')} | "
                        f"{source.get('description', '')}"
                    )[:240],
                }
            )
            facts.append(
                f"{source.get('name', '')}: {source.get('description', '')} ({source.get('url', '')})"
            )
        return {"sources": sources, "facts": facts, "error": None}


class LocalDocsKnowledgeSource:
    """Offline sovereign knowledge search over local markdown/text files."""

    provider = "local_docs"

    def __init__(self, docs_dir: str | Path, limit: int = 3):
        self.docs_dir = Path(docs_dir)
        self.limit = max(1, limit)

    def search(self, query: str, language: str = "en") -> Dict[str, Any]:
        del language
        terms = [
            w.strip("?!.,;:").lower()
            for w in query.split()
            if len(w.strip("?!.,;:")) >= 3
        ]
        if not terms or not self.docs_dir.is_dir():
            return {"sources": [], "facts": [], "error": None}

        scored: List[tuple[int, Path, str]] = []
        for path in sorted(self.docs_dir.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in {".md", ".txt"}:
                continue
            try:
                content = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            lower = content.lower()
            matches = sum(1 for term in terms if term in lower)
            if matches == 0:
                continue
            snippet = ""
            best_line_score = 0
            for line in content.splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                line_lower = stripped.lower()
                line_score = sum(1 for term in terms if term in line_lower)
                if line_score > best_line_score:
                    best_line_score = line_score
                    snippet = stripped[:240]
            scored.append((matches, path, snippet))

        scored.sort(key=lambda item: item[0], reverse=True)
        sources: List[Dict[str, Any]] = []
        facts: List[str] = []
        for _, path, snippet in scored[: self.limit]:
            rel = str(path.relative_to(self.docs_dir))
            sources.append(
                {
                    "provider": self.provider,
                    "path": rel,
                    "snippet": snippet,
                }
            )
            if snippet:
                facts.append(f"{rel}: {snippet}")

        return {"sources": sources, "facts": facts, "error": None}


class ThinkingPipeline:
    """
    9 Hapa Mendimi Real:
    1. Scanner - scans input
    2. Intent - detects user intent
    3. Planner - plans response strategy
    4. Memory - recalls relevant memory
    5. Knowledge - searches configured knowledge sources (Ollama, web, local docs)
    6. Reasoning - applies logic
    7. Validator - validates facts
    8. Response - generates response
    9. Learning - learns from interaction
    """

    def __init__(
        self,
        memory=None,
        llm_bridge: Optional[Any] = None,
        knowledge_sources: Optional[List[Any]] = None,
        enable_web_search: bool = False,
        web_timeout: float = 5.0,
        open_data_registry: Optional[Any] = None,
    ):
        self.memory = memory
        self.llm_bridge = llm_bridge
        self.knowledge_sources: List[Any] = list(knowledge_sources or [])
        if llm_bridge is not None:
            self.knowledge_sources.append(OllamaKnowledgeSource(llm_bridge))
        if open_data_registry is not None:
            self.knowledge_sources.append(
                OpenDataKnowledgeSource(open_data_registry)
            )
        if enable_web_search:
            self.knowledge_sources.append(
                WikipediaWebKnowledgeSource(timeout=web_timeout)
            )
        self.steps: List[ThinkingStep] = []
        self.total_thoughts = 0

    def think(self, user_input: str) -> Dict[str, Any]:
        """Executes full thinking pipeline"""
        start_time = time.time()

        # Scanner and intent detection
        _, intent = self.inspect_prompt(user_input)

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
            "sources": knowledge["sources"],
            "facts": knowledge["facts"],
            "knowledge_errors": knowledge["errors"],
            "steps": [
                {
                    "name": s.name,
                    "confidence": s.confidence,
                    "duration": s.duration,
                }
                for s in self.steps
            ],
            "confidence": sum(s.confidence for s in self.steps) / len(self.steps),
            "total_time": time.time() - start_time,
            "timestamp": time.time(),
            "hash": hashlib.sha256(
                f"{user_input}{response['text']}".encode()
            ).hexdigest()[:8],
        }

    def inspect_prompt(self, text: str) -> tuple[Dict, Dict]:
        """Run the same input inspection used by the local thinking pipeline."""
        self.steps = []
        scanned = self._step_scanner(text)
        return scanned, self._step_intent(scanned)

    def _step_scanner(self, input_data: str) -> Dict:
        """Step 1: Scanner - analyzes input structure"""
        start = time.time()

        words = re.findall(r"[^\W\d_]+", input_data.casefold())
        albanian_words = {"mirdita", "mirëdita", "miredita", "mirëmëngjes", "miremengjes", "mirëmbrëma", "mirembrema",
                          "përshëndetje", "pershendetje", "çfarë", "cfare", "kush", "pse",
                          "kontrollo", "krijo", "shpjego", "faleminderit", "tung"}
        albanian = bool(albanian_words.intersection(words)) or any(char in input_data.casefold() for char in "ëç")
        result = {
            "text": input_data,
            "length": len(input_data),
            "words": len(input_data.split()),
            "is_question": "?" in input_data,
            "language": "sq" if albanian else "en",
        }

        self.steps.append(
            ThinkingStep(
                name="Scanner",
                input_data=input_data,
                output_data=result,
                confidence=1.0 if input_data.strip() else 0.0,
                timestamp=time.time(),
                duration=time.time() - start,
            )
        )

        return result

    def _step_intent(self, scanned: Dict) -> Dict:
        """Step 2: Intent Detection"""
        start = time.time()

        text = scanned["text"].lower()

        # Only standalone greetings take the greeting route.
        greeting = re.fullmatch(
            r"(mirdita|mirëdita|miredita|mirëmëngjes|miremengjes|mirëmbrëma|mirembrema|përshëndetje|pershendetje|tung)"
            r"(?:[\s,]+neurosonic(?:\s+ai)?)?[.!\s]*",
            text.strip(),
        )
        if greeting:
            intent_type = "greeting"
        elif "check" in text or "verify" in text or "kontrollo" in text:
            intent_type = "verification"
        elif "propose" in text or "propoz" in text:
            intent_type = "proposal"
        elif scanned["is_question"] or any(word in text for word in ("what", "who", "cfare", "çfarë", "kush")):
            intent_type = "question"
        elif "create" in text or "krijo" in text:
            intent_type = "creation"
        else:
            intent_type = "general"

        result = {
            "type": intent_type,
            "query": scanned["text"],
            "is_question": scanned["is_question"],
            "language": scanned["language"],
            "greeting": greeting.group(1) if greeting else None,
            "keywords": [
                w.strip("?!.,;:") for w in text.split() if len(w.strip("?!.,;:")) >= 4
            ][:8],
            "confidence": 0.85,
        }

        self.steps.append(
            ThinkingStep(
                name="Intent",
                input_data=scanned,
                output_data=result,
                confidence=0.85,
                timestamp=time.time(),
                duration=time.time() - start,
            )
        )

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

        self.steps.append(
            ThinkingStep(
                name="Planner",
                input_data=intent,
                output_data=result,
                confidence=0.90,
                timestamp=time.time(),
                duration=time.time() - start,
            )
        )

        return result

    def _step_memory(self, intent: Dict) -> Dict:
        """Step 4: Memory Recall"""
        start = time.time()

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

        self.steps.append(
            ThinkingStep(
                name="Memory",
                input_data=intent,
                output_data=result,
                confidence=min(1.0, len(memories) / 3) if memories else 0.0,
                timestamp=time.time(),
                duration=time.time() - start,
            )
        )

        return result

    def _step_knowledge(self, intent: Dict) -> Dict:
        """Step 5: Knowledge Search"""
        start = time.time()

        sources: List[Dict[str, Any]] = []
        facts: List[str] = []
        errors: List[Dict[str, str]] = []

        query = intent.get("query") or " ".join(intent.get("keywords", []))
        language = intent.get("language", "en")

        for provider in self.knowledge_sources:
            search_fn = getattr(provider, "search", None)
            if not callable(search_fn):
                continue
            provider_name = getattr(provider, "provider", type(provider).__name__)
            try:
                outcome = search_fn(query, language=language)
            except Exception as exc:
                errors.append({"provider": provider_name, "error": str(exc)})
                continue

            if not isinstance(outcome, dict):
                continue
            sources.extend(outcome.get("sources") or [])
            facts.extend(outcome.get("facts") or [])
            if outcome.get("error"):
                errors.append(
                    {"provider": provider_name, "error": str(outcome["error"])}
                )

        confidence = min(1.0, 0.5 + 0.25 * len(sources)) if sources else 0.0
        result = {
            "sources": sources,
            "facts": facts,
            "errors": errors,
            "confidence": confidence,
        }

        self.steps.append(
            ThinkingStep(
                name="Knowledge",
                input_data=intent,
                output_data=result,
                confidence=result["confidence"],
                timestamp=time.time(),
                duration=time.time() - start,
            )
        )

        return result

    def _step_reasoning(
        self,
        intent: Dict,
        memory: Dict,
        knowledge: Dict,
        plan: Optional[Dict] = None,
    ) -> Dict:
        """Step 6: Reasoning - applies logic"""
        start = time.time()

        memory_score = min(1.0, memory.get("memories_found", 0) / 3)
        knowledge_score = knowledge.get("confidence", 0.0)
        evidence_count = memory.get("memories_found", 0) + len(
            knowledge.get("sources", [])
        )
        combined_confidence = memory_score * 0.3 + knowledge_score * 0.7

        result = {
            "conclusion": f"Based on intent type '{intent['type']}'",
            "strategy": (plan or {}).get("strategy", []),
            "confidence": min(0.95, combined_confidence),
            "evidence_count": evidence_count,
            "reasoning_steps": 3,
        }

        self.steps.append(
            ThinkingStep(
                name="Reasoning",
                input_data={
                    "intent": intent,
                    "memory": memory,
                    "knowledge": knowledge,
                },
                output_data=result,
                confidence=result["confidence"],
                timestamp=time.time(),
                duration=time.time() - start,
            )
        )

        return result

    def _step_validator(self, reasoning: Dict) -> Dict:
        """Step 7: Validator - validates output"""
        start = time.time()

        has_evidence = reasoning.get("evidence_count", 0) > 0
        is_valid = has_evidence and reasoning["confidence"] > 0.5

        result = {
            "is_valid": is_valid,
            "has_evidence": has_evidence,
            "evidence_count": reasoning.get("evidence_count", 0),
            "validation_score": reasoning["confidence"],
            "verified": is_valid,
        }

        self.steps.append(
            ThinkingStep(
                name="Validator",
                input_data=reasoning,
                output_data=result,
                confidence=reasoning["confidence"],
                timestamp=time.time(),
                duration=time.time() - start,
            )
        )

        return result

    def _step_response(self, validated: Dict) -> Dict:
        """Step 8: Response Generation"""
        start = time.time()

        if validated["is_valid"]:
            n = validated.get("evidence_count", 0)
            text = (
                f"Kerkimi perfundoi. U gjeten {n} elemente evidence te verifikueshme."
            )
        elif not validated.get("has_evidence"):
            text = "Nuk u gjet asnje burim apo kujtese per kete pyetje."
        else:
            text = "Nuk u gjet informacion i verifikuar."

        result = {
            "text": text,
            "format": "text",
            "confidence": validated["validation_score"],
        }

        self.steps.append(
            ThinkingStep(
                name="Response",
                input_data=validated,
                output_data=result,
                confidence=validated["validation_score"],
                timestamp=time.time(),
                duration=time.time() - start,
            )
        )

        return result

    def _step_learning(self, user_input: str, response: Dict):
        """Step 9: Learning - learns from interaction"""
        start = time.time()

        if self.memory:
            self.memory.store(
                f"interaction_{int(time.time())}",
                {
                    "input": user_input,
                    "output": response["text"],
                    "timestamp": time.time(),
                },
                "film",
            )

        result = {
            "learned": self.memory is not None,
            "stored": self.memory is not None,
        }

        self.steps.append(
            ThinkingStep(
                name="Learning",
                input_data={"input": user_input, "response": response},
                output_data=result,
                confidence=1.0 if self.memory is not None else 0.0,
                timestamp=time.time(),
                duration=time.time() - start,
            )
        )

    def get_stats(self) -> Dict:
        """Statistics"""
        return {
            "total_thoughts": self.total_thoughts,
            "total_steps": len(self.steps),
            "avg_confidence": (
                sum(s.confidence for s in self.steps) / len(self.steps)
                if self.steps
                else 0
            ),
        }


if __name__ == "__main__":
    pipeline = ThinkingPipeline()
    result = pipeline.think("check your self")
    print(json.dumps(result, indent=2))

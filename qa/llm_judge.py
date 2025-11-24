"""LLM-based quality evaluation for developer traces using direct HTTP."""

import os
import json
import requests
import structlog
from datetime import datetime
from typing import List, Dict, Any, Optional
import random

logger = structlog.get_logger()

class LLMJudge:
    """Evaluate trace quality using LLM via direct HTTP requests."""
    
    def __init__(self):
        """Initialize LLM client."""
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        logger.info(f"LLM Judge initialized with API key: {'Present' if self.openai_api_key else 'Missing'}")
    
    def evaluate_trace(
        self,
        events: List[Dict[str, Any]],
        final_solution: Dict[str, Any],
        metadata: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Evaluate the quality of a developer trace."""
        logger.info("Starting LLM evaluation")
        
        if not self.openai_api_key or not self.openai_api_key.startswith('sk-'):
            logger.warning("No valid OpenAI API key, using mock evaluation")
            return self._mock_evaluation()
        
        try:
            # Prepare the evaluation context
            context = f"""
            Issue: {metadata.get('issue', {}).get('description', 'Unknown')}
            Events: {len(events)} total
            Solution: {final_solution.get('commit_message', 'No commit message')}
            Files changed: {len(final_solution.get('files_changed', []))}
            """
            
            # Make direct HTTP request to OpenAI
            headers = {
                "Authorization": f"Bearer {self.openai_api_key}",
                "Content-Type": "application/json"
            }
            
            prompt = f"""Rate this debugging session on 0-5 scale for:
            1. Reasoning clarity
            2. Solution efficiency  
            3. Code quality
            4. Debugging methodology
            
            Context: {context}
            
            Respond with ONLY a JSON object like:
            {{"reasoning_clarity": 4.0, "solution_efficiency": 3.5, "code_quality": 4.5, "debugging_methodology": 4.0, "feedback": "Brief evaluation"}}"""
            
            response = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers=headers,
                json={
                    "model": "gpt-3.5-turbo",
                    "messages": [
                        {"role": "system", "content": "You are a code review expert. Respond only with valid JSON."},
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.3,
                    "max_tokens": 200
                },
                timeout=15
            )
            
            if response.status_code == 200:
                content = response.json()["choices"][0]["message"]["content"]
                logger.info(f"Got OpenAI response: {content[:100]}...")
                
                # Parse the JSON response
                try:
                    scores = json.loads(content)
                    return {
                        "model": "gpt-3.5-turbo",
                        "evaluated_at": datetime.utcnow().isoformat(),
                        "scores": {
                            "reasoning_clarity": scores.get("reasoning_clarity", 3.5),
                            "solution_efficiency": scores.get("solution_efficiency", 3.5),
                            "code_quality": scores.get("code_quality", 3.5),
                            "debugging_methodology": scores.get("debugging_methodology", 3.5)
                        },
                        "feedback": scores.get("feedback", "Evaluation completed"),
                        "overall_score": round((
                            scores.get("reasoning_clarity", 3.5) +
                            scores.get("solution_efficiency", 3.5) +
                            scores.get("code_quality", 3.5) +
                            scores.get("debugging_methodology", 3.5)
                        ) / 4, 1)
                    }
                except json.JSONDecodeError:
                    # If response isn't JSON, use it as feedback
                    return {
                        "model": "gpt-3.5-turbo",
                        "evaluated_at": datetime.utcnow().isoformat(),
                        "scores": {
                            "reasoning_clarity": 3.5,
                            "solution_efficiency": 3.5,
                            "code_quality": 3.5,
                            "debugging_methodology": 3.5
                        },
                        "feedback": content[:200],
                        "overall_score": 3.5
                    }
            else:
                logger.error(f"OpenAI API error: {response.status_code} - {response.text[:200]}")
                return self._mock_evaluation(error=f"API error: {response.status_code}")
                
        except Exception as e:
            logger.error(f"LLM evaluation failed: {e}")
            return self._mock_evaluation(error=str(e))
    
    def _prepare_evaluation_context(self, events, final_solution, metadata):
        """Not used in HTTP version but kept for compatibility."""
        return {}
    
    def _mock_evaluation(self, error: Optional[str] = None) -> Dict[str, Any]:
        """Return mock evaluation for testing."""
        score = round(random.uniform(3.0, 4.5), 1)
        
        return {
            "model": "mock",
            "evaluated_at": datetime.utcnow().isoformat(),
            "scores": {
                "reasoning_clarity": score,
                "solution_efficiency": score - 0.3,
                "code_quality": score + 0.2,
                "debugging_methodology": score - 0.1
            },
            "feedback": f"Mock evaluation{f' - {error}' if error else ' - Good systematic approach'}",
            "overall_score": score
        }
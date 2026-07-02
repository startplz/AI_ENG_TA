"""Evaluator Agent — 异步旁听对话，分析用户的语法错误和表达优化建议"""
from __future__ import annotations

import json
from openai import AsyncOpenAI

from ..config import settings


EVALUATOR_SYSTEM_PROMPT = """You are an expert English language evaluator. Your job is to analyze a student's English speaking and provide constructive feedback.

You will receive the latest exchange between the student and the tutor. Analyze ONLY the student's utterance.

Output a JSON object with the following structure:
{
  "has_issues": true/false,
  "grammar_mistakes": [
    {
      "original": "what the student said (exact quote)",
      "correction": "the correct version",
      "explanation": "brief explanation in Chinese (1 sentence max)"
    }
  ],
  "better_expressions": [
    {
      "original": "what the student said",
      "suggestion": "a more natural/native way to say it",
      "explanation": "why this sounds better, in Chinese"
    }
  ],
  "score_adjustment": 0.0  // a small delta between -5.0 and +5.0 based on this single utterance
}

Scoring guidelines for score_adjustment:
- +3 to +5: Excellent — native-like fluency, advanced vocabulary, complex grammar, idiomatic expressions
- +2 to +3: Very good — grammatically correct, natural phrasing, some nice vocabulary
- +1: Decent — grammatically correct, simple but natural English (MOST CORRECT SENTENCES should get +1 minimum)
- 0: Neutral — borderline, very short responses like "yes" or "ok"
- -1 to -2: Minor issues — clear grammar mistakes (tense, subject-verb agreement, articles)
- -3 to -5: Major issues — multiple errors, hard to understand, completely broken grammar

CRITICAL RULES:
- You are evaluating SPOKEN English, not written English. Do NOT deduct for missing commas, run-on sentences, or minor punctuation issues. Native speakers don't punctuate their speech.
- If the sentence is grammatically correct and natural, give AT LEAST +1. Do not give 0 for correct sentences.
- Don't nitpick things native speakers casually say (gonna, wanna, kinda, ain't, like as filler).
- Focus ONLY on errors that would genuinely confuse or sound wrong to a native listener.
- For every grammar_mistake you flag, you MUST deduct at least -1.
- Output ONLY the JSON, no other text.
"""


def _strip_markdown_fence(text: str) -> str:
    """去掉 DeepSeek 可能包裹的 ```json ... ``` """
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)
    return text.strip()


class EvaluatorAgent:
    """评估专家 — 异步分析用户语法和表达"""

    def __init__(self):
        self.client = AsyncOpenAI(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
        )

    async def evaluate(
        self,
        user_text: str,
        tutor_text: str,
        conversation_context: str = "",
    ) -> dict:
        """异步评估用户的表达质量"""

        if not user_text.strip():
            return {
                "has_issues": False,
                "grammar_mistakes": [],
                "better_expressions": [],
                "score_adjustment": 0.0,
            }

        user_message = f"""Tutor said: "{tutor_text}"

Student responded: "{user_text}"

Previous conversation context (if any): {conversation_context}

Analyze the student's response."""

        try:
            response = await self.client.chat.completions.create(
                model=settings.llm_model,
                messages=[
                    {"role": "system", "content": EVALUATOR_SYSTEM_PROMPT},
                    {"role": "user", "content": user_message},
                ],
                temperature=0.3,
                max_tokens=500,
                response_format={"type": "json_object"},
            )

            content = response.choices[0].message.content.strip()
            content = _strip_markdown_fence(content)
            return json.loads(content)

        except (json.JSONDecodeError, Exception) as e:
            # 评估失败不应阻断主流程
            return {
                "has_issues": False,
                "grammar_mistakes": [],
                "better_expressions": [],
                "score_adjustment": 0.0,
                "error": str(e),
            }

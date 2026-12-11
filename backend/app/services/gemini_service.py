
import json
import logging
import os
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.agents.prompts import (
    GRADING_PROMPT,
    MEDICAL_SUMMARY_PROMPT,
    QUIZ_PROMPT,
)

logger = logging.getLogger(__name__)


class GeminiService:
    def __init__(self) -> None:
        self.model_name = os.getenv(
            "GEMINI_MODEL",
            "gemini-3.5-flash"
        )

        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is missing. Check your config.env file."
            )

        self.llm = ChatGoogleGenerativeAI(
            model=self.model_name,
            temperature=0.2,
            google_api_key=api_key,
        )

    @staticmethod
    def _response_text(content: Any) -> str:
        if isinstance(content, str):
            return content.strip()

        if isinstance(content, list):
            text_parts = []
            for block in content:
                if isinstance(block, str):
                    text_parts.append(block)
                elif (
                    isinstance(block, dict)
                    and block.get("type") == "text"
                    and isinstance(block.get("text"), str)
                ):
                    text_parts.append(block["text"])
            text = "".join(text_parts).strip()
            if text:
                return text

        raise RuntimeError("Gemini returned an unsupported response format.")

    @staticmethod
    def _parse_json(content: str) -> dict[str, Any]:
        text = content.strip()

        if text.startswith("```"):
            lines = text.splitlines()
            lines = [
                line for line in lines
                if not line.strip().startswith("```")
            ]
            text = "\n".join(lines).strip()

        return json.loads(text)

    def summarize(
        self,
        topic: str,
        search_results: list[dict[str, Any]]
    ) -> str:

        logger.info("Generating patient education summary.")
        logger.debug("Medical search results received: %s", len(search_results))

        evidence = "\n\n".join(
            f"[{index}] {item.get('title', 'Untitled')}\n"
            f"{item.get('content', '')}\n"
            f"Source: {item.get('url', '')}"
            for index, item in enumerate(search_results, start=1)
        )

        prompt = MEDICAL_SUMMARY_PROMPT.format(
            topic=topic,
            evidence=evidence or "No reliable evidence retrieved.",
        )

        try:
            response = self.llm.invoke([
                SystemMessage(
                    content=(
                        "Return factual patient education only; "
                        "never diagnose or prescribe."
                    )
                ),
                HumanMessage(content=prompt),
            ])

            summary = self._response_text(response.content)

            if not summary:
                raise RuntimeError("Gemini returned an empty summary.")

            logger.info("Patient education summary generated.")
            return summary

        except Exception as error:
            logger.warning(
                "Patient education summary generation failed (%s).",
                type(error).__name__,
            )
            raise

    def generate_quiz(self, summary: str) -> tuple[str, str]:

        logger.info("Generating comprehension question.")

        try:
            response = self.llm.invoke([
                SystemMessage(
                    content="Respond with valid JSON only."
                ),
                HumanMessage(
                    content=QUIZ_PROMPT.format(summary=summary)
                ),
            ])

            data = self._parse_json(self._response_text(response.content))

            question = str(data["question"])
            expected_answer = str(data["expected_answer"])

            logger.info("Comprehension question generated.")

            return question, expected_answer

        except (json.JSONDecodeError, KeyError) as error:
            logger.warning("Gemini returned an invalid quiz response.")
            raise RuntimeError(
                "Gemini returned an invalid quiz format."
            ) from error

        except Exception as error:
            logger.warning(
                "Comprehension question generation failed (%s).",
                type(error).__name__,
            )
            raise

    def grade_answer(
        self,
        summary: str,
        expected_answer: str,
        patient_answer: str,
        citations: list[dict[str, str]],
    ) -> dict[str, Any]:

        logger.info("Evaluating patient answer.")

        try:
            response = self.llm.invoke([
                SystemMessage(
                    content="Respond with valid JSON only."
                ),
                HumanMessage(
                    content=GRADING_PROMPT.format(
                        summary=summary,
                        expected_answer=expected_answer,
                        patient_answer=patient_answer,
                        citations=json.dumps(citations),
                    )
                ),
            ])

            data = self._parse_json(self._response_text(response.content))

            grade = str(data.get("grade", "F")).upper()

            if grade not in {"A", "B", "C", "D", "F"}:
                grade = "F"

            result = {
                "grade": grade,
                "explanation": str(data.get("explanation", "")),
                "correct_points": list(
                    data.get("correct_points", [])
                ),
                "missing_points": list(
                    data.get("missing_points", [])
                ),
                "citations": citations,
            }

            logger.info("Patient answer evaluation completed.")

            return result

        except json.JSONDecodeError as error:
            logger.warning("Gemini returned invalid evaluation JSON.")
            raise RuntimeError(
                "Gemini returned an invalid grading format."
            ) from error

        except Exception as error:
            logger.warning(
                "Patient answer evaluation failed (%s).",
                type(error).__name__,
            )
            raise

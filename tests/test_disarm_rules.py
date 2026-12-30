"""Rule dr-02 (T0085.001, AI-generated text) needs a noun that names text."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from undertow import disarm  # noqa: E402

TEXT = "T0085.001"


def phrase(sentence: str) -> str | None:
    """The words that dr-02 matches in a sentence, or None."""
    return next((m["phrase"] for m in disarm.map_text([sentence]) if m["id"] == TEXT), None)


class AiGeneratedText(unittest.TestCase):
    def test_a_noun_that_names_text_is_read_as_text(self):
        for sentence, said in (
                ("The network posted AI-generated comments on posts about the election.", "AI-generated comments"),
                ("The pages carried AI-generated articles.", "AI-generated articles"),
                ("OpenAI banned accounts using AI to generate posts.", "AI to generate posts"),
                ("OpenAI banned accounts using AI to generate articles, posts.", "AI to generate articles, posts"),
                ("The operators used ChatGPT to write short comments.", "ChatGPT to write short comments"),
                ("They used an LLM to produce written content in French.", "LLM to produce written content"),
                ("It used a large language model to create news articles.", "large language model to create news articles"),
                ("It used artificial intelligence to generate text.", "artificial intelligence to generate text")):
            with self.subTest(sentence=sentence):
                self.assertEqual(phrase(sentence), said)

    def test_an_unnamed_medium_is_not_read_as_text(self):
        for sentence in ("The network shared AI-generated content.",
                         "The accounts used AI to generate social media content.",
                         "It used AI to generate German-language political content.",
                         "The operators used ChatGPT to create influence content."):
            with self.subTest(sentence=sentence):
                self.assertIsNone(phrase(sentence))

    def test_another_medium_beside_a_word_for_text_is_not_read_as_text(self):
        for sentence in ("The site used AI-generated avatars for each article.",
                         "They used AI to generate images for posts.",
                         "They used AI to create videos that accompany articles."):
            with self.subTest(sentence=sentence):
                self.assertIsNone(phrase(sentence))

    def test_the_end_of_a_company_name_is_not_the_tool(self):
        for sentence in ("OpenAI banned accounts that created posts.", "OpenAI produced a report with comments."):
            with self.subTest(sentence=sentence):
                self.assertIsNone(phrase(sentence))


if __name__ == "__main__":
    unittest.main()

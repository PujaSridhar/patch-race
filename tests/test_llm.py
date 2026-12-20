import os
import unittest
from unittest import mock

from patchrace.llm import AuthError, FatalError, OllamaClient, OpenAICompatClient, Router, split_spec


class SpecTest(unittest.TestCase):
    def test_bare_model_uses_default_provider(self):
        self.assertEqual(split_spec("qwen2.5-coder:7b", "ollama"), ("ollama", "qwen2.5-coder:7b"))

    def test_provider_prefix(self):
        self.assertEqual(split_spec("gemini:gemini-2.5-flash", "ollama"), ("gemini", "gemini-2.5-flash"))
        self.assertEqual(split_spec("ollama:qwen2.5-coder:3b", "gemini"), ("ollama", "qwen2.5-coder:3b"))

    def test_old_auto_setting_means_default_model_outside_fireworks(self):
        self.assertEqual(split_spec("auto", "ollama"), ("ollama", "qwen2.5-coder:7b"))
        self.assertEqual(split_spec("fireworks:auto", "ollama"), ("fireworks", "auto"))

    def test_provider_alone_or_empty_means_its_default_model(self):
        self.assertEqual(split_spec("gemini", "ollama")[0], "gemini")
        self.assertTrue(split_spec("", "ollama")[1])


class ClientSetupTest(unittest.TestCase):
    def test_missing_key_is_fatal_before_any_call(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(AuthError):
                OpenAICompatClient("gemini")
            with self.assertRaises(AuthError):
                Router("ollama").prepare(["qwen2.5-coder:7b", "fireworks:glm-latest"])

    def test_ollama_needs_no_key_and_honours_ollama_host(self):
        with mock.patch.dict(os.environ, {"OLLAMA_HOST": "192.168.1.5:11434"}, clear=True):
            c = OpenAICompatClient("ollama")
        self.assertEqual(c.base_url, "http://192.168.1.5:11434/v1")

    def test_unreachable_ollama_is_fatal(self):
        with mock.patch.dict(os.environ, {"OLLAMA_HOST": "127.0.0.1:9"}, clear=True):
            c = OpenAICompatClient("ollama", timeout=2)
        with self.assertRaises(FatalError):
            c.stream([{"role": "user", "content": "hi"}], "x", 0, 8, lambda *a: None, lambda: False)

    def test_unreachable_native_ollama_is_fatal(self):
        c = OllamaClient(host="127.0.0.1:9", timeout=2)
        self.assertEqual(c.base_url, "http://127.0.0.1:9")
        with self.assertRaises(FatalError):
            c.stream([{"role": "user", "content": "hi"}], "x", 0, 8, lambda *a: None, lambda: False)
